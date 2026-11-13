import datetime
from decimal import Decimal

from django import forms
from django.core import exceptions
from django.db import models
from django.test import SimpleTestCase, TestCase


from .models import Item


class ModelFieldTests(SimpleTestCase):
    def test_integer_to_python(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python('5'), 5)
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.to_python('x')
        self.assertEqual(cm.exception.code, 'invalid')

    def test_char_get_prep_value_and_check(self):
        f = models.CharField(max_length=3)
        self.assertEqual(f.get_prep_value(12), '12')
        self.assertEqual(Item._meta.get_field('name').check(), [])
        self.assertEqual(models.CharField()._check_max_length_attribute()[0].id, 'fields.E120')

    def test_blank_and_null_validation(self):
        f = models.IntegerField()
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean(None, None)
        self.assertEqual(cm.exception.code, 'null')
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean('', None)
        self.assertEqual(cm.exception.code, 'invalid')
        # null=True alone is not enough: blank=False still rejects None.
        with self.assertRaises(exceptions.ValidationError) as cm:
            models.IntegerField(null=True).clean(None, None)
        self.assertEqual(cm.exception.code, 'blank')
        self.assertIsNone(models.IntegerField(null=True, blank=True).clean(None, None))

    def test_max_length_validator(self):
        f = models.CharField(max_length=3)
        with self.assertRaises(exceptions.ValidationError):
            f.clean('abcd', None)
        self.assertEqual(f.clean('abc', None), 'abc')

    def test_choices(self):
        f = models.CharField(max_length=1, choices=[('a', 'A'), ('b', 'B')])
        self.assertEqual(f.clean('a', None), 'a')
        with self.assertRaises(exceptions.ValidationError) as cm:
            f.clean('z', None)
        self.assertEqual(cm.exception.code, 'invalid_choice')
        self.assertEqual(f.flatchoices, [('a', 'A'), ('b', 'B')])

    def test_decimal_and_date(self):
        self.assertEqual(models.DecimalField(max_digits=4, decimal_places=2).to_python('1.5'), Decimal('1.5'))
        self.assertEqual(models.DateField().to_python('2020-01-02'), datetime.date(2020, 1, 2))
        self.assertIs(models.BooleanField().to_python('t'), True)

    def test_deconstruct_and_clone(self):
        f = models.CharField(max_length=3, null=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertIsNone(name)
        self.assertEqual(path, 'django.db.models.CharField')
        self.assertEqual(kwargs, {'max_length': 3, 'null': True})
        self.assertEqual(f.clone().max_length, 3)

    def test_ordering_by_creation_counter(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a, b)
        self.assertNotEqual(a, b)

    def test_field_on_model(self):
        f = Item._meta.get_field('name')
        self.assertEqual(f.attname, 'name')
        self.assertEqual(f.model, Item)
        self.assertEqual(str(f), 'test_characterization_fields_forms.Item.name')
        self.assertEqual(Item._meta.get_field('qty').get_default(), 3)
        self.assertEqual(Item().qty, 3)

    def test_formfield_mapping(self):
        self.assertIsInstance(models.CharField(max_length=4).formfield(), forms.CharField)
        self.assertEqual(models.CharField(max_length=4).formfield().max_length, 4)
        self.assertIsInstance(models.TextField().formfield().widget, forms.Textarea)
        self.assertIsInstance(models.BooleanField().formfield(), forms.BooleanField)
        c = models.CharField(max_length=1, choices=[('a', 'A')]).formfield()
        self.assertIsInstance(c, forms.TypedChoiceField)
        self.assertEqual(c.choices, [('', '---------'), ('a', 'A')])
        self.assertFalse(models.IntegerField(blank=True).formfield().required)


class FormFieldTests(SimpleTestCase):
    def test_charfield(self):
        f = forms.CharField(max_length=3, strip=True)
        self.assertEqual(f.clean('  ab '), 'ab')
        with self.assertRaises(forms.ValidationError) as cm:
            f.clean('abcd')
        self.assertEqual(cm.exception.error_list[0].code, 'max_length')
        with self.assertRaises(forms.ValidationError) as cm:
            f.clean('')
        self.assertEqual(cm.exception.messages, ['This field is required.'])
        self.assertEqual(forms.CharField(required=False).clean(None), '')

    def test_integer_and_decimal(self):
        self.assertEqual(forms.IntegerField(min_value=1).clean(' 4 '), 4)
        with self.assertRaises(forms.ValidationError):
            forms.IntegerField(min_value=1).clean('0')
        self.assertEqual(forms.DecimalField(decimal_places=1).clean('1.5'), Decimal('1.5'))
        with self.assertRaises(forms.ValidationError):
            forms.DecimalField(decimal_places=1).clean('1.55')
        self.assertIsNone(forms.IntegerField(required=False).clean(''))

    def test_boolean_and_null_boolean(self):
        self.assertIs(forms.BooleanField(required=False).clean('False'), False)
        with self.assertRaises(forms.ValidationError):
            forms.BooleanField().clean(False)
        self.assertIs(forms.NullBooleanField().clean('True'), True)
        self.assertIsNone(forms.NullBooleanField().clean('x'))

    def test_dates(self):
        self.assertEqual(forms.DateField().clean('2020-03-04'), datetime.date(2020, 3, 4))
        self.assertEqual(forms.DateField(input_formats=['%d.%m.%Y']).clean('04.03.2020'), datetime.date(2020, 3, 4))
        with self.assertRaises(forms.ValidationError):
            forms.DateField().clean('nope')

    def test_choice_and_multiple(self):
        f = forms.ChoiceField(choices=[('a', 'A'), ('b', 'B')])
        self.assertEqual(f.clean('a'), 'a')
        with self.assertRaises(forms.ValidationError) as cm:
            f.clean('c')
        self.assertEqual(cm.exception.code, 'invalid_choice')
        m = forms.MultipleChoiceField(choices=[('a', 'A'), ('b', 'B')])
        self.assertEqual(m.clean(['a', 'b']), ['a', 'b'])
        self.assertEqual(forms.TypedChoiceField(choices=[('1', 'x')], coerce=int).clean('1'), 1)

    def test_email_url_regex_slug(self):
        self.assertEqual(forms.EmailField().clean(' a@b.com '), 'a@b.com')
        with self.assertRaises(forms.ValidationError):
            forms.EmailField().clean('a')
        self.assertEqual(forms.URLField().clean('example.com'), 'http://example.com')
        with self.assertRaises(forms.ValidationError):
            forms.RegexField(r'^\d+$').clean('a')
        with self.assertRaises(forms.ValidationError):
            forms.SlugField().clean('a b')

    def test_split_datetime(self):
        f = forms.SplitDateTimeField()
        self.assertEqual(f.clean(['2020-01-02', '03:04:05']), datetime.datetime(2020, 1, 2, 3, 4, 5))

    def test_has_changed_and_widget_attrs(self):
        self.assertFalse(forms.CharField().has_changed('a', 'a'))
        self.assertTrue(forms.CharField().has_changed('a', 'b'))
        self.assertEqual(forms.CharField(max_length=4).widget.attrs['maxlength'], '4')
        self.assertTrue(forms.CharField().widget.is_required)

    def test_error_messages_override(self):
        f = forms.CharField(error_messages={'required': 'Need it'})
        with self.assertRaises(forms.ValidationError) as cm:
            f.clean('')
        self.assertEqual(cm.exception.messages, ['Need it'])


class SampleForm(forms.Form):
    name = forms.CharField(max_length=5)
    age = forms.IntegerField(required=False)

    def clean(self):
        data = super().clean()
        if data.get('name') == 'bad':
            raise forms.ValidationError('bad name')
        return data


class FormTests(SimpleTestCase):
    def test_unbound(self):
        f = SampleForm()
        self.assertFalse(f.is_bound)
        self.assertFalse(f.is_valid())
        self.assertEqual(list(f.fields), ['name', 'age'])

    def test_valid(self):
        f = SampleForm({'name': 'abc', 'age': '3'})
        self.assertTrue(f.is_valid())
        self.assertEqual(f.cleaned_data, {'name': 'abc', 'age': 3})
        self.assertEqual(f.changed_data, ['name', 'age'])

    def test_errors(self):
        f = SampleForm({'name': 'toolong', 'age': 'x'})
        self.assertEqual(set(f.errors), {'name', 'age'})
        self.assertNotIn('name', f.cleaned_data)
        self.assertEqual(f.errors['age'], ['Enter a whole number.'])

    def test_non_field_errors(self):
        f = SampleForm({'name': 'bad'})
        self.assertEqual(f.non_field_errors(), ['bad name'])
        f.add_error('age', 'oops')
        self.assertEqual(f.errors['age'], ['oops'])

    def test_rendering(self):
        f = SampleForm(auto_id='id_%s', prefix='p')
        html = str(f['name'])
        self.assertIn('name="p-name"', html)
        self.assertIn('maxlength="5"', html)
        self.assertIn('required', html)
        self.assertEqual(f['name'].label, 'Name')
        self.assertIn('<tr>', f.as_table())
        self.assertIn('<li>', f.as_ul())

    def test_initial_and_declared_order(self):
        self.assertEqual(SampleForm(initial={'name': 'zz'})['name'].value(), 'zz')

        class Sub(SampleForm):
            extra = forms.CharField()
        self.assertEqual(list(Sub().fields), ['name', 'age', 'extra'])


class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ['name', 'qty']


class ModelFormTests(TestCase):
    def test_fields_from_model(self):
        self.assertEqual(list(ItemForm().fields), ['name', 'qty'])
        self.assertEqual(ItemForm().fields['qty'].initial, 3)

    def test_save(self):
        item = ItemForm({'name': 'a', 'qty': '2'}).save()
        self.assertEqual(Item.objects.get().qty, 2)
        self.assertEqual(item.name, 'a')

    def test_invalid_model_validation(self):
        f = ItemForm({'name': 'toolong', 'qty': '2'})
        self.assertFalse(f.is_valid())
        with self.assertRaises(ValueError):
            f.save()

    def test_model_choice_field(self):
        a = Item.objects.create(name='a')
        f = forms.ModelChoiceField(Item.objects.all())
        self.assertEqual(f.clean(str(a.pk)), a)
        self.assertEqual(f.empty_label, '---------')
        with self.assertRaises(forms.ValidationError) as cm:
            f.clean('999')
        self.assertEqual(cm.exception.code, 'invalid_choice')
        self.assertIsNone(forms.ModelChoiceField(Item.objects.all(), required=False).clean(''))
        m = forms.ModelMultipleChoiceField(Item.objects.all())
        self.assertEqual(list(m.clean([a.pk])), [a])

    def test_modelchoice_empty_label(self):
        a = Item.objects.create(name='a')
        f = forms.ModelChoiceField(Item.objects.all(), empty_label=None)
        self.assertEqual([c[0] for c in f.choices], [a.pk])
        f = forms.ModelChoiceField(Item.objects.all(), empty_label='none')
        self.assertEqual(list(f.choices)[0], ('', 'none'))
