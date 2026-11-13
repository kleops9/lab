import copy
from django.core import exceptions
from django.db import models
from django.db.models.fields import NOT_PROVIDED, Field
from django.db.models.fields.files import FieldFile
from django.test import SimpleTestCase
from django.test.utils import isolate_apps


class FieldBasicsTests(SimpleTestCase):
    def test_creation_counter_increases(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a.creation_counter, b.creation_counter)
        self.assertLess(a, b)

    def test_auto_creation_counter_negative(self):
        self.assertLess(models.AutoField(primary_key=True, auto_created=True).creation_counter, 0)

    def test_defaults(self):
        f = models.CharField(max_length=3)
        self.assertIs(f.default, NOT_PROVIDED)
        self.assertFalse(f.has_default())
        self.assertEqual(f.get_default(), "")
        self.assertFalse(f.null)
        self.assertFalse(f.blank)

    def test_charfield_default_is_empty_string_when_not_null(self):
        f = models.CharField(max_length=3)
        self.assertEqual(f.get_default(), "")

    def test_callable_default(self):
        f = models.IntegerField(default=lambda: 7)
        self.assertEqual(f.get_default(), 7)

    def test_fields_equality_and_hash(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertNotEqual(a, b)
        self.assertEqual(a, copy.copy(a))
        self.assertEqual(len({a, copy.copy(a), b}), 2)

    def test_deconstruct(self):
        f = models.CharField(max_length=5, null=True, db_index=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertEqual(path, "django.db.models.CharField")
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {"max_length": 5, "null": True, "db_index": True})

    def test_clone_preserves_kwargs(self):
        f = models.DecimalField(max_digits=5, decimal_places=2)
        self.assertEqual(f.clone().deconstruct()[3], f.deconstruct()[3])

    def test_choices_flatchoices_and_display(self):
        f = models.CharField(max_length=1, choices=[("a", "A"), ("G", [("b", "B")])])
        self.assertEqual(f.flatchoices, [("a", "A"), ("b", "B")])

    def test_choices_validation(self):
        f = models.CharField(max_length=1, choices=[("a", "A")])
        self.assertEqual(f.clean("a", None), "a")
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean("z", None)
        self.assertEqual(cm.exception.code, "invalid_choice")

    def test_null_and_blank_validation(self):
        f = models.IntegerField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean(None, None)
        self.assertEqual(cm.exception.code, "null")
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.CharField(max_length=3).clean("", None)
        self.assertEqual(cm.exception.code, "blank")
        self.assertEqual(models.CharField(max_length=3, blank=True).clean("", None), "")

    def test_repr_unbound_and_bound(self):
        self.assertEqual(repr(models.IntegerField()), "<django.db.models.fields.IntegerField>")

    @isolate_apps("test_characterization_fields")
    def test_bound_field_attributes(self):
        class M(models.Model):
            title = models.CharField(max_length=3, verbose_name=None)

            class Meta:
                app_label = "test_characterization_fields"

        f = M._meta.get_field("title")
        self.assertEqual(f.name, "title")
        self.assertEqual(f.attname, "title")
        self.assertEqual(f.column, "title")
        self.assertEqual(f.verbose_name, "title")
        self.assertEqual(f.model, M)
        self.assertEqual(str(f), "test_characterization_fields.M.title")
        self.assertEqual(repr(f), "<django.db.models.fields.CharField: title>")
        self.assertEqual(f.get_attname_column(), ("title", "title"))
        self.assertIsInstance(M._meta.pk, models.AutoField)


class ConversionTests(SimpleTestCase):
    def test_integer(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python("5"), 5)
        self.assertIsNone(f.to_python(None))
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("x")

    def test_boolean(self):
        f = models.BooleanField()
        self.assertIs(f.to_python("t"), True)
        self.assertIs(f.to_python("0"), False)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("maybe")
        self.assertIsNone(models.BooleanField(null=True).to_python(None))

    def test_float_and_decimal(self):
        from decimal import Decimal

        self.assertEqual(models.FloatField().to_python("1.5"), 1.5)
        d = models.DecimalField(max_digits=4, decimal_places=2)
        self.assertEqual(d.to_python("1.50"), Decimal("1.50"))
        self.assertEqual(d.to_python(1.5), Decimal("1.5"))
        with self.assertRaises(exceptions.ValidationError):
            d.to_python("abc")

    def test_decimal_validators(self):
        from decimal import Decimal

        d = models.DecimalField(max_digits=4, decimal_places=2)
        d.run_validators(Decimal("12.34"))
        with self.assertRaises(exceptions.ValidationError):
            d.run_validators(Decimal("123.4"))

    def test_char_and_text(self):
        self.assertEqual(models.CharField(max_length=3).to_python(12), "12")
        self.assertIsNone(models.CharField(max_length=3).to_python(None))
        with self.assertRaises(exceptions.ValidationError):
            models.CharField(max_length=3).run_validators("abcd")

    def test_dates(self):
        import datetime

        self.assertEqual(models.DateField().to_python("2020-01-02"), datetime.date(2020, 1, 2))
        self.assertEqual(
            models.DateField().to_python(datetime.datetime(2020, 1, 2, 3)),
            datetime.date(2020, 1, 2),
        )
        self.assertEqual(models.TimeField().to_python("10:11:12"), datetime.time(10, 11, 12))
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.DateField().to_python("2020-13-45")
        self.assertEqual(cm.exception.code, "invalid_date")
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.DateField().to_python("nope")
        self.assertEqual(cm.exception.code, "invalid")

    def test_auto_now_flags(self):
        f = models.DateTimeField(auto_now=True)
        self.assertTrue(f.editable is False and f.blank is True)
        self.assertEqual(f.deconstruct()[3], {"auto_now": True})

    def test_uuid(self):
        import uuid

        u = uuid.uuid4()
        f = models.UUIDField()
        self.assertEqual(f.to_python(str(u)), u)
        self.assertEqual(f.to_python(u.int), u)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("bad")

    def test_duration_and_binary(self):
        import datetime

        self.assertEqual(
            models.DurationField().to_python("1 00:00:01"),
            datetime.timedelta(days=1, seconds=1),
        )
        b = models.BinaryField()
        self.assertFalse(b.editable)

    def test_ip_and_slug_email_url(self):
        f = models.GenericIPAddressField()
        self.assertEqual(f.to_python(" 1.2.3.4 ".strip()), "1.2.3.4")
        with self.assertRaises(exceptions.ValidationError):
            f.run_validators("1.2.3")
        self.assertEqual(models.SlugField().max_length, 50)
        self.assertEqual(models.EmailField().max_length, 254)
        self.assertEqual(models.URLField().max_length, 200)
        self.assertTrue(models.SlugField().db_index)

    def test_json_field(self):
        f = models.JSONField()
        self.assertEqual(f.from_db_value('{"a": 1}', None, None), {"a": 1})
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.validate(object(), None)
        self.assertEqual(cm.exception.code, "invalid")


class CheckTests(SimpleTestCase):
    @isolate_apps("test_characterization_fields")
    def test_charfield_requires_max_length(self):
        class M(models.Model):
            c = models.CharField()

            class Meta:
                app_label = "test_characterization_fields"

        errors = M._meta.get_field("c").check()
        self.assertEqual([e.id for e in errors], ["fields.E120"])

    @isolate_apps("test_characterization_fields")
    def test_decimal_and_reserved_name_checks(self):
        class M(models.Model):
            d = models.DecimalField()
            pk2 = models.CharField(max_length=1, choices="ab")

            class Meta:
                app_label = "test_characterization_fields"

        ids = sorted(e.id for e in M._meta.get_field("d").check())
        self.assertEqual(ids, ["fields.E130", "fields.E132"])
        self.assertEqual([e.id for e in M._meta.get_field("pk2").check()], ["fields.E004"])


@isolate_apps("test_characterization_fields")
class RelatedFieldTests(SimpleTestCase):
    def make(self):
        class Author(models.Model):
            class Meta:
                app_label = "test_characterization_fields"

        class Book(models.Model):
            author = models.ForeignKey(Author, models.CASCADE, related_name="books")
            tags = models.ManyToManyField("Tag")

            class Meta:
                app_label = "test_characterization_fields"

        class Tag(models.Model):
            class Meta:
                app_label = "test_characterization_fields"

        return Author, Book, Tag

    def test_foreign_key(self):
        Author, Book, _ = self.make()
        f = Book._meta.get_field("author")
        self.assertEqual(f.attname, "author_id")
        self.assertEqual(f.column, "author_id")
        self.assertIs(f.remote_field.model, Author)
        self.assertEqual(f.remote_field.get_accessor_name(), "books")
        self.assertTrue(f.many_to_one)
        self.assertEqual(f.target_field, Author._meta.pk)
        self.assertEqual(f.deconstruct()[3]["related_name"], "books")
        self.assertEqual(Author._meta.get_field("books"), f.remote_field)

    def test_fk_descriptors(self):
        Author, Book, _ = self.make()
        a = Author(pk=3)
        b = Book(author=a)
        self.assertEqual(b.author_id, 3)
        self.assertIs(b.author, a)
        b.author = None
        self.assertIsNone(b.author_id)

    def test_m2m(self):
        _, Book, Tag = self.make()
        f = Book._meta.get_field("tags")
        self.assertTrue(f.many_to_many)
        self.assertEqual(f.remote_field.through._meta.db_table, "test_characterization_fields_book_tags")
        self.assertEqual(
            [x.name for x in f.remote_field.through._meta.fields], ["id", "book", "tag"]
        )
        self.assertEqual(f.m2m_column_name(), "book_id")
        self.assertEqual(f.m2m_reverse_name(), "tag_id")

    def test_one_to_one(self):
        class A(models.Model):
            class Meta:
                app_label = "test_characterization_fields"

        class B(models.Model):
            a = models.OneToOneField(A, models.CASCADE)

            class Meta:
                app_label = "test_characterization_fields"

        f = B._meta.get_field("a")
        self.assertTrue(f.one_to_one)
        self.assertTrue(f.unique)
        self.assertEqual(f.remote_field.get_accessor_name(), "b")

    def test_fk_on_delete_required_and_checks(self):
        with self.assertRaises(TypeError):
            models.ForeignKey("self")

        class M(models.Model):
            x = models.ForeignKey("Missing", models.CASCADE)
            y = models.ForeignKey("self", models.SET_NULL)

            class Meta:
                app_label = "test_characterization_fields"

        self.assertEqual([e.id for e in M._meta.get_field("y").check()], ["fields.E320"])


@isolate_apps("test_characterization_fields")
class FileFieldTests(SimpleTestCase):
    def test_filefield(self):
        class M(models.Model):
            f = models.FileField(upload_to="up")
            i = models.ImageField(upload_to="up")

            class Meta:
                app_label = "test_characterization_fields"

        field = M._meta.get_field("f")
        self.assertEqual(field.max_length, 100)
        m = M(f="up/a.txt")
        self.assertIsInstance(m.f, FieldFile)
        self.assertEqual(m.f.name, "up/a.txt")
        self.assertTrue(m.f)
        self.assertFalse(M().f)
        self.assertEqual(field.generate_filename(m, "x/y.txt"), "up/x/y.txt")
        self.assertEqual(field.get_prep_value(m.f), "up/a.txt")
        self.assertEqual(field.deconstruct()[3]["upload_to"], "up")
        self.assertIsInstance(M._meta.get_field("i"), models.FileField)
        self.assertIsInstance(M._meta.get_field("i").check(), list)


class MiscTests(SimpleTestCase):
    def test_field_subclass_registry_and_lookups(self):
        self.assertIn("exact", Field.get_lookups())
        self.assertIn("icontains", models.CharField.get_lookups())
        self.assertIsNotNone(models.IntegerField().get_lookup("gte"))
        self.assertIsNone(models.IntegerField().get_lookup("nonexistent"))

    def test_internal_types(self):
        self.assertEqual(models.BigAutoField().get_internal_type(), "BigAutoField")
        self.assertEqual(models.TextField().get_internal_type(), "TextField")
