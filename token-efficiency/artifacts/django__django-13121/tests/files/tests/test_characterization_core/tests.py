import datetime
import decimal

from django.core.exceptions import FieldError
from django.core.management.color import no_style
from django.db import connection, connections, models, transaction
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.base.operations import BaseDatabaseOperations
from django.db.backends.utils import CursorWrapper
from django.db.models import Count, F, Q, Sum, Value
from django.db.models.functions import Upper
from django.db.utils import IntegrityError
from django.test import SimpleTestCase, TestCase

from .models import Author, Book


class ConnectionTests(TestCase):
    def test_vendor_and_wrapper(self):
        self.assertEqual(connection.vendor, 'sqlite')
        self.assertIsInstance(connections['default'], BaseDatabaseWrapper)

    def test_cursor_wrapper_and_execute(self):
        with connection.cursor() as cursor:
            self.assertIsInstance(cursor, CursorWrapper)
            cursor.execute('SELECT 1 + %s', [2])
            self.assertEqual(cursor.fetchone(), (3,))

    def test_quote_name(self):
        ops = connection.ops
        self.assertEqual(ops.quote_name('a'), '"a"')
        # Already quoted names are not quoted again.
        self.assertEqual(ops.quote_name('"a"'), '"a"')

    def test_atomic_rollback_on_exception(self):
        try:
            with transaction.atomic():
                Author.objects.create(name='x')
                raise ValueError
        except ValueError:
            pass
        self.assertFalse(Author.objects.exists())

    def test_nested_atomic_savepoint(self):
        with transaction.atomic():
            Author.objects.create(name='a')
            try:
                with transaction.atomic():
                    Author.objects.create(name='b')
                    raise ValueError
            except ValueError:
                pass
        self.assertEqual(list(Author.objects.values_list('name', flat=True)), ['a'])

    def test_needs_rollback_blocks_queries(self):
        with self.assertRaises(transaction.TransactionManagementError):
            with transaction.atomic():
                connection.needs_rollback = True
                Author.objects.count()

    def test_on_commit_callbacks_captured(self):
        calls = []
        transaction.on_commit(lambda: calls.append(1))
        # TestCase wraps the test in atomic(), so the callback is deferred.
        self.assertEqual(calls, [])
        self.assertEqual(len(connection.run_on_commit), 1)

    def test_sql_flush(self):
        sql = connection.ops.sql_flush(no_style(), ['t1'])
        self.assertEqual(sql, ['DELETE FROM "t1";'])

    def test_introspection(self):
        with connection.cursor() as cursor:
            names = connection.introspection.table_names(cursor)
        self.assertIn(Author._meta.db_table, names)


class OperationsTests(SimpleTestCase):
    def test_base_methods_not_implemented(self):
        ops = BaseDatabaseOperations(connection=connection)
        with self.assertRaises(NotImplementedError):
            ops.quote_name('x')
        with self.assertRaises(NotImplementedError):
            ops.date_extract_sql('year', 'f')

    def test_adapt_decimalfield_value(self):
        self.assertEqual(
            connection.ops.adapt_decimalfield_value(decimal.Decimal('1.234'), 5, 2), '1.23')

    def test_adapt_datefield_and_none(self):
        ops = connection.ops
        self.assertEqual(ops.adapt_datefield_value(datetime.date(2020, 1, 2)), '2020-01-02')
        self.assertIsNone(ops.adapt_datefield_value(None))

    def test_adapt_timefield_rejects_aware(self):
        with self.assertRaises(ValueError):
            connection.ops.adapt_timefield_value(
                datetime.time(1, 2, tzinfo=datetime.timezone.utc))

    def test_combine_expression_sqlite(self):
        ops = connection.ops
        self.assertEqual(ops.combine_expression('^', ['a', 'b']), 'POWER(a,b)')
        self.assertEqual(ops.combine_expression('+', ['a', 'b']), 'a + b')

    def test_features(self):
        self.assertTrue(connection.features.supports_transactions)


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='alice', age=30)
        cls.a2 = Author.objects.create(name='bob', age=None)
        Book.objects.create(title='B1', author=cls.a1, pages=10)
        Book.objects.create(title='B2', author=cls.a1, pages=20)

    def test_filter_exclude_and_q(self):
        self.assertEqual(Author.objects.filter(name__startswith='a').get(), self.a1)
        self.assertEqual(list(Author.objects.exclude(name='alice')), [self.a2])
        qs = Author.objects.filter(Q(name='alice') | Q(name='bob')).order_by('-name')
        self.assertEqual([a.name for a in qs], ['bob', 'alice'])

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name='nobody')
        with self.assertRaises(Author.MultipleObjectsReturned):
            Author.objects.get(name__in=['alice', 'bob'])

    def test_null_exclude_semantics(self):
        self.assertEqual(list(Author.objects.exclude(age=30)), [self.a2])
        self.assertEqual(list(Author.objects.filter(age__isnull=True)), [self.a2])

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            list(Author.objects.filter(nope=1))

    def test_aggregate_and_annotate(self):
        self.assertEqual(Book.objects.aggregate(t=Sum('pages')), {'t': 30})
        self.assertEqual(Author.objects.aggregate(t=Sum('books__pages')), {'t': 30})
        qs = Author.objects.annotate(n=Count('books')).order_by('name')
        self.assertEqual([(a.name, a.n) for a in qs], [('alice', 2), ('bob', 0)])

    def test_values_and_values_list(self):
        self.assertEqual(
            list(Book.objects.order_by('title').values('title', 'author__name')),
            [{'title': 'B1', 'author__name': 'alice'}, {'title': 'B2', 'author__name': 'alice'}])
        self.assertEqual(list(Book.objects.order_by('pages').values_list('pages', flat=True)), [10, 20])

    def test_f_update_and_expressions(self):
        Book.objects.update(pages=F('pages') + 1)
        self.assertEqual(sorted(Book.objects.values_list('pages', flat=True)), [11, 21])
        a = Author.objects.annotate(u=Upper('name'), v=Value(1, output_field=models.IntegerField())).get(pk=self.a1.pk)
        self.assertEqual((a.u, a.v), ('ALICE', 1))

    def test_slicing_and_laziness(self):
        qs = Author.objects.order_by('name')
        with self.assertNumQueries(0):
            sliced = qs[1:2]
        self.assertEqual(list(sliced), [self.a2])
        with self.assertRaises(AssertionError):
            qs[-1]

    def test_queryset_caching(self):
        qs = Author.objects.all()
        with self.assertNumQueries(1):
            list(qs)
            list(qs)
            len(qs)

    def test_bulk_create_and_in_bulk(self):
        objs = Author.objects.bulk_create([Author(name='c'), Author(name='d')])
        self.assertEqual(len(objs), 2)
        self.assertEqual(set(Author.objects.in_bulk([self.a1.pk])), {self.a1.pk})

    def test_get_or_create_and_update_or_create(self):
        obj, created = Author.objects.get_or_create(name='alice')
        self.assertFalse(created)
        obj, created = Author.objects.update_or_create(name='eve', defaults={'age': 5})
        self.assertTrue(created)
        obj, created = Author.objects.update_or_create(name='eve', defaults={'age': 6})
        self.assertEqual((created, obj.age), (False, 6))

    def test_delete_cascade_counts(self):
        deleted, per_model = Author.objects.filter(pk=self.a1.pk).delete()
        self.assertEqual(deleted, 3)
        self.assertEqual(per_model[Book._meta.label], 2)

    def test_union_and_difference(self):
        qs = Author.objects.filter(name='alice').union(Author.objects.filter(name='bob'))
        self.assertEqual(qs.count(), 2)
        qs = Author.objects.all().difference(Author.objects.filter(name='bob'))
        self.assertEqual([a.name for a in qs], ['alice'])

    def test_select_related_and_prefetch_related(self):
        self.assertEqual(self.a1.books.count(), 2)
        with self.assertNumQueries(1):
            b = Book.objects.select_related('author').get(title='B1')
            self.assertEqual(b.author.name, 'alice')
        with self.assertNumQueries(2):
            authors = list(Author.objects.prefetch_related('books').order_by('name'))
            self.assertEqual([len(a.books.all()) for a in authors], [2, 0])

    def test_str_query_and_none(self):
        self.assertIn('WHERE', str(Author.objects.filter(name='x').query))
        self.assertEqual(list(Author.objects.none()), [])

    def test_reverse(self):
        self.assertEqual(Author.objects.order_by('name').reverse().first(), self.a2)


class ModelInstanceTests(TestCase):
    def test_save_and_refresh(self):
        a = Author(name='z')
        self.assertIsNone(a.pk)
        a.save()
        self.assertIsNotNone(a.pk)
        Author.objects.filter(pk=a.pk).update(name='y')
        a.refresh_from_db()
        self.assertEqual(a.name, 'y')

    def test_equality_and_hash(self):
        a = Author.objects.create(name='z')
        self.assertEqual(a, Author.objects.get(pk=a.pk))
        with self.assertRaises(TypeError):
            hash(Author(name='unsaved'))

    def test_integrity_error_on_missing_fk(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Book(title='t', author_id=9999).save()
                connection.check_constraints()

    def test_not_null_violation(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Author.objects.create(name=None)

    def test_meta_api(self):
        opts = Author._meta
        self.assertEqual(opts.label, 'test_characterization_core.Author')
        self.assertEqual([f.name for f in opts.concrete_fields], ['id', 'name', 'age'])
        self.assertEqual(opts.get_field('books').related_model, Book)

    def test_field_to_python_and_deconstruct(self):
        self.assertEqual(models.IntegerField().to_python('5'), 5)
        self.assertEqual(
            models.CharField(max_length=5).deconstruct(),
            (None, 'django.db.models.CharField', [], {'max_length': 5}))

    def test_q_combination(self):
        q = Q(a=1) & Q(b=2)
        self.assertEqual(q.connector, 'AND')
        self.assertEqual(len(q.children), 2)
        self.assertTrue((~Q(a=1)).negated)
