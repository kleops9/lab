from django.core.exceptions import EmptyResultSet, FieldDoesNotExist, FieldError
from django.db import connection
from django.db.models import Count, F, Q, Sum
from django.db.models.sql import (
    AggregateQuery,
    DeleteQuery,
    InsertQuery,
    Query,
    UpdateQuery,
)
from django.db.models.sql.constants import INNER, LOUTER
from django.db.models.sql.where import AND, OR, NothingNode, WhereNode
from django.test import TestCase

from .models import Author, Book


class QueryTests(TestCase):
    def test_subclasses(self):
        for cls in (UpdateQuery, DeleteQuery, InsertQuery, AggregateQuery):
            self.assertTrue(issubclass(cls, Query))

    def test_queryset_query(self):
        q = Book.objects.filter(pages=3).query
        self.assertIsInstance(q, Query)
        self.assertIs(q.model, Book)
        self.assertEqual(len(q.where.children), 1)

    def test_str_is_sql(self):
        sql = str(Book.objects.filter(pages=3).query)
        self.assertTrue(sql.startswith("SELECT"))
        self.assertIn('"pages" = 3', sql)

    def test_clone_is_independent(self):
        q = Query(Book)
        q2 = q.clone()
        q2.add_q(Q(pages=1))
        self.assertEqual(len(q.where.children), 0)
        self.assertEqual(len(q2.where.children), 1)

    def test_get_compiler_as_sql(self):
        q = Book.objects.filter(pages=3).query
        sql, params = q.get_compiler("default").as_sql()
        self.assertIn("WHERE", sql)
        self.assertEqual(params, (3,))

    def test_get_meta(self):
        self.assertIs(Query(Book).get_meta(), Book._meta)

    def test_default_state(self):
        q = Query(Book)
        self.assertFalse(q.distinct)
        self.assertTrue(q.default_cols)
        self.assertEqual(q.low_mark, 0)
        self.assertIsNone(q.high_mark)
        self.assertFalse(q.is_sliced)

    def test_slicing_marks(self):
        q = Book.objects.all()[2:5].query
        self.assertEqual((q.low_mark, q.high_mark), (2, 5))
        self.assertTrue(q.is_sliced)

    def test_set_limits_nested(self):
        q = Query(Book)
        q.set_limits(2, 10)
        q.set_limits(1, 3)
        self.assertEqual((q.low_mark, q.high_mark), (3, 5))

    def test_clear_limits(self):
        q = Book.objects.all()[1:2].query.clone()
        q.clear_limits()
        self.assertFalse(q.is_sliced)

    def test_get_count(self):
        Book.objects.create(title="a")
        Book.objects.create(title="b")
        self.assertEqual(Book.objects.all().query.get_count(using="default"), 2)

    def test_has_results(self):
        self.assertFalse(Book.objects.all().query.has_results(using="default"))
        Book.objects.create(title="a")
        self.assertTrue(Book.objects.all().query.has_results(using="default"))

    def test_get_aggregation(self):
        Book.objects.create(title="a", pages=3)
        Book.objects.create(title="b", pages=4)
        q = Book.objects.annotate(s=Sum("pages")).query
        self.assertEqual(q.get_aggregation("default", ["s"]), {"s": 7})
        # Unknown / empty aggregate names yield an empty result.
        self.assertEqual(Book.objects.all().query.get_aggregation("default", {}), {})

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            Book.objects.filter(nope=1)

    def test_names_to_path_relation(self):
        q = Query(Book)
        path, final, targets, rest = q.names_to_path(["author", "name"], Book._meta)
        self.assertEqual(len(path), 1)
        self.assertEqual(final.name, "name")
        self.assertEqual(rest, [])

    def test_join_types(self):
        inner = Book.objects.filter(author__name="x").query
        self.assertEqual(list(inner.alias_map.values())[-1].join_type, INNER)
        outer = Book.objects.order_by("author__name").query
        outer.get_compiler("default").as_sql()
        self.assertEqual(list(outer.alias_map.values())[-1].join_type, LOUTER)

    def test_table_alias(self):
        q = Query(Book)
        a = q.get_initial_alias()
        self.assertEqual(a, Book._meta.db_table)
        self.assertEqual(q.alias_refcount[a], 1)
        alias, created = q.table_alias(Book._meta.db_table)
        self.assertFalse(created)
        self.assertEqual(alias, a)
        alias2, created2 = q.table_alias(Book._meta.db_table, create=True)
        self.assertTrue(created2)
        self.assertNotEqual(alias2, a)

    def test_combinator(self):
        qs = Book.objects.values("title").union(Book.objects.values("title"))
        self.assertEqual(qs.query.combinator, "union")
        self.assertEqual(len(qs.query.combined_queries), 2)

    def test_annotation_group_by(self):
        q = Author.objects.annotate(n=Count("books")).query
        self.assertIn("n", q.annotations)
        self.assertIs(q.group_by, True)

    def test_f_annotation(self):
        q = Book.objects.annotate(p=F("pages")).query
        self.assertIn("p", q.annotation_select)

    def test_order_by_and_clear(self):
        q = Book.objects.order_by("title").query
        self.assertEqual(q.order_by, ("title",))
        q.clear_ordering(force=True)
        self.assertEqual(q.order_by, ())

    def test_deferred_loading(self):
        q = Book.objects.only("title").query
        self.assertEqual(q.deferred_loading, ({"title"}, False))


class SubqueryTests(TestCase):
    def setUp(self):
        self.a = Author.objects.create(name="a")
        self.b1 = Book.objects.create(title="x", pages=1, author=self.a)
        self.b2 = Book.objects.create(title="y", pages=2)

    def test_update_with_f(self):
        n = Book.objects.filter(pk=self.b1.pk).update(pages=F("pages") + 10)
        self.assertEqual(n, 1)
        self.b1.refresh_from_db()
        self.assertEqual(self.b1.pages, 11)

    def test_add_update_values(self):
        q = Book.objects.all().query.chain(UpdateQuery)
        q.add_update_values({"pages": 5})
        self.assertEqual(len(q.values), 1)
        self.assertEqual(q.values[0][0].name, "pages")

    def test_update_unknown_field(self):
        with self.assertRaises(FieldDoesNotExist):
            Book.objects.update(nope=1)

    def test_delete_query_sql(self):
        q = DeleteQuery(Book)
        q.add_q(Q(pk=self.b2.pk))
        sql, params = q.get_compiler("default").as_sql()
        self.assertTrue(sql.startswith("DELETE FROM"))
        self.assertEqual(params, (self.b2.pk,))

    def test_delete_result(self):
        res = Book.objects.filter(pk=self.b2.pk).delete()
        self.assertEqual(res, (1, {"test_characterization_sql.Book": 1}))

    def test_insert_query(self):
        q = InsertQuery(Book)
        q.insert_values([Book._meta.get_field("title")], [Book(title="z")])
        self.assertEqual(q.fields[0].name, "title")
        sql, params = q.get_compiler("default").as_sql()[0]
        self.assertTrue(sql.startswith("INSERT INTO"))
        self.assertEqual(list(params), ["z"])

    def test_in_subquery_and_exclude(self):
        qs = Book.objects.filter(author__in=Author.objects.all())
        self.assertEqual(list(qs), [self.b1])
        self.assertEqual(list(Book.objects.exclude(author=self.a)), [self.b2])


class WhereNodeTests(TestCase):
    def test_empty_where(self):
        compiler = Book.objects.all().query.get_compiler("default")
        self.assertEqual(WhereNode().as_sql(compiler, connection), ("", []))

    def test_none_raises_empty(self):
        with self.assertRaises(EmptyResultSet):
            Book.objects.none().query.get_compiler("default").as_sql()

    def test_empty_in(self):
        with self.assertRaises(EmptyResultSet):
            Book.objects.filter(pk__in=[]).query.get_compiler("default").as_sql()
        self.assertEqual(list(Book.objects.filter(pk__in=[])), [])

    def test_connectors(self):
        w = Book.objects.filter(Q(pages=1) | Q(pages=2)).query.where
        self.assertEqual(w.children[0].connector, OR)
        self.assertEqual(w.connector, AND)

    def test_nothing_node(self):
        with self.assertRaises(EmptyResultSet):
            NothingNode().as_sql(None, connection)

    def test_negated(self):
        w = Book.objects.exclude(pages=1).query.where
        self.assertTrue(w.children[0].negated)

    def test_contains_aggregate(self):
        q = Author.objects.annotate(n=Count("books")).filter(n__gt=1).query
        self.assertTrue(q.where.contains_aggregate)
        self.assertFalse(Book.objects.filter(pages=1).query.where.contains_aggregate)
