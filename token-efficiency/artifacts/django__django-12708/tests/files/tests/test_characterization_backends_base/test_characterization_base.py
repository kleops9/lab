import datetime
from decimal import Decimal

from django.db import NotSupportedError, connection, connections, models, transaction
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.base.client import BaseDatabaseClient
from django.db.backends.base.operations import BaseDatabaseOperations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.backends.base.validation import BaseDatabaseValidation
from django.db.models.indexes import Index
from django.db.transaction import TransactionManagementError
from django.test import SimpleTestCase, TestCase, TransactionTestCase

APP = 'test_characterization_backends_base'


class Author(models.Model):
    name = models.CharField(max_length=50, unique=True)
    age = models.IntegerField(null=True)

    class Meta:
        app_label = APP


class Book(models.Model):
    title = models.CharField(max_length=50, default='x')
    author = models.ForeignKey(Author, models.CASCADE)

    class Meta:
        app_label = APP


class BaseOperationsTests(SimpleTestCase):
    def setUp(self):
        self.ops = BaseDatabaseOperations(connection=connection)

    def test_abstract_methods_raise(self):
        with self.assertRaises(NotImplementedError):
            self.ops.quote_name('x')
        with self.assertRaises(NotImplementedError):
            self.ops.date_extract_sql('year', 'c')
        with self.assertRaises(NotImplementedError):
            self.ops.sql_flush(None, [])

    def test_defaults(self):
        self.assertIsNone(self.ops.max_name_length())
        self.assertEqual(self.ops.limit_offset_sql(5, 10), 'LIMIT 5 OFFSET 5')
        self.assertEqual(self.ops.limit_offset_sql(5, None), 'LIMIT -1 OFFSET 5')
        self.assertEqual(self.ops.limit_offset_sql(None, None), '')
        self.assertEqual(self.ops.bulk_batch_size(['a'], [1, 2]), 2)
        self.assertEqual(self.ops.pk_default_value(), 'DEFAULT')
        self.assertEqual(self.ops.distinct_sql([], []), (['DISTINCT'], []))

    def test_distinct_on_not_supported(self):
        with self.assertRaises(NotSupportedError):
            self.ops.distinct_sql(['a'], [])

    def test_adapters(self):
        self.assertEqual(self.ops.adapt_unknown_value(5), 5)
        self.assertEqual(self.ops.adapt_unknown_value(datetime.date(2020, 1, 2)), '2020-01-02')
        self.assertEqual(self.ops.adapt_unknown_value(Decimal('1.50')), '1.50')
        self.assertIsNone(self.ops.adapt_datefield_value(None))
        self.assertEqual(self.ops.adapt_datefield_value(datetime.date(2020, 1, 2)), '2020-01-02')
        self.assertEqual(self.ops.adapt_timefield_value(datetime.time(1, 2, 3)), '01:02:03')
        self.assertIsNone(self.ops.adapt_ipaddressfield_value(''))
        self.assertEqual(self.ops.adapt_ipaddressfield_value('1.2.3.4'), '1.2.3.4')

    def test_decimal_adapter(self):
        self.assertEqual(self.ops.adapt_decimalfield_value(Decimal('1.234'), 5, 2), '1.23')

    def test_year_lookup_bounds(self):
        self.assertEqual(self.ops.year_lookup_bounds_for_date_field(2020), ['2020-01-01', '2020-12-31'])

    def test_prep_for_like_query(self):
        self.assertEqual(self.ops.prep_for_like_query('a%b_c\\'), 'a\\%b\\_c\\\\')

    def test_combine_expression(self):
        self.assertEqual(self.ops.combine_expression('+', ['a', 'b']), 'a + b')
        self.assertEqual(self.ops.combine_expression('*', ['a', 'b']), 'a * b')

    def test_tablespace_sql_and_expression_support(self):
        self.assertIsNone(self.ops.check_expression_support(None))
        self.assertEqual(self.ops.tablespace_sql(None), '')


class ValidationAndClientTests(SimpleTestCase):
    def test_validation(self):
        v = BaseDatabaseValidation(connection)
        self.assertEqual(v.check(), [])
        self.assertEqual(v.check_field(models.CharField(max_length=5)), [])

    def test_client_runshell_not_implemented(self):
        with self.assertRaises(NotImplementedError):
            BaseDatabaseClient(connection).runshell(None)


class WrapperTests(TransactionTestCase):
    available_apps = []

    def test_wrapper_type(self):
        self.assertEqual(connection.alias, 'default')
        self.assertIsInstance(connection.connection if False else connections['default'], BaseDatabaseWrapper)

    def test_atomic_state(self):
        self.assertFalse(connection.in_atomic_block)
        with transaction.atomic():
            self.assertTrue(connection.in_atomic_block)
            with transaction.atomic():
                self.assertEqual(len(connection.savepoint_ids), 1)
        self.assertEqual(connection.savepoint_ids, [])

    def test_on_commit_immediate_outside_atomic(self):
        calls = []
        transaction.on_commit(lambda: calls.append(1))
        self.assertEqual(calls, [1])

    def test_on_commit_deferred_inside_atomic(self):
        calls = []
        with transaction.atomic():
            transaction.on_commit(lambda: calls.append(1))
            self.assertEqual(calls, [])
        self.assertEqual(calls, [1])

    def test_on_commit_discarded_on_rollback(self):
        calls = []
        with self.assertRaises(ValueError):
            with transaction.atomic():
                transaction.on_commit(lambda: calls.append(1))
                raise ValueError
        self.assertEqual(calls, [])

    def test_set_autocommit_in_atomic_raises(self):
        with transaction.atomic():
            with self.assertRaises(TransactionManagementError):
                connection.set_autocommit(True)

    def test_needs_rollback_blocks_queries(self):
        with transaction.atomic():
            connection.needs_rollback = True
            try:
                with self.assertRaises(TransactionManagementError):
                    connection.cursor().execute('SELECT 1')
            finally:
                connection.needs_rollback = False

    def test_validate_no_atomic_block(self):
        connection.validate_no_atomic_block()
        with transaction.atomic():
            with self.assertRaises(TransactionManagementError):
                connection.validate_no_atomic_block()

    def test_cursor(self):
        with connection.cursor() as c:
            c.execute('SELECT 1')
            self.assertEqual(c.fetchone(), (1,))
        self.assertTrue(connection.is_usable())
        self.assertTrue(connection.get_autocommit())


class SchemaEditorTests(TransactionTestCase):
    available_apps = []

    def _clone(self, f):
        new = f.clone()
        new.set_attributes_from_name(f.name)
        return new

    def sql(self, fn):
        with connection.schema_editor(collect_sql=True, atomic=False) as editor:
            fn(editor)
        return editor.collected_sql

    def test_create_and_delete_model_sql(self):
        stmts = self.sql(lambda e: e.create_model(Author))
        self.assertTrue(stmts[0].startswith('CREATE TABLE'))
        self.assertIn(connection.ops.quote_name(Author._meta.db_table), stmts[0])
        self.assertIn('UNIQUE', stmts[0])
        stmts = self.sql(lambda e: e.delete_model(Author))
        self.assertIn('DROP TABLE', stmts[0])

    def test_quote_value(self):
        with connection.schema_editor(collect_sql=True, atomic=False) as e:
            self.assertEqual(e.quote_value("a'b"), "'a''b'")
            self.assertEqual(e.quote_value(5), '5')
            self.assertEqual(e.quote_value(None), 'NULL')

    def test_effective_default(self):
        with connection.schema_editor(collect_sql=True, atomic=False) as e:
            self.assertEqual(e.effective_default(Book._meta.get_field('title')), 'x')
            self.assertIsNone(e.effective_default(Author._meta.get_field('age')))
            self.assertEqual(e.effective_default(models.IntegerField(default=3)), 3)

    def test_index_name(self):
        with connection.schema_editor(collect_sql=True, atomic=False) as e:
            n1 = e._create_index_name('tbl', ['col'], suffix='_idx')
            self.assertEqual(n1, e._create_index_name('tbl', ['col'], suffix='_idx'))
            self.assertTrue(n1.startswith('tbl_col_'))
            self.assertTrue(n1.endswith('_idx'))
            long_name = e._create_index_name('t' * 100, ['c'], suffix='_idx')
            self.assertTrue(long_name.endswith('_idx'))

    def test_add_index_sql(self):
        idx = Index(fields=['name'], name='chr_idx')
        stmts = self.sql(lambda e: e.add_index(Author, idx))
        self.assertIn('CREATE INDEX "chr_idx"', stmts[0])

    def test_collect_sql_does_not_execute(self):
        with connection.schema_editor(collect_sql=True, atomic=False) as e:
            e.execute('SELECT nonsense_that_would_fail')
        self.assertEqual(len(e.collected_sql), 1)
        self.assertTrue(e.collected_sql[0].endswith(';'))

    def test_atomic_migration_follows_feature(self):
        e = connection.schema_editor()
        self.assertEqual(e.atomic_migration, connection.features.can_rollback_ddl)

    def test_alter_field_same_field_emits_sqlite_remake(self):
        f = Author._meta.get_field('age')
        self.assertTrue(self.sql(lambda e: e.alter_field(Author, f, self._clone(f))))

    def test_alter_field_incompatible_types_raise(self):
        old = models.IntegerField()
        old.set_attributes_from_name('a')
        new = models.ManyToManyField(Author)
        new.set_attributes_from_name('a')
        with connection.schema_editor(collect_sql=True, atomic=False) as e:
            with self.assertRaises(ValueError):
                e.alter_field(Author, old, new)

    def test_prepare_default_not_implemented(self):
        with self.assertRaises(NotImplementedError):
            BaseDatabaseSchemaEditor(connection).prepare_default(1)

    def test_fk_sql_in_create(self):
        stmts = self.sql(lambda e: e.create_model(Book))
        self.assertIn('REFERENCES', ''.join(stmts))


class IntrospectionCreationTests(TestCase):
    def test_table_names(self):
        names = connection.introspection.table_names()
        self.assertIn('django_content_type', names)
        self.assertEqual(names, sorted(names))

    def test_django_table_names(self):
        self.assertIn('django_content_type', connection.introspection.django_table_names(only_existing=True))

    def test_identifier_converter_identity(self):
        self.assertEqual(connection.introspection.identifier_converter('Ab'), 'Ab')

    def test_serialize_db_to_string(self):
        s = connection.creation.serialize_db_to_string()
        self.assertTrue(s.startswith('['))
