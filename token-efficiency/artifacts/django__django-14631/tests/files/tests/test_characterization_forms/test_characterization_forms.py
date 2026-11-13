import datetime

from django import forms
from django.core.exceptions import ValidationError
from django.forms.formsets import formset_factory
from django.forms.utils import ErrorDict, ErrorList, flatatt
from django.test import SimpleTestCase


class PersonForm(forms.Form):
    name = forms.CharField(max_length=5)
    age = forms.IntegerField(required=False, initial=7)


class FieldCleanTests(SimpleTestCase):
    def test_charfield_strips_and_empty(self):
        f = forms.CharField()
        self.assertEqual(f.clean('  hi '), 'hi')
        with self.assertRaises(ValidationError) as cm:
            f.clean('')
        self.assertEqual(cm.exception.code, 'required')
        self.assertEqual(forms.CharField(required=False).clean(None), '')

    def test_charfield_max_length_message(self):
        with self.assertRaises(ValidationError) as cm:
            forms.CharField(max_length=2).clean('abc')
        self.assertEqual(
            cm.exception.messages,
            ['Ensure this value has at most 2 characters (it has 3).'],
        )

    def test_integer_and_bool_and_choice(self):
        self.assertEqual(forms.IntegerField().clean(' 12 '), 12)
        with self.assertRaises(ValidationError):
            forms.IntegerField().clean('1.5x')
        self.assertIs(forms.BooleanField(required=False).clean('False'), False)
        c = forms.ChoiceField(choices=[('a', 'A')])
        self.assertEqual(c.clean('a'), 'a')
        with self.assertRaises(ValidationError):
            c.clean('b')

    def test_date_and_multiple_choice(self):
        self.assertEqual(forms.DateField().clean('2020-01-02'), datetime.date(2020, 1, 2))
        self.assertEqual(forms.DateField().clean('01/02/2020'), datetime.date(2020, 1, 2))
        m = forms.MultipleChoiceField(choices=[('a', 'A'), ('b', 'B')])
        self.assertEqual(m.clean(['a', 'b']), ['a', 'b'])

    def test_email_and_regex(self):
        with self.assertRaises(ValidationError):
            forms.EmailField().clean('nope')
        self.assertEqual(forms.EmailField().clean(' a@b.com '), 'a@b.com')
        self.assertEqual(forms.RegexField(r'^\d+$').clean('12'), '12')


class FormTests(SimpleTestCase):
    def test_unbound(self):
        f = PersonForm()
        self.assertFalse(f.is_bound)
        self.assertFalse(f.is_valid())
        self.assertEqual(f.errors, {})
        self.assertEqual(f['age'].value(), 7)

    def test_valid(self):
        f = PersonForm({'name': 'bob', 'age': '3'})
        self.assertTrue(f.is_valid())
        self.assertEqual(f.cleaned_data, {'name': 'bob', 'age': 3})

    def test_invalid(self):
        f = PersonForm({'name': 'toolong', 'age': 'x'})
        self.assertFalse(f.is_valid())
        self.assertEqual(set(f.errors), {'name', 'age'})
        self.assertNotIn('name', f.cleaned_data)
        self.assertIsInstance(f.errors, ErrorDict)
        self.assertEqual(f.errors['age'], ['Enter a whole number.'])

    def test_changed_data(self):
        f = PersonForm({'name': 'a', 'age': '7'}, initial={'name': 'a'})
        self.assertEqual(f.changed_data, [])
        f = PersonForm({'name': 'b', 'age': '8'}, initial={'name': 'a'})
        self.assertEqual(f.changed_data, ['name', 'age'])
        self.assertTrue(f.has_changed())

    def test_clean_field_hook_and_clean(self):
        class F(forms.Form):
            a = forms.CharField()
            b = forms.CharField()

            def clean_a(self):
                return self.cleaned_data['a'].upper()

            def clean(self):
                cleaned = super().clean()
                if cleaned.get('a') == 'X':
                    self.add_error('b', 'bad b')
                    self.add_error(None, 'general')
                return cleaned

        f = F({'a': 'x', 'b': 'y'})
        self.assertFalse(f.is_valid())
        self.assertEqual(f.errors['b'], ['bad b'])
        self.assertEqual(f.non_field_errors(), ['general'])
        self.assertNotIn('b', f.cleaned_data)

    def test_add_error_unknown_field(self):
        f = PersonForm({'name': 'a'})
        with self.assertRaises(ValueError):
            f.add_error('nope', 'x')

    def test_prefix_and_html_names(self):
        f = PersonForm({'p-name': 'a'}, prefix='p')
        self.assertEqual(f['name'].html_name, 'p-name')
        self.assertEqual(f['name'].auto_id, 'id_p-name')
        self.assertTrue(f.is_valid())

    def test_field_order_and_getitem(self):
        f = PersonForm(field_order=['age', 'name'])
        self.assertEqual(list(f.fields), ['age', 'name'])
        with self.assertRaises(KeyError):
            f['zzz']

    def test_render_bound_field(self):
        f = PersonForm({'name': 'bob'})
        self.assertEqual(
            str(f['name']),
            '<input type="text" name="name" value="bob" maxlength="5" required id="id_name">',
        )
        self.assertEqual(f['name'].label, 'Name')
        self.assertEqual(f['name'].label_tag(), '<label for="id_name">Name:</label>')

    def test_as_p_shows_errors(self):
        out = PersonForm({'name': ''}).as_p()
        self.assertIn('<ul class="errorlist">', out)
        self.assertIn('This field is required.', out)

    def test_fields_are_deep_copied(self):
        a, b = PersonForm(), PersonForm()
        a.fields['name'].label = 'X'
        self.assertIsNone(b.fields['name'].label)

    def test_disabled_field_uses_initial(self):
        class F(forms.Form):
            a = forms.CharField(disabled=True, initial='init')

        f = F({'a': 'other'})
        self.assertTrue(f.is_valid())
        self.assertEqual(f.cleaned_data['a'], 'init')
        self.assertEqual(f.changed_data, [])


class UtilsTests(SimpleTestCase):
    def test_flatatt(self):
        self.assertEqual(flatatt({'a': 'b', 'c': True, 'd': False, 'e': None}), ' a="b" c')

    def test_errorlist(self):
        e = ErrorList(['x', 'y'])
        self.assertEqual(e.as_text(), '* x\n* y')
        self.assertEqual(e.as_ul(), '<ul class="errorlist"><li>x</li><li>y</li></ul>')
        self.assertEqual(ErrorList().as_ul(), '')


class FormSetTests(SimpleTestCase):
    def data(self, total, forms_data=()):
        d = {'form-TOTAL_FORMS': str(total), 'form-INITIAL_FORMS': '0'}
        for i, row in enumerate(forms_data):
            for k, v in row.items():
                d['form-%d-%s' % (i, k)] = v
        return d

    def test_management_form_required(self):
        FS = formset_factory(PersonForm)
        fs = FS({})
        self.assertFalse(fs.is_valid())
        self.assertTrue(fs.non_form_errors()[0].startswith('ManagementForm data '))

    def test_extra_and_valid(self):
        FS = formset_factory(PersonForm, extra=2)
        self.assertEqual(len(FS().forms), 2)
        fs = FS(self.data(2, [{'name': 'a'}, {'name': 'b'}]))
        self.assertTrue(fs.is_valid())
        self.assertEqual([c['name'] for c in fs.cleaned_data], ['a', 'b'])

    def test_extra_empty_form_permitted(self):
        FS = formset_factory(PersonForm, extra=2)
        # The 'age' field has an initial value, so a blank extra form counts
        # as changed and is validated.
        fs = FS(self.data(2, [{'name': 'a'}, {}]))
        self.assertFalse(fs.is_valid())
        self.assertEqual(fs.total_form_count(), 2)

        class Plain(forms.Form):
            name = forms.CharField()

        fs = formset_factory(Plain, extra=2)(self.data(2, [{'name': 'a'}, {}]))
        self.assertTrue(fs.is_valid())

    def test_min_num_validate_and_delete(self):
        FS = formset_factory(PersonForm, min_num=1, validate_min=True)
        fs = FS(self.data(0))
        self.assertFalse(fs.is_valid())
        self.assertEqual(fs.non_form_errors(), ['Please submit at least 1 form.'])
        FS2 = formset_factory(PersonForm, can_delete=True)
        fs = FS2(self.data(1, [{'name': 'a', 'DELETE': 'on'}]))
        self.assertTrue(fs.is_valid())
        self.assertEqual(len(fs.deleted_forms), 1)

    def test_max_num_and_empty_form(self):
        FS = formset_factory(PersonForm, extra=5, max_num=2)
        self.assertEqual(len(FS().forms), 2)
        self.assertEqual(FS().empty_form.prefix, 'form-__prefix__')
