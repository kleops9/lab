import datetime
import decimal
import uuid

from django.apps.registry import Apps

from django.core import checks, exceptions
from django.db import models
from django.db.models.fields import NOT_PROVIDED, Field
from django.db.models.fields.json import JSONField
from django.test import SimpleTestCase
from django.test.utils import isolate_apps

APP = "test_characterization_fields"


class FieldBasicsTests(SimpleTestCase):
    def test_creation_counter_increases(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a.creation_counter, b.creation_counter)
        self.assertLess(a, b)

    def test_defaults(self):
        f = models.CharField(max_length=5)
        self.assertFalse(f.null)
        self.assertFalse(f.blank)
        self.assertIs(f.default, NOT_PROVIDED)
        self.assertFalse(f.has_default())
        self.assertEqual(f.get_default(), "")

    def test_get_default_variants(self):
        self.assertEqual(models.IntegerField(default=lambda: 4).get_default(), 4)
        self.assertIsNone(models.IntegerField().get_default())
        self.assertIsNone(models.CharField(max_length=3, null=True).get_default())

    def test_deconstruct(self):
        f = models.CharField(max_length=10, null=True, blank=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertIsNone(name)
        self.assertEqual(path, "django.db.models.CharField")
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {"max_length": 10, "null": True, "blank": True})

    def test_clone(self):
        f = models.IntegerField(null=True)
        c = f.clone()
        self.assertIsNot(f, c)
        self.assertTrue(c.null)

    def test_equality_by_creation_counter(self):
        a = models.IntegerField()
        b = models.IntegerField()
        self.assertNotEqual(a, b)
        self.assertEqual(a, a)
        self.assertEqual(len({a, b}), 2)

    def test_choices_validation(self):
        f = models.IntegerField(choices=[(1, "one"), ("Group", [(2, "two")])])
        self.assertEqual(f.flatchoices, [(1, "one"), (2, "two")])
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.validate(3, None)
        self.assertEqual(cm.exception.code, "invalid_choice")
        f.validate(2, None)

    def test_validate_null_blank(self):
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.IntegerField().validate(None, None)
        self.assertEqual(cm.exception.code, "null")
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.IntegerField().validate("", None)
        self.assertEqual(cm.exception.code, "blank")
        models.IntegerField(null=True, blank=True).validate(None, None)

    def test_internal_type_and_lookups(self):
        self.assertEqual(Field().get_internal_type(), "Field")
        self.assertEqual(models.IntegerField().get_lookup("exact").lookup_name, "exact")
        self.assertIsNone(models.IntegerField().get_lookup("nonexistent"))


class ConversionTests(SimpleTestCase):
    def test_integer(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python("5"), 5)
        self.assertIsNone(f.to_python(None))
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("x")
        self.assertEqual(f.get_prep_value("7"), 7)

    def test_float(self):
        self.assertEqual(models.FloatField().to_python("1.5"), 1.5)
        with self.assertRaises(exceptions.ValidationError):
            models.FloatField().to_python("a")

    def test_decimal(self):
        f = models.DecimalField(max_digits=5, decimal_places=2)
        self.assertEqual(f.to_python("1.234"), decimal.Decimal("1.234"))
        self.assertEqual(f.to_python(1.5), decimal.Decimal("1.5"))
        f.run_validators(decimal.Decimal("123.45"))
        with self.assertRaises(exceptions.ValidationError):
            f.run_validators(decimal.Decimal("1234.5"))

    def test_boolean(self):
        f = models.BooleanField()
        self.assertIs(f.to_python("t"), True)
        self.assertIs(f.to_python("0"), False)
        self.assertIs(f.to_python(1), True)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("maybe")
        self.assertIsNone(models.BooleanField(null=True).to_python(None))

    def test_char(self):
        self.assertEqual(models.CharField(max_length=5).to_python(12), "12")
        self.assertIsNone(models.CharField(max_length=5).to_python(None))
        with self.assertRaises(exceptions.ValidationError):
            models.CharField(max_length=2).run_validators("abc")

    def test_date_and_datetime(self):
        d = models.DateField().to_python("2020-02-03")
        self.assertEqual(d, datetime.date(2020, 2, 3))
        self.assertEqual(
            models.DateField().to_python(datetime.datetime(2020, 2, 3, 4)), d
        )
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.DateField().to_python("2020-13-01")
        self.assertEqual(cm.exception.code, "invalid_date")
        dt = models.DateTimeField().to_python("2020-02-03 04:05:06")
        self.assertEqual(dt, datetime.datetime(2020, 2, 3, 4, 5, 6))
        self.assertEqual(
            models.DateTimeField().to_python(datetime.date(2020, 2, 3)),
            datetime.datetime(2020, 2, 3),
        )

    def test_time_and_duration(self):
        self.assertEqual(
            models.TimeField().to_python("10:11:12"), datetime.time(10, 11, 12)
        )
        self.assertEqual(
            models.DurationField().to_python("1 00:00:05"),
            datetime.timedelta(days=1, seconds=5),
        )

    def test_uuid(self):
        u = uuid.uuid4()
        f = models.UUIDField()
        self.assertEqual(f.to_python(str(u)), u)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("nope")

    def test_field_presets(self):
        self.assertFalse(models.BinaryField().editable)
        self.assertEqual(models.SlugField().max_length, 50)
        self.assertTrue(models.SlugField().db_index)
        self.assertEqual(models.URLField().max_length, 200)
        self.assertEqual(models.EmailField().max_length, 254)

    def test_generic_ip(self):
        f = models.GenericIPAddressField()
        self.assertEqual(f.to_python("::1"), "::1")
        self.assertEqual(f.get_prep_value(""), "")
        with self.assertRaises(exceptions.ValidationError):
            f.run_validators("999.1.1.1")

    def test_auto_fields(self):
        self.assertTrue(models.AutoField(primary_key=True).blank)
        self.assertEqual(models.BigAutoField().get_internal_type(), "BigAutoField")

    def test_date_auto_now(self):
        f = models.DateField(auto_now=True)
        self.assertFalse(f.editable)
        self.assertTrue(f.blank)
        self.assertEqual(f.deconstruct()[3], {"auto_now": True})


def make_ids(field):
    class M(models.Model):
        f = field

        class Meta:
            app_label = APP
            apps = Apps()

    return [e.id for e in M._meta.get_field("f").check()]


@isolate_apps(APP)
class CheckTests(SimpleTestCase):
    def test_charfield_requires_max_length(self):
        self.assertIn("fields.E120", make_ids(models.CharField()))
        self.assertNotIn("fields.E120", make_ids(models.CharField(max_length=3)))

    def test_decimal_checks(self):
        self.assertIn("fields.E130", make_ids(models.DecimalField()))

    def test_bad_choices(self):
        self.assertIn("fields.E005", make_ids(models.IntegerField(choices=[1, 2])))

    def test_mutable_default_warning(self):
        self.assertIn("fields.E010", make_ids(models.JSONField(default={})))

    def test_check_returns_error_objects(self):
        class M(models.Model):
            f = models.CharField()

            class Meta:
                app_label = APP

        err = M._meta.get_field("f").check()[0]
        self.assertIsInstance(err, checks.Error)


class JSONFieldTests(SimpleTestCase):
    def test_roundtrip(self):
        f = JSONField()
        self.assertEqual(f.get_prep_value({"a": 1}), '{"a": 1}')
        self.assertEqual(f.from_db_value('{"a": 1}', None, None), {"a": 1})
        self.assertIsNone(f.from_db_value(None, None, None))

    def test_validate_unserializable(self):
        with self.assertRaises(exceptions.ValidationError) as cm:
            JSONField().validate(object(), None)
        self.assertEqual(cm.exception.code, "invalid")

    def test_internal_type_and_lookup(self):
        self.assertEqual(JSONField().get_internal_type(), "JSONField")
        self.assertEqual(JSONField().get_lookup("contains").lookup_name, "contains")


@isolate_apps(APP)
class ContributeToClassTests(SimpleTestCase):
    def test_attname_column_and_relation(self):
        class Book(models.Model):
            title = models.CharField(max_length=5, verbose_name="The title")
            ref = models.ForeignKey("self", models.CASCADE, null=True)

            class Meta:
                app_label = APP

        t = Book._meta.get_field("title")
        self.assertEqual((t.name, t.attname, t.column), ("title", "title", "title"))
        self.assertEqual(t.verbose_name, "The title")
        r = Book._meta.get_field("ref")
        self.assertEqual((r.name, r.attname, r.column), ("ref", "ref_id", "ref_id"))
        self.assertEqual(str(t), APP + ".Book.title")
        self.assertIs(t.model, Book)
        self.assertEqual(Book(title="x").title, "x")
        self.assertEqual(r.remote_field.model, Book)
        self.assertTrue(r.many_to_one)

    def test_get_display(self):
        class C(models.Model):
            k = models.IntegerField(choices=[(1, "One")])

            class Meta:
                app_label = APP

        self.assertEqual(C(k=1).get_k_display(), "One")
        self.assertEqual(C(k=9).get_k_display(), 9)

    def test_verbose_name_from_name(self):
        class V(models.Model):
            some_field = models.IntegerField()

            class Meta:
                app_label = APP

        self.assertEqual(V._meta.get_field("some_field").verbose_name, "some field")
