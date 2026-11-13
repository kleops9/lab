from django.core.exceptions import (
    EmptyResultSet, FieldDoesNotExist, FieldError,
)
from django.db import DEFAULT_DB_ALIAS, connection
from django.db.models import Count, F, Q
from django.db.models.sql import AND, OR, Query
from django.db.models.sql.constants import (
    CURSOR, GET_ITERATOR_CHUNK_SIZE, INNER, LOUTER,
)
from django.db.models.sql.datastructures import BaseTable, Join
from django.db.models.sql.subqueries import (
    DeleteQuery, InsertQuery, UpdateQuery,
)
from django.db.models.sql.where import NothingNode, WhereNode
from django.test import SimpleTestCase, TestCase

from .models import Item, Note, Number


class QueryBuildingTests(SimpleTestCase):
    def test_constants(self):
        self.assertEqual(GET_ITERATOR_CHUNK_SIZE, 100)
        self.assertEqual((INNER, LOUTER), ('INNER JOIN', 'LEFT OUTER JOIN'))
        self.assertEqual((AND, OR), ('AND', 'OR'))

    def test_basic_select_sql(self):
        self.assertEqual(
            str(Query(Number)),
            'SELECT "queries_number"."id", "queries_number"."num", '
            '"queries_number"."other_num", "queries_number"."another_num" '
            'FROM "queries_number"',
        )

    def test_add_q_and_where(self):
        q = Query(Number)
        q.add_q(Q(num=1))
        self.assertIsInstance(q.where, WhereNode)
        self.assertEqual(len(q.where.children), 1)
        self.assertIn('WHERE "queries_number"."num" = 1', str(q))

    def test_or_q(self):
        q = Query(Number)
        q.add_q(Q(num=1) | Q(num=2))
        self.assertEqual(q.where.children[0].connector, OR)
        self.assertIn(' OR ', str(q))

    def test_negated_q(self):
        q = Query(Number)
        q.add_q(~Q(num=1))
        self.assertIn('NOT ("queries_number"."num" = 1', str(q))

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            Query(Number).add_q(Q(nope=1))

    def test_clone_is_independent(self):
        q = Query(Number)
        c = q.clone()
        c.add_q(Q(num=1))
        self.assertEqual(len(q.where.children), 0)
        self.assertEqual(len(c.where.children), 1)
        self.assertIsNot(q.alias_refcount, c.alias_refcount)

    def test_join_promotion_for_or(self):
        q = Query(Item)
        q.add_q(Q(note__note='a') | Q(creator__name='b'))
        types = {j.join_type for j in q.alias_map.values() if isinstance(j, Join)}
        self.assertEqual(types, {INNER})  # non-null FKs are never promoted
        q = Query(Note)
        q.add_q(Q(note='a') | Q(tag__name='b'))
        types = {j.join_type for j in q.alias_map.values() if isinstance(j, Join)}
        self.assertEqual(types, {LOUTER})

    def test_join_inner_for_and(self):
        q = Query(Item)
        q.add_q(Q(note__note='a'))
        join = [j for j in q.alias_map.values() if isinstance(j, Join)][0]
        self.assertEqual(join.join_type, INNER)
        self.assertEqual(join.table_name, 'queries_note')

    def test_base_table_alias(self):
        q = Query(Number)
        alias = q.get_initial_alias()
        self.assertEqual(alias, 'queries_number')
        self.assertIsInstance(q.alias_map[alias], BaseTable)
        self.assertEqual(q.base_table, 'queries_number')

    def test_table_alias(self):
        q = Query(Number)
        self.assertEqual(q.table_alias('t', create=True), ('t', True))
        alias, created = q.table_alias('t', create=True)
        self.assertTrue(created)
        self.assertNotEqual(alias, 't')
        self.assertEqual(q.table_alias('t'), ('t', False))

    def test_set_empty(self):
        q = Query(Number)
        q.set_empty()
        self.assertTrue(q.is_empty())
        self.assertIsInstance(q.where.children[0], NothingNode)
        with self.assertRaises(EmptyResultSet):
            q.get_compiler(DEFAULT_DB_ALIAS, connection).as_sql()

    def test_limits(self):
        q = Query(Number)
        q.set_limits(2, 5)
        self.assertEqual((q.low_mark, q.high_mark), (2, 5))
        self.assertTrue(q.is_sliced)
        q.clear_limits()
        self.assertFalse(q.is_sliced)
        q.set_limits(high=3)
        q.set_limits(1, 2)
        self.assertEqual((q.low_mark, q.high_mark), (1, 2))

    def test_ordering(self):
        q = Query(Number)
        q.add_ordering('num', '-other_num')
        self.assertEqual(q.order_by, ('num', '-other_num'))
        q.clear_ordering(force=True)
        self.assertEqual(q.order_by, ())
        self.assertFalse(q.default_ordering)
        with self.assertRaises(FieldError):
            Query(Number).add_ordering('bogus')

    def test_distinct_fields(self):
        q = Query(Item)
        q.add_distinct_fields('name')
        self.assertEqual(q.distinct_fields, ('name',))
        self.assertTrue(q.distinct)

    def test_select_related_joins(self):
        q = Query(Item)
        q.select_related = True
        self.assertIn('INNER JOIN', str(q))

    def test_deferred_loading(self):
        q = Query(Number)
        q.add_immediate_loading(['num'])
        self.assertEqual(q.deferred_loading, (frozenset({'num'}), False))
        q = Query(Number)
        q.add_deferred_loading(['num'])
        self.assertEqual(q.deferred_loading, (frozenset({'num'}), True))
        self.assertNotIn('"num"', str(q).split('FROM')[0])

    def test_annotation(self):
        q = Query(Number)
        q.add_annotation(F('num') + 1, 'plus')
        self.assertIn('plus', q.annotations)
        self.assertIn('AS "plus"', str(q))

    def test_combine_requires_same_model(self):
        with self.assertRaises(TypeError):
            Query(Number).combine(Query(Item), AND)

    def test_combine_and(self):
        a, b = Query(Number), Query(Number)
        a.add_q(Q(num=1))
        b.add_q(Q(num=2))
        a.combine(b, AND)
        self.assertIn('"num" = 1 AND', str(a))

    def test_names_to_path(self):
        q = Query(Item)
        path, final_field, targets, rest = q.names_to_path(['note', 'note'], Item._meta)
        self.assertEqual(len(path), 1)
        self.assertEqual(final_field.name, 'note')
        self.assertEqual(rest, [])

    def test_names_to_path_unknown(self):
        with self.assertRaises(FieldError):
            Query(Item).names_to_path(['zzz'], Item._meta)


class WhereNodeTests(SimpleTestCase):
    def setUp(self):
        self.compiler = Query(Number).get_compiler(DEFAULT_DB_ALIAS, connection)

    def test_empty_where_compiles_empty(self):
        self.assertEqual(WhereNode().as_sql(self.compiler, connection), ('', []))

    def test_nothing_node_raises(self):
        with self.assertRaises(EmptyResultSet):
            NothingNode().as_sql(self.compiler, connection)
        with self.assertRaises(EmptyResultSet):
            WhereNode([NothingNode()], connector=OR).as_sql(self.compiler, connection)

    def test_negated_nothing_is_empty_sql(self):
        w = WhereNode([NothingNode()], negated=True)
        self.assertEqual(w.as_sql(self.compiler, connection), ('', []))

    def test_clone_and_contains_aggregate(self):
        w = WhereNode([NothingNode()])
        self.assertFalse(w.contains_aggregate)
        self.assertEqual(len(w.clone().children), 1)


class SubqueryClassTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        for i in range(4):
            Number.objects.create(num=i, other_num=10 - i)

    def test_delete_query(self):
        q = DeleteQuery(Number)
        q.add_q(Q(num__lt=2))
        self.assertEqual(q.do_query(Number._meta.db_table, q.where, DEFAULT_DB_ALIAS), 2)
        self.assertEqual(Number.objects.count(), 2)

    def test_update_query(self):
        q = UpdateQuery(Number)
        q.add_update_values({'other_num': 99})
        self.assertEqual(len(q.values), 1)
        q.add_q(Q(num=0))
        self.assertEqual(q.get_compiler(DEFAULT_DB_ALIAS).execute_sql(CURSOR), 1)
        self.assertEqual(Number.objects.get(num=0).other_num, 99)

    def test_update_query_unknown_field(self):
        with self.assertRaises(FieldDoesNotExist):
            UpdateQuery(Number).add_update_values({'bogus': 1})

    def test_update_fields_with_expression(self):
        q = UpdateQuery(Number)
        q.add_update_fields([(Number._meta.get_field('num'), None, F('num') + 1)])
        q.get_compiler(DEFAULT_DB_ALIAS).execute_sql(CURSOR)
        self.assertEqual(sorted(Number.objects.values_list('num', flat=True)), [1, 2, 3, 4])

    def test_insert_query(self):
        q = InsertQuery(Number)
        q.insert_values([Number._meta.get_field('num')], [Number(num=50)])
        self.assertEqual(q.fields[0].name, 'num')
        sql, params = q.get_compiler(DEFAULT_DB_ALIAS).as_sql()[0]
        self.assertTrue(sql.startswith('INSERT INTO "queries_number"'))
        self.assertEqual(params, (50,))

    def test_get_count(self):
        self.assertEqual(Number.objects.all().query.get_count(DEFAULT_DB_ALIAS), 4)
        self.assertEqual(Number.objects.filter(num__gt=100).query.get_count(DEFAULT_DB_ALIAS), 0)

    def test_has_results(self):
        self.assertTrue(Number.objects.all().query.has_results(DEFAULT_DB_ALIAS))
        self.assertFalse(Number.objects.filter(num=77).query.has_results(DEFAULT_DB_ALIAS))
        self.assertFalse(Number.objects.none().query.has_results(DEFAULT_DB_ALIAS))

    def test_get_aggregation(self):
        q = Number.objects.all().query
        q.add_annotation(Count('*'), 'c', is_summary=True)
        self.assertEqual(q.get_aggregation(DEFAULT_DB_ALIAS, ['c']), {'c': 4})

    def test_compiler_results_iter(self):
        compiler = Number.objects.order_by('num').query.get_compiler(DEFAULT_DB_ALIAS)
        self.assertEqual([r[1] for r in compiler.results_iter()], [0, 1, 2, 3])

    def test_compiler_sliced(self):
        compiler = Number.objects.order_by('num')[1:3].query.get_compiler(DEFAULT_DB_ALIAS)
        self.assertEqual([r[1] for r in compiler.results_iter()], [1, 2])
