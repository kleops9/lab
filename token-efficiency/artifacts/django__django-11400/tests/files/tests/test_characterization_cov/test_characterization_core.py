import datetime
import decimal
import uuid

from django.contrib import admin
from django.contrib.admin import utils
from django.contrib.admin.sites import AlreadyRegistered, NotRegistered
from django.core import exceptions
from django.db import models
from django.test import SimpleTestCase

from .models import Item


class FieldTests(SimpleTestCase):
    def test_char_field_to_python_and_validation(self):
        f = models.CharField(max_length=3)
        self.assertEqual(f.to_python(12), '12')
        self.assertIsNone(f.to_python(None))
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean('abcd', None)
        self.assertEqual(cm.exception.error_list[0].code, 'max_length')

    def test_blank_and_null_validation(self):
        f = models.IntegerField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean(None, None)
        self.assertEqual(cm.exception.code, 'null')
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean('', None)
        self.assertEqual(cm.exception.code, 'invalid')
        self.assertIsNone(models.IntegerField(blank=True, null=True).clean(None, None))

    def test_integer_range_validators(self):
        f = models.PositiveSmallIntegerField()
        self.assertEqual(f.clean(5, None), 5)
        with self.assertRaises(exceptions.ValidationError):
            models.IntegerField().clean('x', None)

    def test_boolean_to_python(self):
        f = models.BooleanField()
        self.assertIs(f.to_python('t'), True)
        self.assertIs(f.to_python('0'), False)
        with self.assertRaises(exceptions.ValidationError):
            f.to_python('maybe')
        self.assertIsNone(models.NullBooleanField().to_python(None))

    def test_decimal_field(self):
        f = models.DecimalField(max_digits=5, decimal_places=2)
        self.assertEqual(f.to_python('1.5'), decimal.Decimal('1.5'))
        with self.assertRaises(exceptions.ValidationError):
            f.clean('12345.1', None)

    def test_date_fields(self):
        self.assertEqual(models.DateField().to_python('2020-02-03'), datetime.date(2020, 2, 3))
        self.assertEqual(
            models.DateField().to_python(datetime.datetime(2020, 2, 3, 4)), datetime.date(2020, 2, 3))
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.DateField().to_python('2020-13-45')
        self.assertEqual(cm.exception.code, 'invalid_date')
        self.assertEqual(models.TimeField().to_python('10:11:12'), datetime.time(10, 11, 12))
        self.assertIsNone(models.DateField(null=True).to_python(None))

    def test_auto_now_makes_field_noneditable_and_blank(self):
        f = models.DateField(auto_now=True)
        self.assertTrue(f.blank)
        self.assertFalse(f.editable)

    def test_choices_and_flatchoices(self):
        f = models.CharField(max_length=1, choices=[('a', 'A'), ('G', [('b', 'B')])])
        self.assertEqual(f.flatchoices, [('a', 'A'), ('b', 'B')])
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.validate('z', None)
        self.assertEqual(cm.exception.code, 'invalid_choice')
        f.validate('b', None)
        self.assertEqual(f.get_choices(include_blank=True)[0], ('', '---------'))

    def test_deconstruct_and_clone(self):
        f = models.CharField(max_length=5, null=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertEqual(path, 'django.db.models.CharField')
        self.assertEqual(kwargs, {'max_length': 5, 'null': True})
        self.assertEqual(f.clone().max_length, 5)

    def test_field_ordering_and_equality(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a, b)
        self.assertNotEqual(a, b)
        self.assertEqual(len({a, b}), 2)

    def test_internal_types(self):
        self.assertEqual(models.SlugField().get_internal_type(), 'SlugField')
        self.assertEqual(models.AutoField(primary_key=True).get_internal_type(), 'AutoField')
        self.assertEqual(models.SlugField().max_length, 50)

    def test_uuid_and_float(self):
        u = uuid.uuid4()
        self.assertEqual(models.UUIDField().to_python(str(u)), u)
        with self.assertRaises(exceptions.ValidationError):
            models.UUIDField().to_python('nope')
        self.assertEqual(models.FloatField().to_python('1.5'), 1.5)

    def test_model_field_meta(self):
        self.assertEqual(Item._meta.get_field('qty').default, 3)
        self.assertEqual(Item().qty, 3)
        self.assertEqual(Item._meta.get_field('name').verbose_name, 'name')

    def test_foreign_key_deconstruct(self):
        f = models.ForeignKey(Item, models.CASCADE)
        self.assertEqual(f.remote_field.model, Item)
        self.assertEqual(f.deconstruct()[3]['on_delete'], models.CASCADE)


class UtilsTests(SimpleTestCase):
    def test_quote_unquote_roundtrip(self):
        s = 'a/b_c:d"e<'
        q = utils.quote(s)
        self.assertNotIn('/', q)
        self.assertEqual(utils.unquote(q), s)

    def test_flatten(self):
        self.assertEqual(utils.flatten([1, [2, 3], (4, 5)]), [1, 2, 3, 4, 5])
        self.assertEqual(utils.flatten_fieldsets([(None, {'fields': ['a', ('b', 'c')]})]), ['a', 'b', 'c'])

    def test_label_for_field(self):
        self.assertEqual(utils.label_for_field('name', Item), 'name')
        with self.assertRaises(AttributeError):
            utils.label_for_field('nope', Item)

    def test_lookup_needs_distinct(self):
        self.assertFalse(utils.lookup_needs_distinct(Item._meta, 'name'))

    def test_display_for_value(self):
        self.assertEqual(utils.display_for_value(None, '-'), '-')
        self.assertEqual(utils.display_for_value([1, 2], '-'), '1, 2')
        self.assertEqual(utils.display_for_value(None, 'EMPTY'), 'EMPTY')
        self.assertEqual(utils.display_for_value(3, '-'), '3')

    def test_display_for_field(self):
        self.assertEqual(utils.display_for_field(None, models.CharField(), '-'), '-')
        self.assertIn('img', utils.display_for_field(True, models.BooleanField(), '-'))

    def test_pretty_name(self):
        self.assertEqual(utils.pretty_name('foo_bar'), 'Foo bar')


class SiteTests(SimpleTestCase):
    def test_register_unregister(self):
        site = admin.AdminSite(name='cc')
        site.register(Item)
        self.assertTrue(site.is_registered(Item))
        self.assertIsInstance(site._registry[Item], admin.ModelAdmin)
        with self.assertRaises(AlreadyRegistered):
            site.register(Item)
        site.unregister(Item)
        with self.assertRaises(NotRegistered):
            site.unregister(Item)

    def test_register_decorator_and_options(self):
        site = admin.AdminSite(name='cc2')

        @admin.register(Item, site=site)
        class A(admin.ModelAdmin):
            list_display = ('name',)

        self.assertIsInstance(site._registry[Item], A)
        self.assertEqual(site._registry[Item].get_list_display(None), ('name',))

    def test_modeladmin_defaults(self):
        ma = admin.ModelAdmin(Item, admin.AdminSite())
        self.assertEqual(ma.get_fields(None), ['name', 'qty'])
        self.assertEqual(ma.list_per_page, 100)
        self.assertEqual(ma.get_search_fields(None), ())
        self.assertEqual(ma.get_ordering(None), ())
        self.assertEqual(ma.get_fieldsets(None), [(None, {'fields': ['name', 'qty']})])

    def test_site_urls_and_names(self):
        site = admin.AdminSite(name='cc3')
        site.register(Item)
        names = [getattr(p, 'name', None) for p in site.urls[0]]
        self.assertIn('index', names)
        self.assertIn('login', names)
        self.assertEqual(site.urls[2], 'cc3')

    def test_empty_value_display(self):
        self.assertEqual(admin.AdminSite().empty_value_display, '-')
        self.assertEqual(admin.ModelAdmin(Item, admin.AdminSite()).get_empty_value_display(), '-')

    def test_list_filters_exported(self):
        self.assertTrue(issubclass(admin.BooleanFieldListFilter, admin.FieldListFilter))
        self.assertTrue(issubclass(admin.SimpleListFilter, admin.ListFilter))
