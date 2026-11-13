from decimal import Decimal

from django.core.exceptions import FieldDoesNotExist, FieldError
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import (
    Avg, Case, Count, ExpressionWrapper, F, IntegerField, Max, OuterRef, Q,
    Subquery, Sum, Value, When, Window,
)
from django.db.models.functions import Coalesce, Lag, Upper
from django.test import TestCase, skipUnlessDBFeature

from .models import Author, Book, Tag


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='alice', age=30)
        cls.a2 = Author.objects.create(name='bob', age=None)
        cls.b1 = Book.objects.create(title='A', price='10.50', author=cls.a1)
        cls.b2 = Book.objects.create(title='B', price='20.25', author=cls.a1)
        cls.b3 = Book.objects.create(title='C', price='5.00', author=cls.a2)


class QuerySetTests(Base):
    def test_lazy_and_cached(self):
        qs = Book.objects.all()
        self.assertIsNone(qs._result_cache)
        with self.assertNumQueries(1):
            list(qs)
            list(qs)
            len(qs)

    def test_default_ordering_and_reverse(self):
        self.assertEqual([b.title for b in Book.objects.all()], ['A', 'B', 'C'])
        self.assertEqual([b.title for b in Book.objects.reverse()], ['C', 'B', 'A'])

    def test_filter_exclude_q(self):
        self.assertEqual(Book.objects.filter(price__gt=10).count(), 2)
        self.assertEqual(Book.objects.exclude(author=self.a1).get(), self.b3)
        qs = Book.objects.filter(Q(title='A') | Q(author__name='bob'))
        self.assertEqual(set(qs), {self.b1, self.b3})
        self.assertEqual(Book.objects.filter(~Q(title='A')).count(), 2)

    def test_lookups_across_relations(self):
        self.assertEqual(Author.objects.filter(books__price__gte=20).get(), self.a1)
        self.assertEqual(Author.objects.filter(age__isnull=True).get(), self.a2)
        self.assertEqual(Book.objects.filter(title__in=['A', 'C']).count(), 2)
        self.assertEqual(Book.objects.filter(title__startswith='a').count(), 1)

    def test_get_errors(self):
        with self.assertRaises(Book.DoesNotExist):
            Book.objects.get(title='Z')
        with self.assertRaises(Book.MultipleObjectsReturned):
            Book.objects.get(author=self.a1)
        with self.assertRaises(FieldError):
            Book.objects.filter(nope=1)

    def test_values_and_values_list(self):
        self.assertEqual(
            list(Book.objects.values('title', 'author__name')[:1]),
            [{'title': 'A', 'author__name': 'alice'}],
        )
        self.assertEqual(list(Book.objects.values_list('title', flat=True)), ['A', 'B', 'C'])
        self.assertEqual(Book.objects.values_list('title', 'price').first(), ('A', Decimal('10.50')))
        with self.assertRaises(TypeError):
            Book.objects.values_list('title', 'price', flat=True)

    def test_slicing(self):
        self.assertEqual([b.title for b in Book.objects.all()[1:]], ['B', 'C'])
        with self.assertRaises(AssertionError):
            Book.objects.all()[-1]
        with self.assertRaises(AssertionError):
            Book.objects.all()[1:2].filter(title='A')

    def test_first_last_exists_earliest(self):
        self.assertEqual(Book.objects.first(), self.b1)
        self.assertEqual(Book.objects.last(), self.b3)
        self.assertIsNone(Book.objects.none().first())
        self.assertFalse(Book.objects.none().exists())
        self.assertEqual(Book.objects.earliest('price'), self.b3)
        self.assertEqual(Book.objects.latest('price'), self.b2)

    def test_in_bulk(self):
        self.assertEqual(Book.objects.in_bulk([self.b1.pk]), {self.b1.pk: self.b1})
        self.assertEqual(Author.objects.in_bulk(['bob'], field_name='name'), {'bob': self.a2})
        with self.assertRaises(ValueError):
            Book.objects.in_bulk(['A'], field_name='title')

    def test_get_or_create_update_or_create(self):
        obj, created = Tag.objects.get_or_create(label='x')
        self.assertTrue(created)
        obj2, created = Tag.objects.get_or_create(label='x')
        self.assertFalse(created)
        self.assertEqual(obj, obj2)
        _, created = Tag.objects.update_or_create(label='x', defaults={'label': 'y'})
        self.assertFalse(created)
        self.assertEqual(Tag.objects.get().label, 'y')

    def test_bulk_create_update_delete(self):
        tags = Tag.objects.bulk_create([Tag(label='a'), Tag(label='b')])
        self.assertEqual(len(tags), 2)
        tags = list(Tag.objects.order_by('label'))
        for t in tags:
            t.label += '!'
        self.assertIsNone(Tag.objects.bulk_update(tags, ['label']))
        self.assertEqual(Tag.objects.filter(label__endswith='!').update(label='z'), 2)
        total, per_model = Tag.objects.all().delete()
        self.assertEqual((total, per_model), (2, {'test_characterization_models.Tag': 2}))

    def test_cascade_delete_counts(self):
        total, per_model = Author.objects.filter(pk=self.a1.pk).delete()
        self.assertEqual(total, 3)
        self.assertEqual(per_model['test_characterization_models.Book'], 2)

    def test_unique_violation(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            Author.objects.create(name='alice')

    def test_set_operations(self):
        qs1 = Book.objects.filter(title='A').order_by()
        qs2 = Book.objects.filter(title='C').order_by()
        self.assertEqual(len(qs1.union(qs2)), 2)
        self.assertEqual(list(qs1.intersection(qs2)), [])
        self.assertEqual(list(qs1 | qs2), [self.b1, self.b3])

    def test_select_related_and_prefetch(self):
        with self.assertNumQueries(1):
            [b.author.name for b in Book.objects.select_related('author')]
        with self.assertNumQueries(2):
            [list(a.books.all()) for a in Author.objects.prefetch_related('books')]

    def test_defer_only(self):
        b = Book.objects.only('title').get(pk=self.b1.pk)
        self.assertIn('price', b.get_deferred_fields())
        with self.assertNumQueries(1):
            b.price

    def test_distinct(self):
        self.assertEqual(Author.objects.filter(books__price__gt=1).distinct().count(), 2)
        self.assertEqual(Author.objects.filter(books__price__gt=1).count(), 3)


class ExpressionTests(Base):
    def test_aggregate(self):
        self.assertEqual(
            Book.objects.aggregate(s=Sum('price'), m=Max('price'), c=Count('id')),
            {'s': Decimal('35.75'), 'm': Decimal('20.25'), 'c': 3},
        )
        self.assertIsNotNone(Book.objects.aggregate(Avg('id'))['id__avg'])
        self.assertEqual(Book.objects.none().aggregate(s=Sum('price')), {'s': None})
        self.assertEqual(Book.objects.none().aggregate(c=Count('id')), {'c': 0})

    def test_annotate_group_by(self):
        qs = Author.objects.annotate(n=Count('books')).order_by('name')
        self.assertEqual([(a.name, a.n) for a in qs], [('alice', 2), ('bob', 1)])
        qs = Author.objects.annotate(n=Count('books')).filter(n__gt=1)
        self.assertEqual(list(qs), [self.a1])
        grouped = Book.objects.values('author__name').annotate(t=Sum('price')).order_by('author__name')
        self.assertEqual(list(grouped), [
            {'author__name': 'alice', 't': Decimal('30.75')},
            {'author__name': 'bob', 't': Decimal('5.00')},
        ])

    def test_f_update_and_expressions(self):
        Author.objects.update(age=Coalesce('age', 0) + 1)
        self.assertEqual(sorted(Author.objects.values_list('age', flat=True)), [1, 31])
        qs = Book.objects.annotate(
            u=Upper('title'),
            x=ExpressionWrapper(F('price') * 2, output_field=Book._meta.get_field('price')),
        )
        self.assertEqual(qs.first().u, 'A')
        self.assertEqual(qs.first().x, Decimal('21.00'))

    def test_case_when_and_subquery(self):
        qs = Book.objects.annotate(
            cheap=Case(When(price__lt=10, then=Value(1)), default=Value(0), output_field=IntegerField())
        )
        self.assertEqual([b.cheap for b in qs], [0, 0, 1])
        top = Book.objects.filter(author=OuterRef('pk')).order_by('-price')
        qs = Author.objects.annotate(top=Subquery(top.values('title')[:1])).order_by('name')
        self.assertEqual([a.top for a in qs], ['B', 'C'])

    def test_window_lag_integer(self):
        qs = Book.objects.annotate(prev=Window(Lag('id'), order_by=F('title').asc()))
        self.assertEqual([b.prev for b in qs], [None, self.b1.pk, self.b2.pk])

    @skipUnlessDBFeature('supports_over_clause')
    def test_window_lag_decimal(self):
        qs = Book.objects.annotate(prev=Window(Lag('price'), order_by=F('title').asc()))
        if connection.vendor == 'sqlite':
            # SQLite wraps the window function in CAST(...) before OVER.
            with self.assertRaises(OperationalError):
                list(qs)
        else:
            self.assertEqual([b.prev for b in qs], [None, Decimal('10.50'), Decimal('20.25')])


class ModelInstanceTests(Base):
    def test_meta_api(self):
        opts = Book._meta
        self.assertEqual(opts.label, 'test_characterization_models.Book')
        self.assertEqual(opts.pk.name, 'id')
        self.assertEqual([f.name for f in opts.concrete_fields], ['id', 'title', 'price', 'author'])
        self.assertEqual(opts.get_field('author').related_model, Author)
        self.assertEqual(Author._meta.get_field('books').related_model, Book)
        with self.assertRaises(FieldDoesNotExist):
            opts.get_field('nope')

    def test_save_refresh_and_equality(self):
        b = Book.objects.get(pk=self.b1.pk)
        b.title = 'Z'
        b.save(update_fields=['title'])
        self.b1.refresh_from_db()
        self.assertEqual(self.b1.title, 'Z')
        self.assertEqual(b, self.b1)
        self.assertNotEqual(b, self.b2)
        self.assertNotEqual(Book(), Book())

    def test_unsaved_pk_and_delete(self):
        t = Tag(label='q')
        self.assertIsNone(t.pk)
        t.save()
        pk = t.pk
        t.delete()
        self.assertIsNone(t.pk)
        self.assertFalse(Tag.objects.filter(pk=pk).exists())

    def test_m2m_manager(self):
        t = Tag.objects.create(label='t')
        self.b1.tags.add(t)
        self.assertEqual(list(t.book_set.all()), [self.b1])
        self.b1.tags.remove(t)
        self.assertEqual(self.b1.tags.count(), 0)
        self.b1.tags.set([t])
        self.b1.tags.clear()
        self.assertEqual(t.book_set.count(), 0)

    def test_reverse_fk_manager(self):
        self.assertEqual(list(self.a1.books.all()), [self.b1, self.b2])
        self.assertEqual(self.a1.books.filter(price__gt=15).get(), self.b2)
        self.assertEqual(self.b1.author_id, self.a1.pk)

    def test_repr(self):
        self.assertEqual(str(Author(name='x')), 'Author object (None)')
        self.assertEqual(repr(Author(pk=3)), '<Author: Author object (3)>')
