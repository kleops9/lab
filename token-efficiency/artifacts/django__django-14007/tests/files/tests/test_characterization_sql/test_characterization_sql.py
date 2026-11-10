from django.core.exceptions import FieldDoesNotExist, FieldError
from django.db import connection
from django.db.models import Count, F, Q
from django.db.models.sql import DeleteQuery, Query, UpdateQuery
from django.db.models.sql.constants import INNER, LOUTER
from django.core.exceptions import EmptyResultSet
from django.db.models.sql.where import AND, OR, NothingNode, WhereNode
from django.test import TestCase

from .models import Author, Book


COMPILER = Query(Book).get_compiler('default')


def author_joins(q):
    return [j for j in q.alias_map.values() if j.table_name == Author._meta.db_table]


class QueryTests(TestCase):
    def test_sql_with_params(self):
        q = Query(Book)
        q.add_q(Q(title='x'))
        sql, params = q.sql_with_params()
        self.assertEqual(params, ('x',))
        self.assertIn('WHERE', sql)

    def test_default_select_all_columns(self):
        sql, params = Query(Book).get_compiler('default').as_sql()
        self.assertEqual(params, ())
        for col in ('id', 'title', 'pages', 'author_id'):
            self.assertIn(connection.ops.quote_name(col), sql)
        self.assertNotIn('WHERE', sql)

    def test_clone_is_independent(self):
        q = Query(Book)
        c = q.clone()
        c.add_q(Q(pages=1))
        self.assertFalse(q.where)
        self.assertTrue(c.where)

    def test_fk_filter_uses_inner_join(self):
        q = Query(Book)
        q.add_q(Q(author__name='a'))
        self.assertEqual(author_joins(q)[0].join_type, INNER)

    def test_or_promotes_join_to_left_outer(self):
        q = Query(Book)
        q.add_q(Q(author__name='a') | Q(pages=1))
        self.assertEqual(author_joins(q)[0].join_type, LOUTER)

    def test_nullable_isnull_uses_outer_join(self):
        q = Query(Book)
        q.add_q(Q(author__name__isnull=True))
        self.assertIn('LEFT OUTER JOIN', q.sql_with_params()[0])

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            Query(Book).add_q(Q(nope=1))

    def test_get_count(self):
        a = Author.objects.create(name='a')
        Book.objects.create(title='t', author=a)
        Book.objects.create(title='u')
        self.assertEqual(Query(Book).get_count(using='default'), 2)
        q = Query(Book)
        q.add_q(Q(author=a))
        self.assertEqual(q.get_count(using='default'), 1)

    def test_has_results(self):
        self.assertFalse(Query(Book).has_results(using='default'))
        Book.objects.create(title='t')
        self.assertTrue(Query(Book).has_results(using='default'))

    def test_empty_in_raises_empty_result_set(self):
        q = Query(Book)
        q.add_q(Q(pk__in=[]))
        with self.assertRaises(EmptyResultSet):
            q.get_compiler('default').as_sql()
        self.assertEqual(list(Book.objects.filter(pk__in=[])), [])

    def test_set_limits(self):
        q = Query(Book)
        q.set_limits(2, 5)
        self.assertEqual((q.low_mark, q.high_mark), (2, 5))
        q.set_limits(1, 2)  # relative to the current slice
        self.assertEqual((q.low_mark, q.high_mark), (3, 4))
        self.assertTrue(q.is_sliced)
        q.clear_limits()
        self.assertFalse(q.is_sliced)

    def test_set_empty(self):
        q = Query(Book)
        q.set_empty()
        self.assertTrue(q.is_empty())
        self.assertIsInstance(q.where.children[0], NothingNode)

    def test_ordering(self):
        q = Query(Book)
        q.add_ordering('-pages', 'title')
        self.assertEqual(q.order_by, ('-pages', 'title'))
        q.clear_ordering(True)
        self.assertEqual(q.order_by, ())
        with self.assertRaises(FieldError):
            Query(Book).add_ordering('bogus')

    def test_add_fields_and_distinct(self):
        q = Query(Book)
        q.add_fields(['title'])
        self.assertEqual(len(q.select), 1)
        q.distinct = True
        self.assertIn('DISTINCT', q.sql_with_params()[0])

    def test_annotation_and_aggregation(self):
        Book.objects.create(title='a', pages=3)
        Book.objects.create(title='b', pages=4)
        q = Query(Book)
        q.add_annotation(Count('id'), 'n')
        self.assertIn('n', q.annotations)
        self.assertEqual(q.get_aggregation('default', ['n']), {'n': 2})

    def test_combine_and(self):
        a, b = Query(Book), Query(Book)
        a.add_q(Q(pages=1))
        b.add_q(Q(title='x'))
        a.combine(b, AND)
        self.assertEqual(len(a.where.children), 2)

    def test_combine_different_models_fails(self):
        with self.assertRaises(AssertionError):
            Query(Book).combine(Query(Author), AND)

    def test_f_expression_in_filter(self):
        q = Query(Book)
        q.add_q(Q(pages__gt=F('id')))
        self.assertIn('>', q.sql_with_params()[0])

    def test_names_to_path_reverse_relation(self):
        path, final_field, targets, rest = Query(Author).names_to_path(
            ['books'], Author._meta,
        )
        self.assertEqual(rest, [])
        self.assertEqual(len(path), 1)
        self.assertEqual(path[0].to_opts.model, Book)

    def test_exists_limits_to_one_row(self):
        q = Query(Book).exists(using='default')
        self.assertEqual((q.low_mark, q.high_mark), (0, 1))


class WhereNodeTests(TestCase):
    def test_empty_where_is_empty_sql(self):
        self.assertEqual(WhereNode().as_sql(COMPILER, connection), ('', []))

    def test_nothing_node_raises(self):
        with self.assertRaises(EmptyResultSet):
            WhereNode([NothingNode()]).as_sql(COMPILER, connection)

    def test_or_all_nothing_raises(self):
        with self.assertRaises(EmptyResultSet):
            WhereNode([NothingNode()], connector=OR).as_sql(COMPILER, connection)

    def test_negated_nothing_matches_everything(self):
        w = WhereNode([NothingNode()], negated=True)
        self.assertEqual(w.as_sql(COMPILER, connection), ('', []))

    def test_clone(self):
        w = WhereNode()
        self.assertFalse(w.contains_aggregate)
        self.assertIsNot(w.clone(), w)


class SubqueryTests(TestCase):
    def test_delete_qs(self):
        a = Author.objects.create(name='a')
        Author.objects.create(name='b')
        self.assertEqual(DeleteQuery(Author).delete_batch([a.pk], 'default'), 1)
        self.assertEqual(Author.objects.count(), 1)

    def test_update_query(self):
        Book.objects.create(title='a', pages=1)
        q = UpdateQuery(Book)
        q.add_update_values({'pages': 9})
        self.assertEqual(q.values[0][0].name, 'pages')
        UpdateQuery(Book).update_batch([Book.objects.get().pk], {'pages': 9}, 'default')
        self.assertEqual(Book.objects.get().pages, 9)

    def test_update_unknown_field(self):
        with self.assertRaises(FieldDoesNotExist):
            UpdateQuery(Book).add_update_values({'zzz': 1})
