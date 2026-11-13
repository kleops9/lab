from django.core.exceptions import FieldDoesNotExist, MultipleObjectsReturned
from django.db import models
from django.db.models import (
    Avg, Count, F, Max, Q, Sum, Value,
)
from django.db.models.functions import Upper
from django.test import TestCase

from .models import Author, Book, Child, Place, Restaurant


class OptionsTests(TestCase):
    def test_meta_basics(self):
        opts = Author._meta
        self.assertEqual(opts.label, 'test_characterization_models.Author')
        self.assertEqual(opts.model_name, 'author')
        self.assertEqual(opts.db_table, 'test_characterization_models_author')
        self.assertEqual(opts.ordering, ['name'])
        self.assertEqual(opts.pk.name, 'id')
        self.assertIsInstance(opts.pk, models.AutoField)

    def test_get_field(self):
        self.assertIsInstance(Author._meta.get_field('name'), models.CharField)
        with self.assertRaises(FieldDoesNotExist):
            Author._meta.get_field('nope')

    def test_reverse_relation_in_get_field(self):
        rel = Author._meta.get_field('books')
        self.assertTrue(rel.one_to_many)
        self.assertIs(rel.related_model, Book)

    def test_concrete_fields_include_parent(self):
        names = [f.name for f in Restaurant._meta.concrete_fields]
        self.assertEqual(names, ['id', 'name', 'place_ptr', 'stars'])
        self.assertEqual([f.name for f in Restaurant._meta.local_fields], ['place_ptr', 'stars'])
        self.assertIs(Restaurant._meta.parents[Place], Restaurant._meta.get_field('place_ptr'))

    def test_explicit_parent_link_wins_over_other_o2o(self):
        self.assertIs(Child._meta.parents[Child.__mro__[1]], Child._meta.get_field('base_ptr'))
        self.assertEqual(Child._meta.pk.name, 'base_ptr')


class InstanceTests(TestCase):
    def test_init_defaults_and_kwargs(self):
        a = Author(name='x')
        self.assertEqual(a.age, 0)
        self.assertIsNone(a.pk)
        self.assertTrue(a._state.adding)

    def test_init_unknown_kwarg(self):
        with self.assertRaisesMessage(TypeError, "got an unexpected keyword argument 'bogus'"):
            Author(bogus=1)

    def test_positional_args(self):
        a = Author(None, 'n', 5)
        self.assertEqual((a.name, a.age), ('n', 5))

    def test_equality_and_hash(self):
        a = Author.objects.create(name='a')
        self.assertEqual(a, Author.objects.get(pk=a.pk))
        self.assertEqual(hash(a), hash(a.pk))
        self.assertNotEqual(Author(name='a'), Author(name='a'))
        with self.assertRaisesMessage(TypeError, 'Model instances without primary key value are unhashable'):
            hash(Author())

    def test_save_and_refresh(self):
        a = Author.objects.create(name='a')
        self.assertFalse(a._state.adding)
        Author.objects.filter(pk=a.pk).update(name='b')
        a.refresh_from_db()
        self.assertEqual(a.name, 'b')
        a.refresh_from_db(fields=['age'])

    def test_save_update_fields(self):
        a = Author.objects.create(name='a', age=1)
        a.name, a.age = 'z', 9
        a.save(update_fields=['age'])
        a.refresh_from_db()
        self.assertEqual((a.name, a.age), ('a', 9))
        with self.assertRaises(ValueError):
            a.save(update_fields=['nope'])

    def test_force_insert_duplicate_pk_fails(self):
        a = Author.objects.create(name='a')
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            Author(pk=a.pk, name='b').save(force_insert=True)

    def test_delete_returns_counts(self):
        a = Author.objects.create(name='a')
        Book.objects.create(title='t', author=a)
        total, per = a.delete()
        self.assertEqual(total, 2)
        self.assertEqual(per, {'test_characterization_models.Author': 1,
                               'test_characterization_models.Book': 1})

    def test_multi_table_inheritance(self):
        r = Restaurant.objects.create(name='r', stars=3)
        self.assertEqual(Place.objects.get(pk=r.pk).restaurant.stars, 3)
        self.assertEqual(r.place_ptr_id, r.pk)
        total, per = r.delete()
        self.assertEqual(total, 2)
        self.assertFalse(Place.objects.exists())

    def test_deferred_fields(self):
        Author.objects.create(name='a', age=4)
        a = Author.objects.only('name').get()
        self.assertEqual(a.get_deferred_fields(), {'age'})
        with self.assertNumQueries(1):
            self.assertEqual(a.age, 4)

    def test_repr_str(self):
        a = Author(name='a')
        self.assertEqual(repr(a), '<Author: Author object (None)>')
        self.assertEqual(str(a), 'Author object (None)')

    def test_pickle_roundtrip(self):
        import pickle
        a = Author.objects.create(name='a')
        self.assertEqual(pickle.loads(pickle.dumps(a)), a)


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='bob', age=30)
        cls.a2 = Author.objects.create(name='alice', age=20)
        Book.objects.create(title='b1', author=cls.a1, pages=100)
        Book.objects.create(title='b2', author=cls.a1, pages=300)
        Book.objects.create(title='b3', author=cls.a2, pages=50)
        Book.objects.create(title='b4', pages=10)

    def test_default_ordering(self):
        self.assertEqual([a.name for a in Author.objects.all()], ['alice', 'bob'])
        self.assertEqual([a.name for a in Author.objects.order_by('-age')], ['bob', 'alice'])

    def test_lazy_and_cached(self):
        qs = Author.objects.all()
        with self.assertNumQueries(0):
            qs.filter(age=1)
        with self.assertNumQueries(1):
            list(qs)
            list(qs)

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name='zzz')
        with self.assertRaises(MultipleObjectsReturned):
            Author.objects.get(age__gte=0)

    def test_filter_exclude_q(self):
        self.assertEqual(Author.objects.filter(Q(age=30) | Q(name='alice')).count(), 2)
        self.assertEqual(Author.objects.exclude(age=30).get(), self.a2)
        self.assertEqual(Author.objects.filter(~Q(age=30)).get(), self.a2)

    def test_lookups_across_relations(self):
        self.assertEqual(Author.objects.filter(books__pages__gt=90).distinct().get(), self.a1)
        self.assertEqual(Book.objects.filter(author__isnull=True).get().title, 'b4')
        self.assertEqual(Book.objects.filter(title__in=['b1', 'b2']).count(), 2)

    def test_values_and_values_list(self):
        self.assertEqual(list(Author.objects.values_list('name', flat=True)), ['alice', 'bob'])
        self.assertEqual(Author.objects.filter(age=30).values('name', 'age').get(),
                         {'name': 'bob', 'age': 30})
        self.assertEqual(Author.objects.values_list('name', 'age').first(), ('alice', 20))

    def test_aggregate(self):
        res = Book.objects.aggregate(total=Sum('pages'), mx=Max('pages'), n=Count('id'))
        self.assertEqual(res, {'total': 460, 'mx': 300, 'n': 4})
        self.assertEqual(Author.objects.aggregate(Avg('age')), {'age__avg': 25.0})

    def test_annotate_count(self):
        counts = {a.name: a.n for a in Author.objects.annotate(n=Count('books'))}
        self.assertEqual(counts, {'alice': 1, 'bob': 2})

    def test_values_annotate_groupby(self):
        rows = Book.objects.values('author').annotate(t=Sum('pages')).order_by('author')
        self.assertEqual(sorted(r['t'] for r in rows), [10, 50, 400])

    def test_f_and_functions(self):
        Author.objects.update(age=F('age') + 1)
        self.assertEqual(sorted(Author.objects.values_list('age', flat=True)), [21, 31])
        a = Author.objects.annotate(u=Upper('name'), c=Value(1, output_field=models.IntegerField())).get(name='bob')
        self.assertEqual((a.u, a.c), ('BOB', 1))

    def test_update_delete_return_counts(self):
        self.assertEqual(Book.objects.filter(pages__lt=100).update(pages=0), 2)
        n, _ = Book.objects.filter(pages=0).delete()
        self.assertEqual(n, 2)

    def test_slicing_and_first_last(self):
        self.assertEqual(Book.objects.order_by('pages')[1:3].count(), 2)
        self.assertEqual(Book.objects.order_by('pages').first().title, 'b4')
        self.assertEqual(Book.objects.order_by('pages').last().title, 'b2')
        self.assertIsNone(Book.objects.none().first())
        with self.assertRaisesMessage(AssertionError, 'Negative indexing is not supported.'):
            Book.objects.all()[-1]

    def test_filter_after_slice_fails(self):
        with self.assertRaisesMessage(AssertionError, 'Cannot filter a query once a slice has been taken.'):
            Book.objects.all()[:2].filter(pages=1)

    def test_bulk_create_and_in_bulk(self):
        objs = Author.objects.bulk_create([Author(name='n1'), Author(name='n2')])
        self.assertEqual(len(objs), 2)
        found = Author.objects.in_bulk([self.a1.pk, 9999])
        self.assertEqual(list(found), [self.a1.pk])

    def test_get_or_create_update_or_create(self):
        a, created = Author.objects.get_or_create(name='bob', defaults={'age': 99})
        self.assertFalse(created)
        self.assertEqual(a.age, 30)
        a, created = Author.objects.update_or_create(name='bob', defaults={'age': 99})
        self.assertFalse(created)
        self.assertEqual(Author.objects.get(name='bob').age, 99)
        _, created = Author.objects.get_or_create(name='new')
        self.assertTrue(created)

    def test_select_related_prefetch(self):
        with self.assertNumQueries(1):
            [b.author for b in Book.objects.select_related('author')]
        with self.assertNumQueries(2):
            [list(a.books.all()) for a in Author.objects.prefetch_related('books')]

    def test_union_and_exists(self):
        qs = Author.objects.order_by().filter(age=30).values_list('name', flat=True).union(
            Author.objects.order_by().filter(age=20).values_list('name', flat=True))
        self.assertEqual(sorted(qs), ['alice', 'bob'])
        self.assertTrue(Author.objects.filter(name='bob').exists())

    def test_related_manager(self):
        self.assertEqual(self.a1.books.count(), 2)
        self.a1.books.create(title='new')
        self.assertEqual(self.a1.books.count(), 3)
        self.a1.books.remove(*self.a1.books.all())
        self.assertEqual(self.a1.books.count(), 0)
