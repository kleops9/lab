from django.core.exceptions import FieldDoesNotExist, FieldError, ValidationError
from django.db import IntegrityError, connection, connections, models, transaction
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.models import Avg, Count, F, Max, Q, Sum, Value
from django.db.models.functions import Upper
from django.test import TestCase, TransactionTestCase

from .models import Author, Book


class MetaTests(TestCase):
    def test_meta_basics(self):
        opts = Author._meta
        self.assertEqual(opts.label, 'test_characterization.Author')
        self.assertEqual(opts.db_table, 'test_characterization_author')
        self.assertEqual([f.name for f in opts.get_fields()],
                         ['books', 'id', 'name', 'age'])
        self.assertEqual(opts.pk.name, 'id')
        self.assertIsInstance(opts.pk, models.AutoField)

    def test_get_field_missing(self):
        with self.assertRaises(FieldDoesNotExist):
            Author._meta.get_field('nope')

    def test_reverse_relation(self):
        rel = Author._meta.get_field('books')
        self.assertTrue(rel.one_to_many)
        self.assertIs(rel.related_model, Book)


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Author.objects.create(name='bob', age=30)
        cls.b = Author.objects.create(name='alice', age=40)
        Book.objects.create(title='x', author=cls.a, pages=10)
        Book.objects.create(title='y', author=cls.a, pages=None)
        Book.objects.create(title='z', author=cls.b, pages=5)

    def test_default_ordering(self):
        self.assertEqual(list(Author.objects.values_list('name', flat=True)),
                         ['alice', 'bob'])

    def test_lazy_and_cache(self):
        qs = Author.objects.all()
        with self.assertNumQueries(0):
            qs.filter(age=1)
        with self.assertNumQueries(1):
            list(qs)
            list(qs)

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name='zzz')
        with self.assertRaises(Book.MultipleObjectsReturned):
            Book.objects.get(author=self.a)

    def test_filter_exclude_q(self):
        self.assertEqual(Author.objects.filter(Q(age__lt=35) | Q(name='alice')).count(), 2)
        self.assertEqual(list(Author.objects.exclude(age=30)), [self.b])
        self.assertEqual(Book.objects.filter(pages__isnull=True).count(), 1)
        # exclude on a nullable column keeps NULL rows
        self.assertEqual(Book.objects.exclude(pages=10).count(), 2)

    def test_lookup_spanning(self):
        self.assertEqual(Author.objects.filter(books__title='z').get(), self.b)
        # join duplicates rows unless distinct() is used
        self.assertEqual(Author.objects.filter(books__pages__gte=0).count(), 2)
        self.assertEqual(Author.objects.filter(books__title__in=['x', 'y']).count(), 2)
        self.assertEqual(Author.objects.filter(books__title__in=['x', 'y']).distinct().count(), 1)

    def test_invalid_lookup(self):
        with self.assertRaises(FieldError):
            Author.objects.filter(bogus=1)

    def test_aggregate_annotate(self):
        self.assertEqual(Book.objects.aggregate(s=Sum('pages'), m=Max('pages')),
                         {'s': 15, 'm': 10})
        self.assertEqual(Author.objects.aggregate(Avg('age')), {'age__avg': 35})
        rows = Author.objects.annotate(n=Count('books')).order_by('name').values_list('name', 'n')
        self.assertEqual(list(rows), [('alice', 1), ('bob', 2)])

    def test_f_update_and_expressions(self):
        self.assertEqual(Author.objects.update(age=F('age') + 1), 2)
        self.a.refresh_from_db()
        self.assertEqual(self.a.age, 31)
        qs = Author.objects.annotate(u=Upper('name'), v=Value(1))
        self.assertEqual(qs[0].u, 'ALICE')
        self.assertEqual(qs[0].v, 1)

    def test_values_and_in_bulk(self):
        self.assertEqual(list(Author.objects.filter(name='bob').values('name', 'age')),
                         [{'name': 'bob', 'age': 30}])
        self.assertEqual(set(Author.objects.in_bulk()), {self.a.pk, self.b.pk})

    def test_slicing_and_exists(self):
        self.assertEqual(len(Author.objects.all()[:1]), 1)
        with self.assertRaises(AssertionError):
            Author.objects.all()[-1]
        self.assertFalse(Author.objects.filter(name='q').exists())

    def test_bulk_create_and_get_or_create(self):
        objs = Author.objects.bulk_create([Author(name='c'), Author(name='d')])
        self.assertEqual(len(objs), 2)
        obj, created = Author.objects.get_or_create(name='c')
        self.assertFalse(created)
        obj, created = Author.objects.update_or_create(name='new', defaults={'age': 9})
        self.assertTrue(created)
        self.assertEqual(obj.age, 9)

    def test_cascade_delete(self):
        deleted = self.a.delete()
        self.assertEqual(deleted, (3, {'test_characterization.Author': 1,
                                       'test_characterization.Book': 2}))

    def test_select_related_and_prefetch(self):
        with self.assertNumQueries(1):
            for b in Book.objects.select_related('author'):
                b.author.name
        with self.assertNumQueries(2):
            list(Author.objects.prefetch_related('books'))

    def test_query_sql(self):
        sql = str(Author.objects.filter(age=3).query)
        self.assertIn('WHERE', sql)
        self.assertIn('ORDER BY', sql)


class InstanceTests(TestCase):
    def test_unsaved_and_save(self):
        a = Author(name='n')
        self.assertIsNone(a.pk)
        self.assertTrue(a._state.adding)
        a.save()
        self.assertFalse(a._state.adding)
        self.assertEqual(a.age, 0)

    def test_equality_and_hash(self):
        a = Author.objects.create(name='n')
        self.assertEqual(a, Author.objects.get(pk=a.pk))
        with self.assertRaises(TypeError):
            hash(Author())
        self.assertEqual(repr(a), '<Author: Author object (%s)>' % a.pk)

    def test_full_clean(self):
        with self.assertRaises(ValidationError) as cm:
            Author(name='x' * 100).full_clean()
        self.assertEqual(list(cm.exception.message_dict), ['name'])

    def test_force_insert_duplicate_pk(self):
        a = Author.objects.create(name='n')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Author(pk=a.pk, name='m').save(force_insert=True)

    def test_refresh_deferred(self):
        a = Author.objects.create(name='n')
        d = Author.objects.defer('name').get(pk=a.pk)
        self.assertIn('name', d.get_deferred_fields())
        with self.assertNumQueries(1):
            self.assertEqual(d.name, 'n')


class FieldTests(TestCase):
    def test_deconstruct_and_to_python(self):
        f = models.CharField(max_length=5, null=True)
        self.assertEqual(f.deconstruct()[3], {'max_length': 5, 'null': True})
        self.assertEqual(models.IntegerField().to_python('7'), 7)
        with self.assertRaises(ValidationError):
            models.IntegerField().to_python('x')

    def test_q_combination(self):
        q = Q(a=1) & Q(b=2)
        self.assertEqual(q.connector, 'AND')
        self.assertEqual(str(~Q(a=1)), "(NOT (AND: ('a', 1)))")


class BackendTests(TransactionTestCase):
    available_apps = ['test_characterization']

    def test_wrapper(self):
        self.assertIsInstance(connections["default"], BaseDatabaseWrapper)
        self.assertEqual(connection.vendor, 'sqlite')
        self.assertTrue(connection.is_usable())

    def test_atomic_rollback(self):
        try:
            with transaction.atomic():
                Author.objects.create(name='r')
                raise RuntimeError
        except RuntimeError:
            pass
        self.assertEqual(Author.objects.count(), 0)

    def test_on_commit_and_in_atomic(self):
        calls = []
        self.assertFalse(connection.in_atomic_block)
        with transaction.atomic():
            self.assertTrue(connection.in_atomic_block)
            transaction.on_commit(lambda: calls.append(1))
            self.assertEqual(calls, [])
        self.assertEqual(calls, [1])

    def test_ops_and_introspection(self):
        self.assertEqual(connection.ops.quote_name('a'), '"a"')
        self.assertIn('test_characterization_author', connection.introspection.table_names())
        with connection.cursor() as c:
            c.execute('SELECT 1')
            self.assertEqual(c.fetchone(), (1,))
