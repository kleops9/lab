import datetime
import importlib.util
import unittest
from unittest import mock

from django.core.management.color import no_style
from django.db import connection
from django.db.backends.mysql.operations import (
    DatabaseOperations as MySQLOperations,
)
from django.db.backends.sqlite3.operations import (
    DatabaseOperations as SQLiteOperations,
)
from django.test import SimpleTestCase, override_settings
from django.utils import timezone


class FakeConnection:
    timezone = timezone.utc


HAS_CX_ORACLE = importlib.util.find_spec('cx_Oracle') is not None


class MySQLOperationsTests(SimpleTestCase):
    def setUp(self):
        self.ops = MySQLOperations(FakeConnection())

    def test_quote_name(self):
        self.assertEqual(self.ops.quote_name('t'), '`t`')
        self.assertEqual(self.ops.quote_name('`t`'), '`t`')

    def test_date_extract(self):
        self.assertEqual(self.ops.date_extract_sql('week_day', 'f'), 'DAYOFWEEK(f)')
        self.assertEqual(self.ops.date_extract_sql('week', 'f'), 'WEEK(f, 3)')
        self.assertEqual(self.ops.date_extract_sql('iso_year', 'f'), 'TRUNCATE(YEARWEEK(f, 3), -2) / 100')
        self.assertEqual(self.ops.date_extract_sql('year', 'f'), 'EXTRACT(YEAR FROM f)')

    def test_date_trunc(self):
        self.assertEqual(self.ops.date_trunc_sql('month', 'f'), "CAST(DATE_FORMAT(f, '%%Y-%%m-01') AS DATE)")
        self.assertEqual(self.ops.date_trunc_sql('week', 'f'), 'DATE_SUB(f, INTERVAL WEEKDAY(f) DAY)')
        self.assertEqual(self.ops.date_trunc_sql('day', 'f'), 'DATE(f)')

    def test_time_trunc(self):
        self.assertEqual(self.ops.time_trunc_sql('hour', 'f'), "CAST(DATE_FORMAT(f, '%%H:00:00') AS TIME)")
        self.assertEqual(self.ops.time_trunc_sql('other', 'f'), 'TIME(f)')

    @override_settings(USE_TZ=True)
    def test_datetime_sql_with_tz(self):
        self.assertEqual(self.ops.datetime_cast_date_sql('f', 'UTC'), "DATE(CONVERT_TZ(f, 'UTC', 'UTC'))")
        self.assertEqual(
            self.ops.datetime_cast_time_sql('f', 'Europe/Paris'),
            "TIME(CONVERT_TZ(f, 'UTC', 'Europe/Paris'))",
        )
        self.assertEqual(
            self.ops.datetime_extract_sql('hour', 'f', 'UTC'),
            "EXTRACT(HOUR FROM CONVERT_TZ(f, 'UTC', 'UTC'))",
        )
        self.assertEqual(
            self.ops.datetime_trunc_sql('hour', 'f', 'UTC'),
            "CAST(DATE_FORMAT(CONVERT_TZ(f, 'UTC', 'UTC'), '%%Y-%%m-%%d %%H:00:00') AS DATETIME)",
        )

    @override_settings(USE_TZ=False)
    def test_datetime_sql_without_tz(self):
        self.assertEqual(self.ops.datetime_cast_date_sql('f', 'UTC'), 'DATE(f)')
        self.assertEqual(self.ops.datetime_trunc_sql('unknown', 'f', 'UTC'), 'f')

    def test_interval(self):
        self.assertEqual(self.ops.date_interval_sql(datetime.timedelta(seconds=1)), 'INTERVAL 1000000 MICROSECOND')
        self.assertEqual(self.ops.format_for_duration_arithmetic('x'), 'INTERVAL x MICROSECOND')

    @override_settings(USE_TZ=True)
    def test_adapt_datetime_aware(self):
        value = datetime.datetime(2019, 1, 1, 12, tzinfo=timezone.utc)
        self.assertEqual(self.ops.adapt_datetimefield_value(value), '2019-01-01 12:00:00')
        self.assertIsNone(self.ops.adapt_datetimefield_value(None))

    @override_settings(USE_TZ=False)
    def test_adapt_datetime_aware_without_use_tz(self):
        with self.assertRaises(ValueError):
            self.ops.adapt_datetimefield_value(datetime.datetime(2019, 1, 1, tzinfo=timezone.utc))

    def test_adapt_time(self):
        with self.assertRaises(ValueError):
            self.ops.adapt_timefield_value(datetime.time(1, tzinfo=timezone.utc))
        self.assertEqual(self.ops.adapt_timefield_value(datetime.time(1, 2)), '01:02:00')

    def test_integer_ranges_and_misc(self):
        self.assertEqual(self.ops.integer_field_range('PositiveIntegerField'), (0, 4294967295))
        self.assertEqual(self.ops.random_function_sql(), 'RAND()')
        self.assertEqual(self.ops.force_no_ordering(), [(None, ('NULL', [], False))])

    def test_sql_flush(self):
        sql = self.ops.sql_flush(no_style(), ['a', 'b'], [])
        self.assertEqual(sql, [
            'SET FOREIGN_KEY_CHECKS = 0;', 'TRUNCATE `a`;', 'TRUNCATE `b`;', 'SET FOREIGN_KEY_CHECKS = 1;',
        ])
        self.assertEqual(self.ops.sql_flush(no_style(), [], []), [])


class SQLiteOperationsTests(SimpleTestCase):
    def setUp(self):
        self.ops = SQLiteOperations(FakeConnection())

    def test_quote_name(self):
        self.assertEqual(self.ops.quote_name('t'), '"t"')
        self.assertEqual(self.ops.quote_name('"t"'), '"t"')

    def test_no_limit_and_pk_default(self):
        self.assertEqual(self.ops.no_limit_value(), -1)
        self.assertEqual(self.ops.pk_default_value(), 'NULL')

    def test_date_functions_lowercase_lookup(self):
        self.assertEqual(self.ops.date_extract_sql('YEAR', 'f'), "django_date_extract('year', f)")
        self.assertEqual(self.ops.date_trunc_sql('Month', 'f'), "django_date_trunc('month', f)")
        self.assertEqual(self.ops.time_trunc_sql('HOUR', 'f'), "django_time_trunc('hour', f)")
        self.assertEqual(self.ops.time_extract_sql('MINUTE', 'f'), "django_time_extract('minute', f)")

    @override_settings(USE_TZ=True)
    def test_datetime_functions_with_tz(self):
        self.assertEqual(self.ops.datetime_cast_date_sql('f', 'UTC'), "django_datetime_cast_date(f, 'UTC')")
        self.assertEqual(self.ops.datetime_cast_time_sql('f', 'UTC'), "django_datetime_cast_time(f, 'UTC')")
        self.assertEqual(self.ops.datetime_extract_sql('DAY', 'f', 'UTC'), "django_datetime_extract('day', f, 'UTC')")
        self.assertEqual(
            self.ops.datetime_trunc_sql('day', 'f', 'Asia/Tokyo'),
            "django_datetime_trunc('day', f, 'Asia/Tokyo')",
        )

    @override_settings(USE_TZ=False)
    def test_datetime_functions_without_tz(self):
        self.assertEqual(self.ops.datetime_cast_date_sql('f', 'UTC'), 'django_datetime_cast_date(f, NULL)')

    def test_date_interval(self):
        self.assertEqual(self.ops.date_interval_sql(datetime.timedelta(seconds=2)), '2000000')

    @override_settings(USE_TZ=True)
    def test_adapt_datetime(self):
        aware = datetime.datetime(2019, 1, 1, 12, tzinfo=timezone.utc)
        self.assertEqual(self.ops.adapt_datetimefield_value(aware), '2019-01-01 12:00:00')
        self.assertIsNone(self.ops.adapt_datetimefield_value(None))
        marker = mock.Mock(resolve_expression=lambda: None)
        self.assertIs(self.ops.adapt_datetimefield_value(marker), marker)

    @override_settings(USE_TZ=False)
    def test_adapt_aware_datetime_without_use_tz(self):
        with self.assertRaisesMessage(ValueError, 'USE_TZ is False'):
            self.ops.adapt_datetimefield_value(datetime.datetime(2019, 1, 1, tzinfo=timezone.utc))

    def test_adapt_time(self):
        self.assertEqual(self.ops.adapt_timefield_value(datetime.time(3, 4, 5)), '03:04:05')
        with self.assertRaises(ValueError):
            self.ops.adapt_timefield_value(datetime.time(1, tzinfo=timezone.utc))

    def test_combine_expression(self):
        self.assertEqual(self.ops.combine_expression('^', ['a', 'b']), 'POWER(a,b)')
        self.assertEqual(self.ops.combine_expression('+', ['a', 'b']), 'a + b')

    def test_insert_statement(self):
        self.assertEqual(self.ops.insert_statement(), 'INSERT INTO')
        self.assertEqual(self.ops.insert_statement(ignore_conflicts=True), 'INSERT OR IGNORE INTO')

    def test_sql_flush(self):
        sql = self.ops.sql_flush(no_style(), ['a'], [])
        self.assertEqual(sql, ['DELETE FROM "a";'])


@unittest.skipUnless(connection.vendor == 'sqlite', 'SQLite only')
class SQLiteConnectionTests(SimpleTestCase):
    databases = {'default'}

    def test_ops_type(self):
        self.assertIsInstance(connection.ops, SQLiteOperations)

    def test_user_functions_registered(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT django_date_extract('year', '2019-03-04')")
            self.assertEqual(cursor.fetchone()[0], 2019)
            cursor.execute("SELECT django_datetime_cast_date('2019-03-04 23:30:00', NULL)")
            self.assertEqual(cursor.fetchone()[0], '2019-03-04')
            cursor.execute("SELECT django_date_trunc('month', '2019-03-04')")
            self.assertEqual(cursor.fetchone()[0], '2019-03-01')


@unittest.skipUnless(HAS_CX_ORACLE, 'cx_Oracle required')
class OracleOperationsTests(SimpleTestCase):
    def setUp(self):
        from django.db.backends.oracle.operations import DatabaseOperations
        self.ops = DatabaseOperations(FakeConnection())

    def test_basics(self):
        self.assertEqual(self.ops.quote_name('abc'), '"ABC"')
        self.assertEqual(self.ops.max_name_length(), 30)
        self.assertEqual(self.ops.max_in_list_size(), 1000)
        self.assertIsNone(self.ops.no_limit_value())

    @override_settings(USE_TZ=True)
    def test_tz_conversion(self):
        self.assertEqual(
            self.ops.datetime_cast_date_sql('f', 'UTC'),
            "TRUNC(CAST((FROM_TZ(f, '0:00') AT TIME ZONE 'UTC') AS TIMESTAMP))",
        )
        with self.assertRaises(ValueError):
            self.ops.datetime_cast_date_sql('f', "UTC'; --")
