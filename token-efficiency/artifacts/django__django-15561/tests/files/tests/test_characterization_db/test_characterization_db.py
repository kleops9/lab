import datetime
import decimal
import uuid

from django.core import exceptions
from django.db import connection, connections, models
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.base.operations import BaseDatabaseOperations
from django.db.backends.utils import truncate_name
from django.test import SimpleTestCase, TestCase


class FieldCleanTests(SimpleTestCase):
    def test_integer_to_python(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python("5"), 5)
        self.assertIsNone(f.to_python(None))
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.to_python("abc")
        self.assertEqual(cm.exception.code, "invalid")

    def test_clean_null_and_blank(self):
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.IntegerField().clean(None, None)
        self.assertEqual(cm.exception.code, "null")
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.CharField(max_length=3).clean("", None)
        self.assertEqual(cm.exception.code, "blank")
        self.assertEqual(models.IntegerField(null=True, blank=True).clean(None, None), None)

    def test_choices_validation(self):
        f = models.CharField(max_length=1, choices=[("a", "A"), ("b", "B")])
        self.assertEqual(f.clean("a", None), "a")
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean("z", None)
        self.assertEqual(cm.exception.code, "invalid_choice")

    def test_grouped_choices_flatchoices(self):
        f = models.CharField(choices=[("G", [("a", "A")]), ("b", "B")])
        self.assertEqual(f.flatchoices, [("a", "A"), ("b", "B")])

    def test_charfield_max_length_validator(self):
        f = models.CharField(max_length=2)
        with self.assertRaises(exceptions.ValidationError):
            f.clean("abc", None)
        self.assertEqual(f.to_python(12), "12")

    def test_boolean_to_python(self):
        f = models.BooleanField()
        for v, exp in [("t", True), ("False", False), ("1", True), (0, False)]:
            self.assertIs(f.to_python(v), exp)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("maybe")

    def test_decimal_to_python(self):
        f = models.DecimalField(max_digits=5, decimal_places=2)
        self.assertEqual(f.to_python("1.5"), decimal.Decimal("1.5"))
        self.assertEqual(f.to_python(1.5), decimal.Decimal("1.5"))
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("x")

    def test_date_and_datetime_to_python(self):
        self.assertEqual(models.DateField().to_python("2020-01-02"), datetime.date(2020, 1, 2))
        self.assertEqual(
            models.DateTimeField().to_python(datetime.date(2020, 1, 2)),
            datetime.datetime(2020, 1, 2, 0, 0),
        )
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.DateField().to_python("2020-13-45")
        self.assertEqual(cm.exception.code, "invalid_date")

    def test_uuid_to_python(self):
        u = uuid.uuid4()
        f = models.UUIDField()
        self.assertEqual(f.to_python(str(u)), u)
        self.assertEqual(f.to_python(u.int), u)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("nope")

    def test_duration_and_float(self):
        self.assertEqual(
            models.DurationField().to_python("1 00:00:05"),
            datetime.timedelta(days=1, seconds=5),
        )
        self.assertEqual(models.FloatField().to_python("1.5"), 1.5)


class FieldMetaTests(SimpleTestCase):
    def test_deconstruct(self):
        f = models.CharField(max_length=10, null=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertEqual(path, "django.db.models.CharField")
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {"max_length": 10, "null": True})

    def test_deconstruct_omits_defaults(self):
        self.assertEqual(models.IntegerField().deconstruct()[3], {})

    def test_creation_counter_ordering_and_eq(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a, b)
        self.assertNotEqual(a, b)
        self.assertNotEqual(hash(a), hash(b))

    def test_autofield_primary_key_and_internal_types(self):
        self.assertEqual(models.AutoField(primary_key=True).get_internal_type(), "AutoField")
        self.assertEqual(models.BigAutoField(primary_key=True).db_type(connection) is not None, True)
        self.assertEqual(models.TextField().get_internal_type(), "TextField")
        self.assertEqual(models.EmailField().get_internal_type(), "CharField")
        self.assertEqual(models.EmailField().max_length, 254)
        self.assertEqual(models.SlugField().max_length, 50)
        self.assertTrue(models.SlugField().db_index)

    def test_check_errors(self):
        def ids(f):
            f.set_attributes_from_name("x")
            return [e.id for e in f.check()]

        self.assertIn("fields.E120", ids(models.CharField()))
        self.assertIn("fields.E130", ids(models.DecimalField()))
        self.assertIn("fields.E100", ids(models.AutoField()))
        self.assertEqual(ids(models.CharField(max_length=5)), [])

    def test_check_bad_choices_and_pk_null(self):
        bad = models.CharField(max_length=1, choices=1)
        bad.set_attributes_from_name("x")
        self.assertIn("fields.E004", [e.id for e in bad.check()])
        good = models.CharField(max_length=1, choices=[("a", "A")])
        good.set_attributes_from_name("x")
        self.assertEqual(good.check(), [])

    def test_default_resolution(self):
        self.assertEqual(models.IntegerField(default=3).get_default(), 3)
        self.assertEqual(models.IntegerField(default=lambda: 4).get_default(), 4)
        self.assertIsNone(models.IntegerField(null=True).get_default())
        self.assertEqual(models.CharField(max_length=1).get_default(), "")

    def test_get_prep_value(self):
        self.assertEqual(models.IntegerField().get_prep_value("7"), 7)
        self.assertIsNone(models.IntegerField().get_prep_value(None))
        self.assertIsNone(models.CharField(max_length=1).get_prep_value(None))
        self.assertEqual(models.CharField(max_length=3).get_prep_value(5), "5")

    def test_verbose_name_from_attname(self):
        f = models.IntegerField()
        f.set_attributes_from_name("my_field_name")
        self.assertEqual(f.verbose_name, "my field name")
        self.assertEqual(f.attname, "my_field_name")
        self.assertEqual(f.column, "my_field_name")

    def test_db_type_suffix_and_db_parameters(self):
        f = models.CharField(max_length=7)
        f.set_attributes_from_name("x")
        params = f.db_parameters(connection)
        self.assertEqual(params["check"], None)
        self.assertIn("7", params["type"])

    def test_formfield_types(self):
        from django import forms

        self.assertIsInstance(models.IntegerField().formfield(), forms.IntegerField)
        self.assertIsInstance(models.BooleanField().formfield(), forms.BooleanField)
        f = models.CharField(max_length=4, choices=[("a", "A")]).formfield()
        self.assertIsInstance(f, forms.TypedChoiceField)
        self.assertEqual(models.CharField(max_length=4).formfield().max_length, 4)

    def test_boolean_default_is_not_null(self):
        self.assertFalse(models.BooleanField().null)
        self.assertTrue(models.BooleanField(null=True).null)



class OperationsTests(SimpleTestCase):
    def test_truncate_name(self):
        self.assertEqual(truncate_name("short", 10), "short")
        out = truncate_name("a_very_long_identifier", 10)
        self.assertEqual(len(out), 10)
        self.assertEqual(truncate_name("anything", None), "anything")

    def test_base_operations_abstractish(self):
        ops = BaseDatabaseOperations(connection=connection)
        with self.assertRaises(NotImplementedError):
            ops.quote_name("x")
        self.assertEqual(ops.limit_offset_sql(2, 5), "LIMIT 3 OFFSET 2")
        self.assertEqual(ops.limit_offset_sql(None, None), "")
        self.assertEqual(ops.pk_default_value(), "DEFAULT")
        self.assertEqual(ops.max_name_length(), None)
        self.assertEqual(ops.bulk_batch_size(["a"], [1, 2]), 2)

    def test_adapt_decimal_and_ints(self):
        ops = connection.ops
        self.assertEqual(
            ops.adapt_decimalfield_value(decimal.Decimal("1.234"), 5, 2), "1.23"
        )
        self.assertIsNone(ops.adapt_datefield_value(None))
        self.assertEqual(ops.adapt_datefield_value(datetime.date(2020, 1, 2)), "2020-01-02")
        self.assertEqual(
            BaseDatabaseOperations.integer_field_ranges["SmallIntegerField"],
            (-32768, 32767),
        )

    def test_prep_for_like_query_escapes(self):
        self.assertEqual(connection.ops.prep_for_like_query("a%b_c"), "a\\%b\\_c")

    def test_date_interval_sql_not_implemented(self):
        ops = BaseDatabaseOperations(connection=connection)
        with self.assertRaises(NotImplementedError):
            ops.date_extract_sql("year", "f")

    def test_sql_flush_validation(self):
        ops = BaseDatabaseOperations(connection=connection)
        with self.assertRaises(NotImplementedError):
            ops.sql_flush(None, [])


class WrapperTests(TestCase):
    def test_wrapper_basics(self):
        self.assertIsInstance(connections["default"], BaseDatabaseWrapper)
        self.assertEqual(connection.alias, "default")
        self.assertTrue(connection.is_usable())
        self.assertIsNotNone(connection.vendor)

    def test_cursor_executes(self):
        with connection.cursor() as c:
            c.execute("SELECT 1")
            self.assertEqual(c.fetchone()[0], 1)

    def test_atomic_state_inside_testcase(self):
        self.assertTrue(connection.in_atomic_block)
        self.assertFalse(connection.get_autocommit())
        with connection.cursor():
            pass

    def test_savepoint_rollback_flag(self):
        connection.set_rollback(False)
        self.assertFalse(connection.get_rollback())
        connection.set_rollback(True)
        self.assertTrue(connection.get_rollback())
        connection.set_rollback(False)

    def test_execute_wrapper(self):
        calls = []

        def wrapper(execute, sql, params, many, context):
            calls.append((sql, many))
            return execute(sql, params, many, context)

        with connection.execute_wrapper(wrapper):
            with connection.cursor() as c:
                c.execute("SELECT 2")
        self.assertEqual(calls, [("SELECT 2", False)])

    def test_features_and_schema_editor(self):
        self.assertIsInstance(connection.features.supports_transactions, bool)
        self.assertTrue(hasattr(connection.schema_editor(), "create_model"))

    def test_on_commit_runs_immediately_outside_atomic_only(self):
        ran = []
        connection.on_commit(lambda: ran.append(1))
        self.assertEqual(ran, [])  # deferred in TestCase atomic block
        self.assertEqual(len(connection.run_on_commit), 1)
