from django.core.exceptions import FieldDoesNotExist, FieldError
from django.db import models
from django.db.models import (
    Avg, Case, Count, ExpressionWrapper, F, IntegerField, Max, Q, Sum, Value,
    When,
)
from django.db.models.functions import Coalesce, Upper
from django.test import TestCase

from .models import Author, Book


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='alice', age=30)
        cls.a2 = Author.objects.create(name='bob', age=None)
        Book.objects.create(title='x', price='10.50', author=cls.a1)
        Book.objects.create(title='y', price='5.00', author=cls.a1)
        Book.objects.create(title='z', price='1.00', author=cls.a2)

    def test_filter_exclude_get(self):
        self.assertEqual(Author.objects.filter(name='alice').count(), 1)
        self.assertEqual(list(Author.objects.exclude(name='alice')), [self.a2])
        self.assertEqual(Author.objects.get(pk=self.a1.pk), self.a1)

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name='nobody')
        with self.assertRaises(Author.MultipleObjectsReturned):
            Author.objects.get(name__in=['alice', 'bob'])

    def test_q_objects(self):
        qs = Author.objects.filter(Q(name='alice') | Q(age__isnull=True))
        self.assertEqual(qs.count(), 2)
        self.assertEqual(Author.objects.filter(~Q(name='alice')).get(), self.a2)

    def test_lookups(self):
        self.assertEqual(Author.objects.filter(name__startswith='al').get(), self.a1)
        self.assertEqual(Author.objects.filter(name__iexact='BOB').get(), self.a2)
        self.assertEqual(Book.objects.filter(price__gt=2).count(), 2)
        self.assertEqual(Book.objects.filter(author__name='bob').get().title, 'z')

    def test_invalid_lookup_field(self):
        with self.assertRaises(FieldError):
            Author.objects.filter(nope=1)
        with self.assertRaises(FieldError):
            Author.objects.filter(name__bogus=1)

    def test_ordering_slicing(self):
        self.assertEqual([b.title for b in Book.objects.order_by('-price')], ['x', 'y', 'z'])
        self.assertEqual([b.title for b in Book.objects.order_by('price')[1:]], ['y', 'x'])
        self.assertEqual(Book.objects.order_by('title').first().title, 'x')
        self.assertEqual(Book.objects.order_by('title').last().title, 'z')
        self.assertIsNone(Book.objects.none().first())

    def test_negative_index_rejected(self):
        with self.assertRaises(AssertionError):
            Book.objects.all()[-1]

    def test_filter_after_slice_rejected(self):
        with self.assertRaises(AssertionError):
            Book.objects.all()[:1].filter(title='x')

    def test_values_and_values_list(self):
        self.assertEqual(
            list(Author.objects.order_by('name').values('name')),
            [{'name': 'alice'}, {'name': 'bob'}],
        )
        self.assertEqual(
            list(Author.objects.order_by('name').values_list('name', flat=True)),
            ['alice', 'bob'],
        )
        self.assertEqual(
            Author.objects.values_list('name', 'age').get(name='alice'), ('alice', 30)
        )

    def test_flat_requires_single_field(self):
        with self.assertRaises(TypeError):
            Author.objects.values_list('name', 'age', flat=True)

    def test_in_bulk_and_exists(self):
        self.assertEqual(Author.objects.in_bulk([self.a1.pk]), {self.a1.pk: self.a1})
        self.assertTrue(Author.objects.filter(name='alice').exists())
        self.assertFalse(Author.objects.filter(name='zed').exists())

    def test_get_or_create_update_or_create(self):
        obj, created = Author.objects.get_or_create(name='alice')
        self.assertFalse(created)
        obj, created = Author.objects.get_or_create(name='carol', defaults={'age': 5})
        self.assertTrue(created)
        self.assertEqual(obj.age, 5)
        obj, created = Author.objects.update_or_create(name='carol', defaults={'age': 6})
        self.assertFalse(created)
        self.assertEqual(Author.objects.get(name='carol').age, 6)

    def test_update_delete_return_values(self):
        self.assertEqual(Author.objects.filter(age=None).update(age=1), 1)
        total, per_model = Book.objects.filter(author=self.a1).delete()
        self.assertEqual(total, 2)
        self.assertEqual(per_model, {'test_characterization_models.Book': 2})

    def test_cascade_delete(self):
        total, per_model = self.a1.delete()
        self.assertEqual(total, 3)
        self.assertEqual(Book.objects.count(), 1)

    def test_bulk_create(self):
        objs = Author.objects.bulk_create([Author(name='p'), Author(name='q')])
        self.assertEqual(len(objs), 2)
        self.assertEqual(Author.objects.count(), 4)

    def test_bulk_update(self):
        a = Author.objects.get(name='alice')
        a.age = 99
        Author.objects.bulk_update([a], ['age'])
        self.assertEqual(Author.objects.get(name='alice').age, 99)

    def test_queryset_caching_and_lazy(self):
        qs = Author.objects.all()
        self.assertIsNone(qs._result_cache)
        with self.assertNumQueries(1):
            list(qs)
            list(qs)
            len(qs)

    def test_select_related_avoids_queries(self):
        with self.assertNumQueries(1):
            names = [b.author.name for b in Book.objects.select_related('author')]
        self.assertEqual(len(names), 3)

    def test_prefetch_related(self):
        with self.assertNumQueries(2):
            authors = list(Author.objects.prefetch_related('books').order_by('name'))
            counts = [len(a.books.all()) for a in authors]
        self.assertEqual(counts, [2, 1])

    def test_reverse_manager(self):
        self.assertEqual(self.a1.books.count(), 2)
        self.assertEqual(str(self.a1.books.filter(title='x').get().price), '10.50')

    def test_union_and_difference(self):
        a = Author.objects.filter(name='alice')
        b = Author.objects.filter(name='bob')
        self.assertEqual(a.union(b).count(), 2)
        self.assertEqual(list(a.union(b).intersection(b)), [self.a2])
        self.assertEqual(list(Author.objects.difference(b)), [self.a1])

    def test_distinct_and_defer_only(self):
        self.assertEqual(Book.objects.values('author').distinct().count(), 2)
        a = Author.objects.only('name').get(name='alice')
        self.assertNotIn('age', a.__dict__)
        with self.assertNumQueries(1):
            self.assertEqual(a.age, 30)


class AggregationAndExpressionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        a1 = Author.objects.create(name='alice', age=30)
        Author.objects.create(name='bob')
        Book.objects.create(title='x', price='10.50', author=a1)
        Book.objects.create(title='y', price='5.00', author=a1)

    def test_aggregate(self):
        res = Book.objects.aggregate(total=Sum('price'), n=Count('id'), top=Max('price'))
        self.assertEqual(float(res['total']), 15.5)
        self.assertEqual(res['n'], 2)
        self.assertEqual(Author.objects.aggregate(a=Avg('age')), {'a': 30.0})
        self.assertEqual(Book.objects.none().aggregate(s=Sum('price')), {'s': None})

    def test_annotate_count(self):
        qs = Author.objects.annotate(n=Count('books')).order_by('name')
        self.assertEqual([(a.name, a.n) for a in qs], [('alice', 2), ('bob', 0)])
        self.assertEqual(qs.filter(n__gt=0).count(), 1)

    def test_f_update_and_filter(self):
        Author.objects.filter(name='alice').update(age=F('age') + 1)
        self.assertEqual(Author.objects.get(name='alice').age, 31)

    def test_func_coalesce_case(self):
        qs = Author.objects.annotate(
            a=Coalesce('age', Value(0)), u=Upper('name'),
            c=Case(When(age__isnull=True, then=Value('none')), default=Value('some'),
                   output_field=models.CharField()),
        ).order_by('name')
        self.assertEqual([(x.a, x.u, x.c) for x in qs], [(30, 'ALICE', 'some'), (0, 'BOB', 'none')])

    def test_expression_wrapper(self):
        a = Author.objects.annotate(
            d=ExpressionWrapper(F('age') * 2, output_field=IntegerField())
        ).get(name='alice')
        self.assertEqual(a.d, 60)

    def test_mixed_types_without_output_field(self):
        with self.assertRaises(FieldError):
            list(Book.objects.annotate(x=F('price') + F('id')))


class ModelInstanceTests(TestCase):
    def test_meta_api(self):
        opts = Author._meta
        self.assertEqual(opts.label, 'test_characterization_models.Author')
        self.assertEqual([f.name for f in opts.concrete_fields], ['id', 'name', 'age'])
        self.assertEqual(opts.get_field('books').related_model, Book)
        with self.assertRaises(FieldDoesNotExist):
            opts.get_field('missing')

    def test_unsaved_state_and_equality(self):
        a = Author(name='n')
        self.assertIsNone(a.pk)
        self.assertTrue(a._state.adding)
        a.save()
        self.assertFalse(a._state.adding)
        self.assertEqual(a, Author.objects.get(pk=a.pk))
        self.assertNotEqual(Author(name='n'), Author(name='n'))
        self.assertEqual(str(a), 'Author object (%s)' % a.pk)

    def test_refresh_from_db_and_unknown_kwarg(self):
        a = Author.objects.create(name='n', age=1)
        Author.objects.filter(pk=a.pk).update(age=2)
        a.refresh_from_db()
        self.assertEqual(a.age, 2)
        with self.assertRaises(TypeError):
            Author(bogus=1)

    def test_save_update_fields(self):
        a = Author.objects.create(name='n', age=1)
        a.name, a.age = 'm', 5
        a.save(update_fields=['age'])
        a.refresh_from_db()
        self.assertEqual((a.name, a.age), ('n', 5))

    def test_fk_assignment_and_attname(self):
        a = Author.objects.create(name='n')
        b = Book(title='t', author=a)
        self.assertEqual(b.author_id, a.pk)
        with self.assertRaises(ValueError):
            Book(title='t', author='notauthor')

    def test_unsaved_related_save_fails(self):
        b = Book(title='t', author=Author(name='unsaved'))
        with self.assertRaises(ValueError):
            b.save()
