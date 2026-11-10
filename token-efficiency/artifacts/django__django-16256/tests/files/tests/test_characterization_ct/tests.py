import datetime
import decimal
import uuid

from django.contrib.contenttypes.models import ContentType
from django.core import exceptions
from django.core.validators import MinValueValidator
from django.db import connection, models
from django.test import SimpleTestCase, TestCase

from .models import Item, Tag

APP = "test_characterization_ct"


class ContentTypeTests(TestCase):
    def setUp(self):
        ContentType.objects.clear_cache()

    def test_get_for_model_creates_and_caches(self):
        ct = ContentType.objects.get_for_model(Item)
        self.assertEqual((ct.app_label, ct.model), (APP, "item"))
        with self.assertNumQueries(0):
            self.assertEqual(ContentType.objects.get_for_model(Item), ct)

    def test_get_for_models_and_id(self):
        res = ContentType.objects.get_for_models(Item, Tag)
        self.assertEqual(set(res), {Item, Tag})
        self.assertEqual(ContentType.objects.get_for_id(res[Item].id), res[Item])

    def test_model_class_and_str(self):
        ct = ContentType.objects.get_for_model(Item)
        self.assertIs(ct.model_class(), Item)
        self.assertEqual(ct.app_labeled_name, f"{APP} | item")
        self.assertEqual(str(ct), f"{APP} | item")

    def test_stale_model_class_is_none(self):
        ct = ContentType.objects.create(app_label="nope", model="gone")
        self.assertIsNone(ct.model_class())
        self.assertEqual(str(ct), "gone")

    def test_natural_key(self):
        ct = ContentType.objects.get_for_model(Item)
        self.assertEqual(ContentType.objects.get_by_natural_key(APP, "item"), ct)
        self.assertEqual(ct.natural_key(), (APP, "item"))

    def test_get_object_for_this_type(self):
        item = Item.objects.create(name="a")
        ct = ContentType.objects.get_for_model(Item)
        self.assertEqual(ct.get_object_for_this_type(pk=item.pk), item)
        self.assertEqual(list(ct.get_all_objects_for_this_type()), [item])


class GenericRelationTests(TestCase):
    def test_gfk_assign_sets_fields(self):
        item = Item.objects.create(name="a")
        tag = Tag.objects.create(name="t", target=item)
        self.assertEqual(tag.object_id, item.pk)
        self.assertEqual(tag.content_type, ContentType.objects.get_for_model(Item))
        self.assertEqual(Tag.objects.get(pk=tag.pk).target, item)

    def test_gfk_none(self):
        tag = Tag.objects.create(name="t", target=Item.objects.create(name="a"))
        tag.target = None
        self.assertIsNone(tag.content_type_id)
        self.assertIsNone(tag.object_id)
        self.assertIsNone(tag.target)

    def test_gfk_dangling_returns_none(self):
        item = Item.objects.create(name="a")
        tag = Tag.objects.create(name="t", target=item)
        Item.objects.filter(pk=item.pk)._raw_delete(using="default")
        self.assertIsNone(Tag.objects.get(pk=tag.pk).target)

    def test_gfk_prefetch(self):
        item = Item.objects.create(name="a")
        Tag.objects.create(name="t", target=item)
        with self.assertNumQueries(2):
            tags = list(Tag.objects.prefetch_related("target"))
            self.assertEqual(tags[0].target, item)

    def test_gfk_filter_not_supported(self):
        with self.assertRaises(exceptions.FieldError):
            Tag.objects.filter(target=1)

    def test_generic_relation_manager(self):
        item = Item.objects.create(name="a")
        t = item.tags.create(name="x")
        self.assertEqual(t.target, item)
        self.assertEqual(list(item.tags.all()), [t])
        self.assertEqual(Item.objects.create(name="b").tags.count(), 0)
        item.tags.clear()
        self.assertEqual(Tag.objects.count(), 0)

    def test_generic_relation_query_and_cascade_delete(self):
        item = Item.objects.create(name="a")
        item.tags.create(name="x")
        self.assertEqual(Item.objects.filter(tags__name="x").get(), item)
        item.delete()
        self.assertEqual(Tag.objects.count(), 0)

    def test_generic_relation_add_and_set(self):
        item = Item.objects.create(name="a")
        ct = ContentType.objects.get_for_model(Tag)
        t = Tag.objects.create(name="x", content_type=ct, object_id=0)
        item.tags.add(t)
        self.assertEqual(t.object_id, item.pk)
        self.assertEqual(t.content_type, ContentType.objects.get_for_model(Item))
        item.tags.set([])
        self.assertEqual(item.tags.count(), 0)


class FieldTests(SimpleTestCase):
    def test_integer_to_python(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python("5"), 5)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("x")

    def test_integer_validators_range(self):
        with self.assertRaises(exceptions.ValidationError):
            models.IntegerField(validators=[MinValueValidator(1)]).clean(0, None)

    def test_null_blank_validation(self):
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.IntegerField().clean(None, None)
        self.assertEqual(cm.exception.code, "null")
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.CharField(max_length=3).clean("", None)
        self.assertEqual(cm.exception.code, "blank")
        # null=True alone does not allow None through clean(); blank=True is needed.
        with self.assertRaises(exceptions.ValidationError):
            models.IntegerField(null=True).clean(None, None)
        self.assertIsNone(models.IntegerField(null=True, blank=True).clean(None, None))

    def test_choices(self):
        f = models.CharField(max_length=1, choices=[("a", "A")])
        self.assertEqual(f.clean("a", None), "a")
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean("b", None)
        self.assertEqual(cm.exception.code, "invalid_choice")

    def test_flatchoices(self):
        f = models.IntegerField(choices=[("G", [(1, "one")]), (2, "two")])
        self.assertEqual(f.flatchoices, [(1, "one"), (2, "two")])

    def test_char_max_length(self):
        f = models.CharField(max_length=2)
        with self.assertRaises(exceptions.ValidationError):
            f.clean("abc", None)
        self.assertEqual(f.to_python(5), "5")
        self.assertIsNone(f.to_python(None))

    def test_boolean_to_python(self):
        f = models.BooleanField()
        self.assertIs(f.to_python("t"), True)
        self.assertIs(f.to_python("0"), False)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python("maybe")

    def test_decimal(self):
        f = models.DecimalField(max_digits=4, decimal_places=2)
        self.assertEqual(f.to_python("1.5"), decimal.Decimal("1.5"))
        with self.assertRaises(exceptions.ValidationError):
            f.clean("123.4", None)

    def test_date_and_datetime_to_python(self):
        self.assertEqual(
            models.DateField().to_python("2020-01-02"), datetime.date(2020, 1, 2)
        )
        self.assertEqual(
            models.DateTimeField().to_python(datetime.date(2020, 1, 2)),
            datetime.datetime(2020, 1, 2),
        )
        with self.assertRaises(exceptions.ValidationError):
            models.DateField().to_python("2020-13-01")

    def test_uuid_to_python(self):
        u = uuid.uuid4()
        self.assertEqual(models.UUIDField().to_python(str(u)), u)
        with self.assertRaises(exceptions.ValidationError):
            models.UUIDField().to_python("zz")

    def test_deconstruct(self):
        f = models.CharField(max_length=5, null=True)
        f.set_attributes_from_name("n")
        self.assertEqual(
            f.deconstruct(),
            ("n", "django.db.models.CharField", [], {"max_length": 5, "null": True}),
        )

    def test_field_ordering_and_equality(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertNotEqual(a, b)
        self.assertLess(a, b)
        self.assertEqual(len({a, b}), 2)

    def test_defaults(self):
        self.assertIsNone(models.IntegerField().get_default())
        self.assertEqual(models.CharField(max_length=1).get_default(), "")
        self.assertEqual(models.IntegerField(default=lambda: 3).get_default(), 3)

    def test_internal_and_db_types(self):
        self.assertEqual(
            models.AutoField(primary_key=True).get_internal_type(), "AutoField"
        )
        self.assertEqual(
            models.TextField().db_type(connection), connection.data_types["TextField"]
        )
        self.assertEqual(models.JSONField().get_internal_type(), "JSONField")
        self.assertFalse(models.BinaryField().editable)

    def test_check_errors(self):
        class M(models.Model):
            c = models.CharField()
            d = models.DecimalField()

            class Meta:
                app_label = APP

        ids = {e.id for e in M.check()}
        self.assertIn("fields.E120", ids)
        self.assertIn("fields.E130", ids)
