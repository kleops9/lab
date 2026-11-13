from django.core.exceptions import EmptyResultSet, FieldDoesNotExist, FieldError
from django.db import connection
from django.db.models import Count, F, Q
from django.db.models.sql import DeleteQuery, InsertQuery, Query, UpdateQuery
from django.db.models.sql.constants import INNER, LOUTER, ORDER_DIR
from django.db.models.sql.where import AND, OR, WhereNode
from django.test import TestCase

from .models import Author, Book


class QueryTests(TestCase):
    def test_new_query_defaults(self):
        q = Query(Book)
        self.assertIs(q.model, Book)
        self.assertFalse(q.distinct)
        self.assertEqual((q.low_mark, q.high_mark), (0, None))
        self.assertFalse(q.is_sliced)
        self.assertEqual(q.alias_map, {})

    def test_str_is_sql_with_params(self):
        q = Book.objects.filter(title="x").query
        self.assertEqual(
            str(q),
            'SELECT "test_characterization_sql_book"."id", '
            '"test_characterization_sql_book"."title", '
            '"test_characterization_sql_book"."pages", '
            '"test_characterization_sql_book"."author_id" '
            'FROM "test_characterization_sql_book" '
            'WHERE "test_characterization_sql_book"."title" = x',
        )

    def test_clone_is_independent(self):
        q = Query(Book)
        c = q.clone()
        c.add_q(Q(title="a"))
        self.assertTrue(c.where)
        self.assertFalse(q.where)

    def test_set_limits(self):
        q = Query(Book)
        q.set_limits(2, 5)
        self.assertEqual((q.low_mark, q.high_mark), (2, 5))
        q.set_limits(1, 2)  # relative to existing slice
        self.assertEqual((q.low_mark, q.high_mark), (3, 4))
        self.assertTrue(q.is_sliced)
        q.clear_limits()
        self.assertFalse(q.is_sliced)

    def test_filter_sliced_raises(self):
        with self.assertRaisesMessage(TypeError, "Cannot filter a query once a slice"):
            Book.objects.all()[:2].filter(title="x")

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            Book.objects.filter(nope=1)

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
        q = Book.objects.all().query
        q.add_annotation(Count("pages"), "n", is_summary=True)
        self.assertEqual(q.get_aggregation("default", ["n"]), {"n": 2})

    def test_join_types(self):
        self.assertEqual((INNER, LOUTER), ("INNER JOIN", "LEFT OUTER JOIN"))
        sql = str(Book.objects.filter(author__name="a").query)
        self.assertIn("INNER JOIN", sql)
        sql = str(Book.objects.filter(Q(author__name="a") | Q(title="t")).query)
        self.assertIn("LEFT OUTER JOIN", sql)

    def test_isnull_promotes_to_left_join(self):
        sql = str(Book.objects.filter(author__name__isnull=True).query)
        self.assertIn("LEFT OUTER JOIN", sql)

    def test_order_by_and_clear(self):
        q = Book.objects.order_by("-title").query
        self.assertEqual(q.order_by, ("-title",))
        q.clear_ordering(force=True)
        self.assertEqual(q.order_by, ())
        self.assertFalse(q.default_ordering)
        self.assertEqual(ORDER_DIR["ASC"], ("ASC", "DESC"))

    def test_combine_requires_same_model(self):
        with self.assertRaises(TypeError):
            Query(Book).combine(Query(Author), AND)

    def test_resolve_ref(self):
        q = Query(Book)
        col = q.resolve_ref("title")
        self.assertEqual(col.target.name, "title")
        with self.assertRaises(FieldError):
            q.resolve_ref("nope")

    def test_names_to_path(self):
        q = Query(Book)
        path, final, targets, rest = q.names_to_path(["author", "name"], Book._meta)
        self.assertEqual(len(path), 1)
        self.assertEqual(final.name, "name")
        self.assertEqual(rest, [])

    def test_deferred_loading(self):
        q = Book.objects.only("title").query
        self.assertEqual(q.deferred_loading, (frozenset({"title"}), False))
        q = Book.objects.defer("title").query
        self.assertEqual(q.deferred_loading, (frozenset({"title"}), True))

    def test_select_related_flag(self):
        self.assertFalse(Book.objects.all().query.select_related)
        self.assertIs(Book.objects.select_related().query.select_related, True)
        self.assertEqual(
            Book.objects.select_related("author").query.select_related,
            {"author": {}},
        )


class CompilerTests(TestCase):
    def test_as_sql_params(self):
        q = Book.objects.filter(pages__gt=3, title="a").query
        sql, params = q.get_compiler("default").as_sql()
        self.assertEqual(params, (3, "a"))
        self.assertTrue(sql.startswith("SELECT "))

    def test_empty_in_raises_emptyresultset(self):
        q = Book.objects.filter(pk__in=[]).query
        with self.assertRaises(EmptyResultSet):
            q.get_compiler("default").as_sql()
        self.assertEqual(list(Book.objects.filter(pk__in=[])), [])

    def test_limits_sql(self):
        sql, _ = Book.objects.all()[1:3].query.get_compiler("default").as_sql()
        self.assertTrue(sql.endswith("LIMIT 2 OFFSET 1"))

    def test_execute_sql_single_none_when_no_rows(self):
        comp = Book.objects.filter(title="zz").query.get_compiler("default")
        self.assertIsNone(comp.execute_sql("single"))

    def test_quote_name_unless_alias(self):
        comp = Book.objects.all().query.get_compiler("default")
        self.assertEqual(
            comp.quote_name_unless_alias("x"), connection.ops.quote_name("x")
        )
        self.assertEqual(
            comp.quote_name_unless_alias("test_characterization_sql_book"),
            '"test_characterization_sql_book"',
        )

    def test_values_list(self):
        Book.objects.create(title="a", pages=1)
        self.assertEqual(list(Book.objects.values_list("title", "pages")), [("a", 1)])

    def test_group_by_annotation(self):
        a = Author.objects.create(name="a")
        Book.objects.create(title="a", author=a)
        Book.objects.create(title="b", author=a)
        qs = Author.objects.annotate(n=Count("books"))
        self.assertEqual(qs[0].n, 2)
        self.assertIn("GROUP BY", str(qs.query))


class SubqueryTests(TestCase):
    def test_update_query(self):
        Book.objects.create(title="a", pages=1)
        q = Book.objects.all().query.chain(UpdateQuery)
        q.add_update_values({"pages": 9})
        self.assertEqual(q.get_compiler("default").execute_sql("cursor"), 1)
        self.assertEqual(Book.objects.get().pages, 9)

    def test_update_f_expression(self):
        Book.objects.create(title="a", pages=1)
        self.assertEqual(Book.objects.update(pages=F("pages") + 1), 1)
        self.assertEqual(Book.objects.get().pages, 2)

    def test_update_unknown_field(self):
        with self.assertRaises(FieldDoesNotExist):
            UpdateQuery(Book).add_update_values({"nope": 1})

    def test_delete_query(self):
        b = Book.objects.create(title="a")
        self.assertEqual(DeleteQuery(Book).delete_batch([b.pk], "default"), 1)
        self.assertFalse(Book.objects.exists())

    def test_insert_query(self):
        q = InsertQuery(Book)
        fields = [Book._meta.get_field("title"), Book._meta.get_field("pages")]
        q.insert_values(fields, [Book(title="z")])
        self.assertEqual(len(q.objs), 1)
        q.get_compiler("default").execute_sql(None)
        self.assertEqual(Book.objects.get().title, "z")


class WhereNodeTests(TestCase):
    def test_empty_where(self):
        w = WhereNode()
        self.assertFalse(w)
        self.assertEqual(w.connector, AND)
        self.assertEqual(w.as_sql(Query(Book).get_compiler("default"), connection), ("", []))

    def test_connectors(self):
        q = Query(Book)
        q.add_q(Q(title="a"))
        self.assertEqual(q.where.connector, AND)
        q2 = Query(Book)
        q2.add_q(Q(title="a") | Q(pages=1))
        self.assertEqual(q2.where.children[0].connector, OR)

    def test_negated_str(self):
        self.assertIn("NOT (", str(Book.objects.exclude(title="a").query))
