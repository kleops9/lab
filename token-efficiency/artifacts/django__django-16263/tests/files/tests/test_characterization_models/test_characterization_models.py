from django.core.exceptions import FieldDoesNotExist, FieldError
from django.db import connection
from django.db.models import Count, F, Q, Sum
from django.db.models.sql import Query
from django.db.models.sql.constants import INNER, LOUTER
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .models import Author, Book


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name="Ann", age=30)
        cls.a2 = Author.objects.create(name="Bob", age=40)
        Book.objects.create(title="B1", author=cls.a1, pages=10)
        Book.objects.create(title="B2", author=cls.a1, pages=20)
        Book.objects.create(title="B3", author=cls.a2, pages=30)

    def test_filter_chain_is_lazy(self):
        with self.assertNumQueries(0):
            qs = Author.objects.filter(age__gte=30).exclude(name="Bob")
        self.assertEqual(list(qs), [self.a1])

    def test_count_and_exists(self):
        self.assertEqual(Book.objects.count(), 3)
        self.assertTrue(Author.objects.filter(name="Ann").exists())
        self.assertFalse(Author.objects.filter(name="Zed").exists())

    def test_count_uses_result_cache(self):
        qs = Book.objects.all()
        list(qs)
        with self.assertNumQueries(0):
            self.assertEqual(qs.count(), 3)

    def test_count_with_annotation(self):
        qs = Author.objects.annotate(n=Count("books"))
        self.assertEqual(qs.count(), 2)
        with CaptureQueriesContext(connection) as ctx:
            qs.count()
        self.assertEqual(len(ctx), 1)

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name="Zed")
        with self.assertRaises(Author.MultipleObjectsReturned):
            Author.objects.get(age__gte=0)

    def test_aggregate_and_annotate(self):
        self.assertEqual(Book.objects.aggregate(total=Sum("pages")), {"total": 60})
        res = Author.objects.annotate(n=Count("books")).order_by("name")
        self.assertEqual([(a.name, a.n) for a in res], [("Ann", 2), ("Bob", 1)])

    def test_values_and_values_list(self):
        self.assertEqual(
            list(Author.objects.order_by("name").values("name")),
            [{"name": "Ann"}, {"name": "Bob"}],
        )
        self.assertEqual(
            list(Author.objects.order_by("age").values_list("age", flat=True)),
            [30, 40],
        )

    def test_f_expression_update(self):
        n = Book.objects.update(pages=F("pages") + 1)
        self.assertEqual(n, 3)
        self.assertEqual(
            sorted(Book.objects.values_list("pages", flat=True)), [11, 21, 31]
        )

    def test_q_objects(self):
        qs = Author.objects.filter(Q(name="Ann") | Q(age=40))
        self.assertEqual(qs.count(), 2)
        self.assertEqual(Author.objects.filter(~Q(name="Ann")).get(), self.a2)

    def test_related_lookup(self):
        self.assertEqual(Author.objects.filter(books__title="B3").get(), self.a2)
        self.assertEqual(self.a1.books.count(), 2)

    def test_delete_cascades(self):
        total, per_model = Author.objects.filter(name="Ann").delete()
        self.assertEqual(total, 3)
        self.assertEqual(per_model[Book._meta.label], 2)
        self.assertEqual(per_model[Author._meta.label], 1)

    def test_bulk_create(self):
        Author.objects.bulk_create([Author(name="C"), Author(name="D")])
        self.assertEqual(Author.objects.count(), 4)

    def test_slicing(self):
        qs = Book.objects.order_by("pages")
        self.assertEqual([b.title for b in qs[1:]], ["B2", "B3"])
        with self.assertRaises(ValueError):
            qs[-1]
        with self.assertRaises(TypeError):
            qs["a"]

    def test_in_bulk_and_get_or_create(self):
        self.assertEqual(set(Author.objects.in_bulk()), {self.a1.pk, self.a2.pk})
        _, created = Author.objects.get_or_create(name="Ann")
        self.assertFalse(created)
        _, created = Author.objects.get_or_create(name="New")
        self.assertTrue(created)

    def test_none_and_union(self):
        self.assertEqual(list(Author.objects.none()), [])
        u = Author.objects.filter(name="Ann").union(Author.objects.filter(name="Bob"))
        self.assertEqual(u.count(), 2)

    def test_invalid_lookups(self):
        with self.assertRaises(FieldError):
            Author.objects.filter(nope=1)
        with self.assertRaises(FieldError):
            Author.objects.filter(name__bogus=1)


class QueryTests(TestCase):
    def test_str_and_clone_independent(self):
        q = Author.objects.filter(name="x").query
        self.assertIn("WHERE", str(q))
        c = q.clone()
        c.add_q(Q(age=1))
        self.assertEqual(len(q.where.children), 1)
        self.assertEqual(len(c.where.children), 2)

    def test_join_types(self):
        q = Query(Book)
        q.add_q(Q(author__name="a"))
        self.assertEqual(list(q.alias_map.values())[-1].join_type, INNER)
        q = Query(Author)
        q.add_q(Q(books__title__isnull=True))
        self.assertIn(LOUTER, [j.join_type for j in q.alias_map.values()])

    def test_meta_and_default_cols(self):
        q = Query(Author)
        self.assertIs(q.get_meta(), Author._meta)
        self.assertTrue(q.default_cols)

    def test_ordering(self):
        q = Author.objects.order_by("-name").query
        self.assertEqual(q.order_by, ("-name",))
        q.clear_ordering(force=True)
        self.assertEqual(q.order_by, ())


class ModelTests(TestCase):
    def test_options(self):
        opts = Book._meta
        self.assertEqual(opts.label, "test_characterization_models.Book")
        self.assertEqual(opts.get_field("author").remote_field.model, Author)
        self.assertEqual(opts.pk.name, "id")
        with self.assertRaises(FieldDoesNotExist):
            opts.get_field("nope")
        names = [f.get_accessor_name() for f in Author._meta.related_objects]
        self.assertIn("books", names)

    def test_equality_repr_hash(self):
        a = Author(pk=1)
        self.assertEqual(a, Author(pk=1))
        self.assertNotEqual(a, Author(pk=2))
        self.assertEqual(repr(a), "<Author: Author object (1)>")
        self.assertEqual(hash(a), hash(1))
        with self.assertRaises(TypeError):
            hash(Author())

    def test_save_update_fields_and_refresh(self):
        a = Author.objects.create(name="Q")
        Author.objects.filter(pk=a.pk).update(name="R")
        a.name = "S"
        a.save(update_fields=["age"])
        a.refresh_from_db()
        self.assertEqual(a.name, "R")
