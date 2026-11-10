from django.core.exceptions import FieldError
from django.db import connection, models
from django.db.models import Count, F, Q, Sum, Value
from django.db.models.functions import Upper
from django.db.models.sql import Query
from django.db.models.sql.constants import INNER, LOUTER
from django.test import TestCase

from .models import Author, Book


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name="alice", age=30)
        cls.a2 = Author.objects.create(name="bob", age=None)
        Book.objects.create(title="b1", author=cls.a1, pages=10)
        Book.objects.create(title="b2", author=cls.a1, pages=20)

    def test_filter_exclude_and_null(self):
        self.assertEqual(list(Author.objects.filter(age=30)), [self.a1])
        # exclude on a nullable column also keeps NULL rows
        self.assertEqual(list(Author.objects.exclude(age=30)), [self.a2])
        self.assertEqual(list(Author.objects.filter(age__isnull=True)), [self.a2])

    def test_lookups_across_relations(self):
        self.assertEqual(Author.objects.filter(books__pages__gt=15).get(), self.a1)
        self.assertEqual(Book.objects.filter(author__name__startswith="al").count(), 2)

    def test_q_objects(self):
        qs = Author.objects.filter(Q(name="alice") | Q(name="bob")).order_by("name")
        self.assertEqual([a.name for a in qs], ["alice", "bob"])
        self.assertEqual(Author.objects.filter(~Q(name="alice")).get(), self.a2)

    def test_get_errors(self):
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name="zed")
        with self.assertRaises(Book.MultipleObjectsReturned):
            Book.objects.get(author=self.a1)

    def test_unknown_field(self):
        with self.assertRaises(FieldError):
            list(Author.objects.filter(nope=1))

    def test_values_and_values_list(self):
        self.assertEqual(
            list(Book.objects.order_by("title").values("title", "pages")),
            [{"title": "b1", "pages": 10}, {"title": "b2", "pages": 20}],
        )
        self.assertEqual(
            list(Book.objects.order_by("title").values_list("title", flat=True)),
            ["b1", "b2"],
        )
        self.assertEqual(
            Book.objects.order_by("title").values_list("title", named=True)[0].title,
            "b1",
        )

    def test_aggregate_and_annotate(self):
        self.assertEqual(Book.objects.aggregate(total=Sum("pages")), {"total": 30})
        self.assertEqual(Book.objects.filter(pages__gt=100).aggregate(t=Sum("pages")), {"t": None})
        qs = Author.objects.annotate(n=Count("books")).order_by("name")
        self.assertEqual([(a.name, a.n) for a in qs], [("alice", 2), ("bob", 0)])

    def test_expressions(self):
        Book.objects.update(pages=F("pages") + 1)
        self.assertEqual(
            sorted(Book.objects.values_list("pages", flat=True)), [11, 21]
        )
        a = Author.objects.annotate(u=Upper("name"), one=Value(1)).get(pk=self.a1.pk)
        self.assertEqual((a.u, a.one), ("ALICE", 1))

    def test_ordering_slicing_and_exists(self):
        self.assertEqual(list(Author.objects.order_by("-name")[:1]), [self.a2])
        self.assertEqual(list(Author.objects.order_by("name")[1:]), [self.a2])
        self.assertTrue(Author.objects.filter(name="bob").exists())
        self.assertFalse(Author.objects.filter(name="zed").exists())
        with self.assertRaises(ValueError):
            Author.objects.all()[-1]

    def test_slice_then_filter_forbidden(self):
        with self.assertRaisesMessage(
            TypeError, "Cannot filter a query once a slice has been taken."
        ):
            Author.objects.all()[:1].filter(name="x")

    def test_none_and_empty_in(self):
        self.assertEqual(list(Author.objects.none()), [])
        self.assertEqual(list(Author.objects.filter(pk__in=[])), [])

    def test_in_bulk_and_iterator(self):
        self.assertEqual(
            Author.objects.in_bulk([self.a1.pk]), {self.a1.pk: self.a1}
        )
        self.assertEqual(len(list(Author.objects.iterator())), 2)

    def test_distinct_and_union(self):
        self.assertEqual(Book.objects.values("author").distinct().count(), 1)
        qs = Author.objects.filter(name="alice").union(Author.objects.filter(name="bob"))
        self.assertEqual(qs.count(), 2)

    def test_select_related_avoids_queries(self):
        book = Book.objects.select_related("author").first()
        with self.assertNumQueries(0):
            book.author.name

    def test_prefetch_related(self):
        with self.assertNumQueries(2):
            authors = list(Author.objects.prefetch_related("books").order_by("name"))
            self.assertEqual(len(authors[0].books.all()), 2)

    def test_queryset_caching_and_clone(self):
        qs = Author.objects.all()
        len(qs)
        with self.assertNumQueries(0):
            len(qs)
        self.assertIsNot(qs.filter(name="x"), qs)

    def test_only_defer(self):
        a = Author.objects.only("name").get(pk=self.a1.pk)
        self.assertIn("age", a.get_deferred_fields())
        with self.assertNumQueries(1):
            self.assertEqual(a.age, 30)


class WriteTests(TestCase):
    def test_bulk_create_and_update(self):
        objs = Author.objects.bulk_create([Author(name="a"), Author(name="b")])
        self.assertEqual(len(objs), 2)
        for o in objs:
            o.age = 5
        self.assertEqual(Author.objects.bulk_update(objs, ["age"]), 2)
        self.assertEqual(Author.objects.filter(age=5).count(), 2)

    def test_bulk_create_ignore_conflicts(self):
        Author.objects.create(name="a", age=1)
        Author.objects.bulk_create([Author(name="a", age=2)], ignore_conflicts=True)
        self.assertEqual(Author.objects.get(name="a").age, 1)

    def test_bulk_create_update_conflicts(self):
        Author.objects.create(name="a", age=1)
        Author.objects.bulk_create(
            [Author(name="a", age=2)],
            update_conflicts=True,
            unique_fields=["name"],
            update_fields=["age"],
        )
        self.assertEqual(Author.objects.get(name="a").age, 2)

    def test_bulk_create_update_conflicts_validation(self):
        with self.assertRaises(ValueError):
            Author.objects.bulk_create(
                [Author(name="a")], ignore_conflicts=True, update_conflicts=True
            )
        with self.assertRaises(ValueError):
            Author.objects.bulk_create(
                [Author(name="a")], update_conflicts=True, update_fields=[]
            )

    def test_get_or_create_and_update_or_create(self):
        a, created = Author.objects.get_or_create(name="x", defaults={"age": 1})
        self.assertTrue(created)
        a, created = Author.objects.get_or_create(name="x", defaults={"age": 2})
        self.assertFalse(created)
        self.assertEqual(a.age, 1)
        a, created = Author.objects.update_or_create(name="x", defaults={"age": 9})
        self.assertFalse(created)
        self.assertEqual(Author.objects.get(name="x").age, 9)

    def test_update_delete_return_values(self):
        a = Author.objects.create(name="x")
        Book.objects.create(title="t", author=a)
        self.assertEqual(Author.objects.filter(name="x").update(age=3), 1)
        total, per_model = Author.objects.all().delete()
        self.assertEqual(total, 2)
        self.assertEqual(
            per_model,
            {"test_characterization_orm.Author": 1, "test_characterization_orm.Book": 1},
        )

    def test_save_force_flags(self):
        a = Author.objects.create(name="x")
        with self.assertRaises(Exception):
            Author(pk=a.pk, name="y").save(force_insert=True)
        with self.assertRaises(Exception):
            Author(pk=9999, name="y").save(force_update=True)

    def test_refresh_from_db_and_equality(self):
        a = Author.objects.create(name="x")
        Author.objects.filter(pk=a.pk).update(age=7)
        a.refresh_from_db()
        self.assertEqual(a.age, 7)
        self.assertEqual(a, Author.objects.get(pk=a.pk))
        self.assertNotEqual(Author(), Author())

    def test_related_manager(self):
        a = Author.objects.create(name="x")
        a.books.create(title="t")
        self.assertEqual(a.books.count(), 1)
        self.assertEqual(Book.objects.get().author, a)


class SqlQueryTests(TestCase):
    def test_query_str_and_where(self):
        q = Author.objects.filter(name="x").query
        self.assertIsInstance(q, Query)
        self.assertIn('WHERE', str(q))
        self.assertEqual(len(q.where.children), 1)

    def test_empty_result_set_sql(self):
        from django.core.exceptions import EmptyResultSet

        with self.assertRaises(EmptyResultSet):
            str(Author.objects.filter(pk__in=[]).query)

    def test_db_column_used_in_sql(self):
        sql = str(Book.objects.values("title").query)
        self.assertIn("book_title", sql)

    def test_join_types(self):
        q = Book.objects.filter(author__name="a").query
        self.assertEqual([j.join_type for j in q.alias_map.values()][-1], INNER)
        q = Author.objects.filter(Q(books__pages=1) | Q(age=1)).query
        self.assertIn(LOUTER, [j.join_type for j in q.alias_map.values()])

    def test_query_clone_independent(self):
        q = Author.objects.all().query
        c = q.clone()
        c.add_q(Q(name="x"))
        self.assertEqual(len(q.where.children), 0)
        self.assertEqual(len(c.where.children), 1)

    def test_get_aggregation_and_count(self):
        Author.objects.create(name="x")
        self.assertEqual(Author.objects.all().query.get_count(using="default"), 1)

    def test_explain_and_raw(self):
        Author.objects.create(name="x")
        raw = Author.objects.raw("SELECT * FROM %s" % connection.ops.quote_name(Author._meta.db_table))
        self.assertEqual([a.name for a in raw], ["x"])
        self.assertIsInstance(Author.objects.all().explain(), str)


class MetaTests(TestCase):
    def test_options(self):
        opts = Author._meta
        self.assertEqual(opts.db_table, "test_characterization_orm_author")
        self.assertEqual(opts.pk.name, "id")
        self.assertIsInstance(opts.pk, models.AutoField)
        self.assertEqual(
            sorted(f.name for f in opts.get_fields()), ["age", "books", "id", "name"]
        )
        self.assertEqual(Book._meta.get_field("title").column, "book_title")
        self.assertTrue(Author._meta.get_field("books").auto_created)
