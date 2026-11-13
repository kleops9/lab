import datetime
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, connection, connections, transaction
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.base.client import BaseDatabaseClient
from django.db.backends.base.creation import BaseDatabaseCreation
from django.db.backends.base.features import BaseDatabaseFeatures
from django.db.backends.base.introspection import BaseDatabaseIntrospection
from django.db.backends.base.operations import BaseDatabaseOperations
from django.db.backends.base.validation import BaseDatabaseValidation
from django.db.utils import NotSupportedError
from django.test import SimpleTestCase, TransactionTestCase


class DummyWrapper(BaseDatabaseWrapper):
    client_class = BaseDatabaseClient
    creation_class = BaseDatabaseCreation
    features_class = BaseDatabaseFeatures
    introspection_class = BaseDatabaseIntrospection
    ops_class = BaseDatabaseOperations


class OperationsTests(SimpleTestCase):
    def setUp(self):
        self.ops = BaseDatabaseOperations(connection=connection)

    def test_abstract_methods_raise(self):
        for name, args in [
            ("quote_name", ("x",)),
            ("date_extract_sql", ("year", "c")),
            ("date_trunc_sql", ("year", "c")),
            ("regex_lookup", ("x",)),
        ]:
            with self.subTest(name), self.assertRaises(NotImplementedError):
                getattr(self.ops, name)(*args)

    def test_sql_flush_not_implemented(self):
        with self.assertRaises(NotImplementedError):
            self.ops.sql_flush(None, [])

    def test_simple_defaults(self):
        self.assertEqual(self.ops.pk_default_value(), "DEFAULT")
        self.assertEqual(self.ops.bulk_batch_size(["a"], [1, 2]), 2)
        self.assertIsNone(self.ops.max_name_length())
        self.assertIsNone(self.ops.return_insert_columns([]))
        self.assertEqual(self.ops.set_time_zone_sql(), "")
        self.assertEqual(self.ops.tablespace_sql(None), "")
        self.assertEqual(self.ops.distinct_sql([], []), (["DISTINCT"], []))

    def test_distinct_on_fields_unsupported(self):
        with self.assertRaises(NotSupportedError):
            self.ops.distinct_sql(["a"], [])

    def test_limit_offset_sql(self):
        # Arguments are (low_mark, high_mark).
        self.assertEqual(self.ops.limit_offset_sql(5, 10), "LIMIT 5 OFFSET 5")
        self.assertEqual(self.ops.limit_offset_sql(0, 5), "LIMIT 5")
        self.assertEqual(self.ops.limit_offset_sql(3, None), "LIMIT -1 OFFSET 3")

    def test_prep_for_like_query(self):
        self.assertEqual(self.ops.prep_for_like_query("a%b_c\\"), "a\\%b\\_c\\\\")

    def test_adapt_values(self):
        d = datetime.date(2020, 1, 2)
        self.assertEqual(self.ops.adapt_unknown_value(1), 1)
        self.assertEqual(self.ops.adapt_unknown_value(d), "2020-01-02")
        self.assertEqual(self.ops.adapt_unknown_value(Decimal("1.50")), "1.50")
        self.assertIsNone(self.ops.adapt_datefield_value(None))
        self.assertEqual(self.ops.adapt_datefield_value(d), "2020-01-02")
        self.assertEqual(
            self.ops.adapt_timefield_value(datetime.time(1, 2, 3)), "01:02:03"
        )
        self.assertIsNone(self.ops.adapt_timefield_value(None))
        self.assertIsNone(self.ops.adapt_ipaddressfield_value(""))
        self.assertEqual(self.ops.adapt_ipaddressfield_value("::1"), "::1")

    def test_adapt_decimal(self):
        self.assertEqual(
            self.ops.adapt_decimalfield_value(Decimal("1.234"), 5, 2), "1.23"
        )
        self.assertIsNone(self.ops.adapt_decimalfield_value(None))

    def test_year_lookup_bounds(self):
        self.assertEqual(
            self.ops.year_lookup_bounds_for_date_field(2020),
            ["2020-01-01", "2020-12-31"],
        )

    def test_combine_expression(self):
        self.assertEqual(self.ops.combine_expression("+", ["a", "b"]), "a + b")
        self.assertEqual(self.ops.combine_duration_expression("-", ["a", "b"]), "a - b")

    def test_prepare_sql_script(self):
        out = self.ops.prepare_sql_script("SELECT 1; SELECT 2;")
        self.assertEqual(out, ["SELECT 1;", "SELECT 2;"])

    def test_explain_unknown_option(self):
        with self.assertRaisesMessage(ValueError, "Unknown options: bogus"):
            self.ops.explain_query_prefix(bogus=True)

    def test_check_expression_support_noop(self):
        self.assertIsNone(self.ops.check_expression_support(object()))


class ClientAndValidationTests(SimpleTestCase):
    def test_client_abstract(self):
        client = BaseDatabaseClient(connection)
        self.assertIs(client.connection, connection)
        with self.assertRaises(NotImplementedError):
            client.runshell([])
        with self.assertRaises(NotImplementedError):
            BaseDatabaseClient.settings_to_cmd_args_env({}, [])

    def test_validation_default(self):
        v = BaseDatabaseValidation(connection)
        self.assertEqual(v.check(), [])
        self.assertEqual(v.check_field(object()), [])


class WrapperTests(SimpleTestCase):
    def test_repr(self):
        self.assertEqual(
            repr(connections["default"]),
            "<%s vendor=%r alias='default'>"
            % (connections["default"].__class__.__qualname__, connection.vendor),
        )

    def test_abstract_methods(self):
        w = DummyWrapper({"NAME": "x"})
        for name in (
            "get_connection_params",
            
            "create_cursor",
            "is_usable",
        ):
            with self.subTest(name), self.assertRaises(NotImplementedError):
                getattr(w, name)()
        with self.assertRaises(NotImplementedError):
            w.get_new_connection({})
        with self.assertRaises(NotImplementedError):
            w._set_autocommit(True)

    def test_initial_state(self):
        w = DummyWrapper({"NAME": "x"})
        self.assertEqual(w.alias, DEFAULT_DB_ALIAS)
        self.assertIsNone(w.connection)
        self.assertFalse(w.autocommit)
        self.assertEqual(w.queries_log.maxlen, 9000)
        self.assertFalse(w.in_atomic_block)
        self.assertEqual(w.savepoint_ids, [])

    def test_timezone(self):
        w = DummyWrapper({"NAME": "x", "TIME_ZONE": "Europe/Paris"})
        self.assertEqual(w.timezone_name, settings.TIME_ZONE)  # USE_TZ is False

    def test_validate_no_atomic_block(self):
        w = DummyWrapper({"NAME": "x"})
        w.validate_no_atomic_block()
        w.in_atomic_block = True
        with self.assertRaises(transaction.TransactionManagementError):
            w.validate_no_atomic_block()

    def test_thread_sharing(self):
        w = DummyWrapper({"NAME": "x"})
        self.assertFalse(w.allow_thread_sharing)
        w.inc_thread_sharing()
        self.assertTrue(w.allow_thread_sharing)
        w.dec_thread_sharing()
        self.assertFalse(w.allow_thread_sharing)
        with self.assertRaises(RuntimeError):
            w.dec_thread_sharing()

    def test_on_commit_runs_immediately_outside_atomic(self):
        calls = []
        w = DummyWrapper({"NAME": "x"})
        with mock.patch.object(w, "get_autocommit", return_value=True):
            w.on_commit(lambda: calls.append(1))
        self.assertEqual(calls, [1])

    def test_on_commit_queued_inside_atomic(self):
        w = DummyWrapper({"NAME": "x"})
        w.in_atomic_block = True
        w.on_commit(lambda: None)
        self.assertEqual(len(w.run_on_commit), 1)
        self.assertEqual(w.run_on_commit[0][0], set())

    def test_close_without_connection(self):
        w = DummyWrapper({"NAME": "x"})
        w.close()
        self.assertIsNone(w.connection)

    def test_make_debug_cursor(self):
        w = DummyWrapper({"NAME": "x"})
        cur = w.make_debug_cursor(mock.Mock())
        self.assertEqual(type(cur).__name__, "CursorDebugWrapper")

    def test_connections_handler(self):
        self.assertIs(connections["default"], connections[DEFAULT_DB_ALIAS])


class TransactionTests(TransactionTestCase):
    available_apps = []

    def test_on_commit_runs_after_atomic(self):
        calls = []
        with transaction.atomic():
            self.assertTrue(connection.in_atomic_block)
            transaction.on_commit(lambda: calls.append("a"))
            self.assertEqual(calls, [])
        self.assertEqual(calls, ["a"])

    def test_on_commit_discarded_on_rollback(self):
        calls = []
        with self.assertRaises(ValueError):
            with transaction.atomic():
                transaction.on_commit(lambda: calls.append("a"))
                raise ValueError
        self.assertEqual(calls, [])

    def test_broken_transaction_detected(self):
        with transaction.atomic():
            connection.needs_rollback = True
            with self.assertRaises(transaction.TransactionManagementError):
                connection.validate_no_broken_transaction()
            connection.needs_rollback = False

    def test_set_autocommit_in_atomic_fails(self):
        with transaction.atomic():
            with self.assertRaises(transaction.TransactionManagementError):
                connection.set_autocommit(True)

    def test_savepoint_ids(self):
        with transaction.atomic():
            with transaction.atomic():
                self.assertEqual(len(connection.savepoint_ids), 1)
            self.assertEqual(connection.savepoint_ids, [])
