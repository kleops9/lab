from django.core.exceptions import FieldDoesNotExist, FieldError
from django.db import connection
from django.db.models import Count, F, Q
from django.db.models.lookups import Exact
from django.db.models.sql import (
    AggregateQuery, DeleteQuery, InsertQuery, Query, UpdateQuery,
)
from django.db.models.sql.constants import INNER, LOUTER
from django.db.models.sql.datastructures import EmptyResultSet
from django.db.models.sql.where import AND, OR, NothingNode, WhereNode
from django.test import TestCase

from .models import Author, Book

AUTHOR_TABLE = 'test_characterization_sql_author'


class QueryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='a1', rank=1)
        cls.a2 = Author.objects.create(name='a2', rank=2)
        Book.objects.create(title='b1', author=cls.a1)
        Book.objects.create(title='b2', author=cls.a1)

    def test_queryset_exposes_query(self):
        q = Author.objects.filter(name='a1').query
        self.assertIsInstance(q, Query)
        self.assertIs(q.model, Author)
        self.assertEqual(len(q.where.children), 1)
        self.assertIsInstance(q.where.children[0], Exact)

    def test_str_and_sql_with_params(self):
        q = Author.objects.filter(name='a1').query
        sql, params = q.sql_with_params()
        self.assertEqual(params, ('a1',))
        self.assertIn('WHERE', sql)

    def test_clone_is_independent(self):
        q = Author.objects.all().query
        c = q.clone()
        c.add_q(Q(name='x'))
        self.assertEqual(len(q.where.children), 0)
        self.assertEqual(len(c.where.children), 1)
        self.assertIsNot(q.where, c.where)

    def test_get_count(self):
        self.assertEqual(Author.objects.all().query.get_count(using='default'), 2)
        self.assertEqual(Author.objects.filter(rank=1).query.get_count('default'), 1)

    def test_has_results(self):
        self.assertTrue(Author.objects.all().query.has_results('default'))
        self.assertFalse(Author.objects.filter(rank=99).query.has_results('default'))

    def test_ordering(self):
        q = Author.objects.all().query
        self.assertTrue(q.default_ordering)
        self.assertEqual(q.order_by, ())
        q = Author.objects.order_by('-rank').query
        self.assertEqual(q.order_by, ('-rank',))
        self.assertTrue(str(q).endswith('ORDER BY "%s"."rank" DESC' % AUTHOR_TABLE))
        q.clear_ordering(True)
        self.assertEqual(q.order_by, ())
        self.assertFalse(q.default_ordering)

    def test_limits(self):
        q = Author.objects.all()[1:2].query
        self.assertEqual((q.low_mark, q.high_mark), (1, 2))
        self.assertFalse(q.can_filter())
        q.clear_limits()
        self.assertEqual((q.low_mark, q.high_mark), (0, None))
        self.assertTrue(q.can_filter())
        q.set_limits(high=5)
        self.assertEqual(q.high_mark, 5)
        q.set_limits(low=2, high=3)
        self.assertEqual((q.low_mark, q.high_mark), (2, 3))
        self.assertTrue(Author.objects.distinct().query.distinct)

    def test_join_types(self):
        q = Book.objects.filter(author__name='a1').query
        self.assertEqual([j.join_type for j in q.alias_map.values() if j.join_type], [INNER])
        q = Author.objects.filter(Q(books__title='b1') | Q(name='a2')).query
        self.assertEqual([j.join_type for j in q.alias_map.values() if j.join_type], [LOUTER])

    def test_tables_and_initial_alias(self):
        q = Book.objects.filter(author__name='a1').query
        self.assertEqual(list(q.alias_map)[0], 'test_characterization_sql_book')
        self.assertEqual(len(q.alias_map), 2)
        self.assertEqual(Book.objects.all().query.get_initial_alias(), 'test_characterization_sql_book')

    def test_empty_in_raises_in_compiler(self):
        q = Author.objects.filter(pk__in=[]).query
        with self.assertRaises(EmptyResultSet):
            q.get_compiler('default').as_sql()
        self.assertEqual(list(Author.objects.filter(pk__in=[])), [])

    def test_select_related_and_values(self):
        self.assertEqual(Book.objects.select_related('author').query.select_related, {'author': {}})
        self.assertEqual(Author.objects.values('name').query.values_select, ('name',))
        self.assertEqual(Author.objects.values_list('name', flat=True).order_by('name')[0], 'a1')

    def test_annotation_and_group_by(self):
        qs = Author.objects.annotate(n=Count('books'))
        self.assertIn('n', qs.query.annotations)
        self.assertTrue(qs.query.group_by)
        self.assertEqual(dict(qs.values_list('name', 'n')), {'a1': 2, 'a2': 0})

    def test_unknown_field(self):
        with self.assertRaises(FieldError):
            Author.objects.filter(nope=1)
        with self.assertRaises(FieldError):
            Author.objects.annotate(x=F('nope'))

    def test_combinator_queries(self):
        qs = Author.objects.filter(rank=1).union(Author.objects.filter(rank=2))
        self.assertEqual(qs.query.combinator, 'union')
        self.assertEqual(len(qs.query.combined_queries), 2)
        self.assertEqual(len(qs), 2)

    def test_add_q_connectors(self):
        q = Author.objects.all().query
        q.add_q(Q(name='a') | Q(rank=1))
        node = q.where.children[0]
        self.assertEqual(node.connector, OR)
        self.assertEqual(len(node.children), 2)

    def test_deferred_loading(self):
        self.assertEqual(Author.objects.only('name').query.deferred_loading, (frozenset({'name'}), False))
        self.assertEqual(Author.objects.defer('name').query.deferred_loading, (frozenset({'name'}), True))


class SubqueryClassTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='a1', rank=1)
        cls.a2 = Author.objects.create(name='a2', rank=2)

    def test_update_query(self):
        q = UpdateQuery(Author)
        q.add_filter(('name', 'a1'))
        q.add_update_values({'rank': 10})
        self.assertEqual(q.values[0][0].name, 'rank')
        q.get_compiler('default').execute_sql('cursor')
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.rank, 10)

    def test_queryset_update(self):
        self.assertEqual(Author.objects.filter(name='a2').update(rank=F('rank') + 5), 1)
        self.a2.refresh_from_db()
        self.assertEqual(self.a2.rank, 7)

    def test_update_unknown_field(self):
        with self.assertRaises(FieldDoesNotExist):
            Author.objects.update(bogus=1)

    def test_delete_query(self):
        DeleteQuery(Author).delete_batch([self.a1.pk], 'default')
        self.assertEqual(list(Author.objects.values_list('name', flat=True)), ['a2'])

    def test_delete_returns_counts(self):
        total, per = Author.objects.all().delete()
        self.assertEqual(total, 2)
        self.assertEqual(per, {
            'test_characterization_sql.Author': 2,
            'test_characterization_sql.Book': 0,
        })

    def test_insert_query(self):
        q = InsertQuery(Author)
        q.insert_values([Author._meta.get_field('name')], [Author(name='z', rank=3)], raw=False)
        self.assertEqual(q.fields[0].name, 'name')
        self.assertEqual(len(q.objs), 1)
        self.assertFalse(q.ignore_conflicts)
        sql, params = q.get_compiler('default').as_sql()[0]
        self.assertTrue(sql.startswith('INSERT INTO'))

    def test_aggregate(self):
        self.assertTrue(issubclass(AggregateQuery, Query))
        self.assertEqual(Author.objects.aggregate(c=Count('pk')), {'c': 2})


class WhereNodeTests(TestCase):
    def setUp(self):
        self.compiler = Author.objects.all().query.get_compiler('default')

    def test_defaults(self):
        w = WhereNode()
        self.assertEqual(w.connector, AND)
        self.assertEqual(w.children, [])
        self.assertEqual(w.as_sql(self.compiler, connection), ('', []))

    def test_nothing_node_raises(self):
        with self.assertRaises(EmptyResultSet):
            NothingNode().as_sql(self.compiler, connection)

    def test_nothing_child(self):
        for connector in (AND, OR):
            with self.assertRaises(EmptyResultSet):
                WhereNode([NothingNode()], connector=connector).as_sql(self.compiler, connection)

    def test_negated_nothing_matches_everything(self):
        w = WhereNode([NothingNode()], connector=AND, negated=True)
        self.assertEqual(w.as_sql(self.compiler, connection), ('', []))

    def test_contains_aggregate(self):
        q = Author.objects.annotate(n=Count('books')).filter(n__gt=0).query
        self.assertTrue(q.where.contains_aggregate)
        self.assertFalse(Author.objects.filter(rank=1).query.where.contains_aggregate)
