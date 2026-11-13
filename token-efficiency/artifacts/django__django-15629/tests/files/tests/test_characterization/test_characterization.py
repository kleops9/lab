import datetime
import decimal
import importlib
import uuid

from django.core import exceptions
from django.core.management.color import no_style
from django.db import connection, models
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.base.operations import BaseDatabaseOperations
from django.db.backends.base.validation import BaseDatabaseValidation
from django.db.backends.sqlite3.base import DatabaseWrapper as SQLiteWrapper
from django.db.models.fields import NOT_PROVIDED
from django.test import SimpleTestCase


class FieldBasicsTests(SimpleTestCase):
    def test_not_provided_is_class(self):
        self.assertIsInstance(NOT_PROVIDED, type)

    def test_creation_counter_increases(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a.creation_counter, b.creation_counter)
        self.assertLess(a, b)

    def test_auto_created_counter_negative(self):
        self.assertLess(models.IntegerField(auto_created=True).creation_counter, 0)

    def test_deconstruct_charfield(self):
        f = models.CharField(max_length=10, null=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertEqual(path, "django.db.models.CharField")
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {"max_length": 10, "null": True})

    def test_deconstruct_omits_defaults(self):
        self.assertEqual(models.IntegerField().deconstruct()[3], {})

    def test_clone_is_distinct(self):
        f = models.CharField(max_length=5)
        c = f.clone()
        self.assertIsNot(f, c)
        self.assertEqual(c.max_length, 5)
        self.assertNotEqual(f, c)

    def test_flatchoices(self):
        f = models.CharField(max_length=1, choices=[("a", "A"), ("G", [("b", "B")])])
        self.assertEqual(f.flatchoices, [("a", "A"), ("b", "B")])

    def test_blank_choice_prepended(self):
        f = models.CharField(max_length=1, choices=[("a", "A")])
        self.assertEqual(f.get_choices()[0], ("", "---------"))
        self.assertEqual(f.get_choices(include_blank=False), [("a", "A")])

    def test_validate_choices(self):
        f = models.CharField(max_length=1, choices=[("a", "A")])
        f.validate("a", None)
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.validate("z", None)
        self.assertEqual(cm.exception.code, "invalid_choice")

    def test_null_and_blank_validation(self):
        f = models.IntegerField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean(None, None)
        self.assertEqual(cm.exception.code, "null")
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean("", None)
        self.assertEqual(cm.exception.code, "invalid")
        self.assertIsNone(models.IntegerField(blank=True).validate("", None))

    def test_defaults(self):
        self.assertFalse(models.IntegerField().has_default())
        self.assertIsNone(models.IntegerField().get_default())
        self.assertEqual(models.IntegerField(default=3).get_default(), 3)
        self.assertEqual(models.IntegerField(default=lambda: 4).get_default(), 4)
        self.assertEqual(models.CharField(max_length=1).get_default(), "")
        self.assertIsNone(models.CharField(max_length=1, null=True).get_default())


class ConversionTests(SimpleTestCase):
    def test_integer(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python("5"), 5)
        self.assertIsNone(f.to_python(None))
        self.assertEqual(f.get_prep_value("7"), 7)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("x")

    def test_integer_range_validators(self):
        # SQLite reports no integer range, so no range validator is added;
        # the DB CHECK constraint enforces positivity instead.
        models.PositiveSmallIntegerField().run_validators(-1)
        models.SmallIntegerField().run_validators(2**20)

    def test_char(self):
        f = models.CharField(max_length=3)
        self.assertEqual(f.to_python(12), "12")
        self.assertIsNone(f.to_python(None))
        with self.assertRaises(exceptions.ValidationError):
            f.run_validators("abcd")

    def test_boolean(self):
        f = models.BooleanField()
        self.assertIs(f.to_python("t"), True)
        self.assertIs(f.to_python("0"), False)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("maybe")

    def test_float(self):
        self.assertEqual(models.FloatField().to_python("1.5"), 1.5)

    def test_decimal(self):
        f = models.DecimalField(max_digits=5, decimal_places=2)
        self.assertEqual(f.to_python("1.234"), decimal.Decimal("1.234"))
        self.assertEqual(f.to_python(1.1), decimal.Decimal("1.1"))
        self.assertEqual(f.get_db_prep_save("1.239", connection), "1.24")
        with self.assertRaises(exceptions.ValidationError):
            f.run_validators(decimal.Decimal("1234.5"))

    def test_date_time_fields(self):
        self.assertEqual(
            models.DateField().to_python("2020-01-02"), datetime.date(2020, 1, 2)
        )
        self.assertEqual(
            models.DateTimeField().to_python("2020-01-02 03:04:05"),
            datetime.datetime(2020, 1, 2, 3, 4, 5),
        )
        self.assertEqual(models.TimeField().to_python("03:04"), datetime.time(3, 4))
        with self.assertRaises(exceptions.ValidationError):
            models.DateField().to_python("nope")

    def test_duration(self):
        self.assertEqual(
            models.DurationField().to_python("1 02:03:04"),
            datetime.timedelta(days=1, hours=2, minutes=3, seconds=4),
        )

    def test_uuid(self):
        u = uuid.UUID(int=1)
        f = models.UUIDField()
        self.assertEqual(f.to_python(str(u)), u)
        # SQLite has no native uuid type: stored as a hex string.
        self.assertEqual(f.get_db_prep_value(u, connection), u.hex)

    def test_binary(self):
        f = models.BinaryField()
        self.assertFalse(f.editable)
        self.assertEqual(f.to_python("YWI="), b"ab")

    def test_generic_ip(self):
        f = models.GenericIPAddressField()
        self.assertEqual(f.to_python("::1"), "::1")
        self.assertEqual(f.get_prep_value(""), "")

    def test_json_roundtrip(self):
        f = models.JSONField()
        self.assertEqual(f.get_prep_value({"a": 1}), '{"a": 1}')
        self.assertEqual(f.from_db_value('{"a": 1}', None, connection), {"a": 1})
        self.assertIsNone(f.from_db_value(None, None, connection))


class FieldChecksTests(SimpleTestCase):
    def ids(self, field):
        field.set_attributes_from_name("f")
        return [e.id for e in field.check()]

    def test_charfield_requires_max_length(self):
        self.assertEqual(self.ids(models.CharField()), ["fields.E120"])
        self.assertEqual(self.ids(models.CharField(max_length=1)), [])

    def test_decimal_requires_args(self):
        self.assertIn("fields.E130", self.ids(models.DecimalField()))
        self.assertIn("fields.E132", self.ids(models.DecimalField(decimal_places=1)))

    def test_bad_choices(self):
        ids = self.ids(models.CharField(max_length=1, choices="ab"))
        self.assertEqual(ids, ["fields.E004"])

    def test_primary_key_null(self):
        self.assertIn(
            "fields.E007", self.ids(models.IntegerField(primary_key=True, null=True))
        )

    def test_boolean_null_ok(self):
        self.assertEqual(self.ids(models.BooleanField(null=True)), [])

    def test_autofield_needs_primary_key(self):
        self.assertEqual(self.ids(models.AutoField()), ["fields.E100"])


class FieldTypeTests(SimpleTestCase):
    def test_db_types_on_sqlite(self):
        db_type = lambda f: f.db_type(connection)  # noqa: E731
        self.assertEqual(db_type(models.AutoField(primary_key=True)), "integer")
        self.assertEqual(db_type(models.CharField(max_length=7)), "varchar(7)")
        self.assertEqual(db_type(models.TextField()), "text")
        self.assertEqual(
            db_type(models.DecimalField(max_digits=5, decimal_places=2)), "decimal"
        )
        self.assertEqual(db_type(models.BooleanField()), "bool")
        self.assertEqual(db_type(models.PositiveIntegerField()), "integer unsigned")
        self.assertEqual(db_type(models.JSONField()), "text")

    def test_internal_types(self):
        self.assertEqual(models.SlugField().get_internal_type(), "SlugField")
        self.assertEqual(models.EmailField().get_internal_type(), "CharField")
        self.assertEqual(models.FileField().get_internal_type(), "FileField")

    def test_field_defaults(self):
        self.assertEqual(models.SlugField().max_length, 50)
        self.assertTrue(models.SlugField().db_index)
        self.assertEqual(models.EmailField().max_length, 254)
        self.assertEqual(models.FileField().max_length, 100)

    def test_autofield_flags(self):
        f = models.AutoField(primary_key=True)
        self.assertTrue(f.blank)
        self.assertIsNone(f.get_prep_value(None))


class SQLiteBackendTests(SimpleTestCase):
    databases = {"default"}

    def test_wrapper_attributes(self):
        self.assertEqual(SQLiteWrapper.vendor, "sqlite")
        self.assertEqual(SQLiteWrapper.display_name, "SQLite")
        self.assertTrue(issubclass(SQLiteWrapper, BaseDatabaseWrapper))
        self.assertEqual(
            SQLiteWrapper.data_types["CharField"], "varchar(%(max_length)s)"
        )
        self.assertEqual(SQLiteWrapper.operators["exact"], "= %s")
        self.assertEqual(
            SQLiteWrapper.data_type_check_constraints["PositiveIntegerField"],
            '"%(column)s" >= 0',
        )

    def test_ops_quote_name(self):
        self.assertEqual(connection.ops.quote_name("a"), '"a"')
        self.assertEqual(connection.ops.quote_name('"a"'), '"a"')

    def test_ops_misc(self):
        ops = connection.ops
        self.assertEqual(ops.no_limit_value(), -1)
        self.assertEqual(ops.pk_default_value(), "NULL")
        self.assertEqual(ops.bulk_batch_size(["a", "b"], range(10)), 499)
        self.assertEqual(ops.bulk_batch_size(["a"], range(10)), 500)

    def test_ops_sql_flush(self):
        sql = connection.ops.sql_flush(no_style(), ["t1"])
        self.assertEqual(sql, ['DELETE FROM "t1";'])

    def test_ops_date_extract(self):
        sql = connection.ops.date_extract_sql("YEAR", "col")
        self.assertEqual(sql, "django_date_extract('year', col)")

    def test_features(self):
        self.assertTrue(connection.features.supports_transactions)
        self.assertFalse(connection.features.has_native_uuid_field)
        self.assertFalse(connection.features.has_select_for_update)

    def test_creation_in_memory(self):
        creation = connection.creation
        self.assertTrue(creation.is_in_memory_db(":memory:"))
        self.assertTrue(creation.is_in_memory_db("file:x?mode=memory"))
        self.assertFalse(creation.is_in_memory_db("/tmp/x.db"))

    def test_registered_functions(self):
        with connection.cursor() as c:
            c.execute("SELECT django_date_extract('year', '2020-03-04')")
            self.assertEqual(c.fetchone()[0], 2020)
            c.execute("SELECT 'abc' REGEXP 'a.c'")
            self.assertEqual(c.fetchone()[0], 1)

    def test_component_types(self):
        self.assertIsInstance(connection.ops, BaseDatabaseOperations)
        self.assertIsInstance(connection.validation, BaseDatabaseValidation)
        self.assertEqual(connection.validation.check(), [])


class BaseBackendTests(SimpleTestCase):
    def test_base_ops_abstract(self):
        ops = BaseDatabaseOperations(connection)
        with self.assertRaises(NotImplementedError):
            ops.quote_name("x")
        with self.assertRaises(NotImplementedError):
            ops.date_extract_sql("year", "c")

    def test_base_ops_defaults(self):
        ops = BaseDatabaseOperations(connection)
        self.assertIsNone(ops.max_name_length())
        self.assertEqual(ops.limit_offset_sql(2, 5).strip(), "LIMIT 3 OFFSET 2")
        self.assertEqual(ops.limit_offset_sql(None, None), "")
        self.assertEqual(ops.combine_expression("+", ["a", "b"]), "a + b")
        self.assertEqual(ops.combine_expression("^", ["a", "b"]), "a ^ b")
        self.assertEqual(
            ops.integer_field_range("PositiveIntegerField"), (0, 2147483647)
        )
        self.assertEqual(
            ops.integer_field_range("SmallIntegerField"), (-32768, 32767)
        )

    def test_queries_limit(self):
        self.assertEqual(BaseDatabaseWrapper.queries_limit, 9000)

    def test_oracle_requires_driver(self):
        try:
            importlib.import_module("cx_Oracle")
        except ImportError:
            with self.assertRaises(exceptions.ImproperlyConfigured):
                importlib.import_module("django.db.backends.oracle.base")
