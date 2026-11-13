from django.core.exceptions import FieldError
from django.db import models, transaction
from django.db.models import (
    Avg, Case, Count, F, Max, Q, Sum, Value, When,
)
from django.db.models.functions import Lower, Upper
from django.test import TestCase

from .models import Author, Book


class QuerySetTests(TestCase):
    def setUp(self):
        self.a = Author.objects.create(name='alice', age=30)
        self.b = Author.objects.create(name='bob', age=40)
        Book.objects.create(title='t1', author=self.a, pages=100)
        Book.objects.create(title='t2', author=self.a, pages=300)
        Book.objects.create(title='t3', author=self.b)

    def test_default_ordering_and_slicing(self):
        self.assertEqual([x.name for x in Author.objects.all()], ['alice', 'bob'])
        self.assertEqual(Author.objects.all()[1].name, 'bob')
        self.assertEqual(Author.objects.order_by('-name')[:1][0].name, 'bob')

    def test_filter_exclude_q(self):
        self.assertEqual(Author.objects.filter(age__gt=35).get(), self.b)
        self.assertEqual(Author.objects.exclude(age__gt=35).get(), self.a)
        qs = Author.objects.filter(Q(name='alice') | Q(age=40))
        self.assertEqual(qs.count(), 2)
        self.assertEqual(Author.objects.filter(~Q(name='alice')).get(), self.b)

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name='zed')
        with self.assertRaises(Author.MultipleObjectsReturned):
            Author.objects.get(age__gte=0)

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            Author.objects.filter(nope=1)

    def test_lookups_across_relations(self):
        self.assertEqual(Author.objects.filter(books__pages__gt=200).get(), self.a)
        self.assertEqual(Book.objects.filter(author__name__startswith='b').count(), 1)
        self.assertEqual(Book.objects.filter(pages__isnull=True).get().title, 't3')

    def test_values_and_values_list(self):
        self.assertEqual(list(Author.objects.values('name')), [{'name': 'alice'}, {'name': 'bob'}])
        self.assertEqual(list(Author.objects.values_list('name', flat=True)), ['alice', 'bob'])
        self.assertEqual(list(Author.objects.values_list('name', 'age')), [('alice', 30), ('bob', 40)])

    def test_aggregate_and_annotate(self):
        self.assertEqual(Book.objects.aggregate(s=Sum('pages'), m=Max('pages')), {'s': 400, 'm': 300})
        self.assertEqual(Author.objects.aggregate(Avg('age')), {'age__avg': 35})
        res = Author.objects.annotate(n=Count('books')).order_by('name').values_list('name', 'n')
        self.assertEqual(list(res), [('alice', 2), ('bob', 1)])

    def test_f_and_update(self):
        n = Author.objects.update(age=F('age') + 1)
        self.assertEqual(n, 2)
        self.assertEqual(Author.objects.get(name='alice').age, 31)

    def test_case_when_and_functions(self):
        qs = Author.objects.annotate(
            kind=Case(When(age__gt=35, then=Value('old')), default=Value('young'),
                      output_field=models.CharField()),
            up=Upper('name'),
        ).values_list('kind', 'up')
        self.assertEqual(list(qs), [('young', 'ALICE'), ('old', 'BOB')])
        self.assertEqual(Author.objects.filter(name=Lower(Value('ALICE'))).count(), 1)

    def test_exists_first_last_in_bulk(self):
        self.assertTrue(Author.objects.filter(name='bob').exists())
        self.assertFalse(Author.objects.filter(name='x').exists())
        self.assertEqual(Author.objects.first(), self.a)
        self.assertEqual(Author.objects.last(), self.b)
        self.assertIsNone(Author.objects.none().first())
        self.assertEqual(Author.objects.in_bulk([self.a.pk]), {self.a.pk: self.a})

    def test_get_or_create_update_or_create(self):
        obj, created = Author.objects.get_or_create(name='alice')
        self.assertFalse(created)
        obj, created = Author.objects.get_or_create(name='carl', defaults={'age': 5})
        self.assertTrue(created)
        self.assertEqual(obj.age, 5)
        obj, created = Author.objects.update_or_create(name='carl', defaults={'age': 6})
        self.assertFalse(created)
        self.assertEqual(Author.objects.get(name='carl').age, 6)

    def test_bulk_create_and_delete(self):
        Author.objects.bulk_create([Author(name='x'), Author(name='y')])
        self.assertEqual(Author.objects.count(), 4)
        deleted, per_model = Author.objects.filter(name__in=['x', 'y']).delete()
        self.assertEqual(deleted, 2)
        self.assertEqual(per_model, {'test_characterization_db.Author': 2, 'test_characterization_db.Book': 0})

    def test_cascade_delete(self):
        deleted, per_model = self.a.delete()
        self.assertEqual(deleted, 3)
        self.assertEqual(per_model['test_characterization_db.Book'], 2)

    def test_queryset_is_lazy_and_cached(self):
        qs = Author.objects.all()
        with self.assertNumQueries(0):
            qs.filter(age=1)
        with self.assertNumQueries(1):
            list(qs)
            list(qs)

    def test_select_related_and_prefetch(self):
        with self.assertNumQueries(1):
            [b.author.name for b in Book.objects.select_related('author')]
        with self.assertNumQueries(2):
            [list(a.books.all()) for a in Author.objects.prefetch_related('books')]

    def test_distinct_union_reverse(self):
        self.assertEqual(Author.objects.filter(books__pages__gte=0).distinct().count(), 1)
        u = Author.objects.order_by().filter(name='alice').union(Author.objects.order_by().filter(name='bob'))
        self.assertEqual(u.count(), 2)
        self.assertEqual(list(Author.objects.reverse()), [self.b, self.a])

    def test_query_str(self):
        sql = str(Author.objects.filter(name='alice').query)
        self.assertIn('WHERE', sql)
        self.assertIn('ORDER BY', sql)


class ModelInstanceTests(TestCase):
    def test_save_and_refresh(self):
        a = Author(name='z')
        self.assertIsNone(a.pk)
        a.save()
        self.assertIsNotNone(a.pk)
        Author.objects.filter(pk=a.pk).update(age=9)
        self.assertEqual(a.age, 0)
        a.refresh_from_db()
        self.assertEqual(a.age, 9)

    def test_equality_hash_repr(self):
        a = Author.objects.create(name='z')
        self.assertEqual(a, Author.objects.get(pk=a.pk))
        self.assertEqual(hash(a), hash(a.pk))
        self.assertNotEqual(Author(), Author())
        self.assertEqual(repr(a), '<Author: Author object (%s)>' % a.pk)
        with self.assertRaises(TypeError):
            hash(Author())

    def test_meta(self):
        opts = Author._meta
        self.assertEqual(opts.label, 'test_characterization_db.Author')
        self.assertEqual(opts.db_table, 'test_characterization_db_author')
        self.assertEqual({f.name for f in opts.get_fields()}, {'books', 'id', 'name', 'age'})
        self.assertIsInstance(Book._meta.get_field('author'), models.ForeignKey)
        self.assertTrue(Book._meta.get_field('pages').null)

    def test_update_fields_and_deferred(self):
        a = Author.objects.create(name='z', age=1)
        a.age = 2
        a.name = 'q'
        a.save(update_fields=['age'])
        a = Author.objects.get(pk=a.pk)
        self.assertEqual((a.name, a.age), ('z', 2))
        d = Author.objects.only('name').get(pk=a.pk)
        self.assertEqual(d.get_deferred_fields(), {'age'})

    def test_related_manager(self):
        a = Author.objects.create(name='z')
        a.books.create(title='x')
        self.assertEqual(a.books.count(), 1)
        self.assertEqual(Book.objects.get().author, a)

    def test_atomic_rollback(self):
        try:
            with transaction.atomic():
                Author.objects.create(name='gone')
                raise ValueError
        except ValueError:
            pass
        self.assertFalse(Author.objects.exists())


class ExpressionTests(TestCase):
    def test_q_structure(self):
        q = Q(a=1) & Q(b=2)
        self.assertEqual(q.connector, 'AND')
        self.assertEqual(sorted(q.children), [('a', 1), ('b', 2)])
        self.assertTrue((~Q(a=1)).negated)

    def test_f_repr_and_value(self):
        self.assertEqual(repr(F('x')), "F(x)")
        self.assertEqual(Value(3).value, 3)
