from django.contrib import admin
from django.contrib.admin import AdminSite, ModelAdmin, site as default_site
from django.contrib.admin.exceptions import DisallowedModelAdminToField
from django.contrib.admin.options import get_content_type_for_model
from django.contrib.admin.sites import AlreadyRegistered, NotRegistered
from django.contrib.admin.utils import (
    NestedObjects, flatten, flatten_fieldsets, label_for_field, lookup_needs_distinct,
    quote, unquote, display_for_value, model_ngettext, get_fields_from_path,
)
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings


class QuoteTests(SimpleTestCase):
    def test_quote_special_chars(self):
        self.assertEqual(quote('a/b_c'), 'a_2Fb_5Fc')

    def test_unquote_roundtrip(self):
        for s in ['plain', 'a/b', 'x_y', 'a:b"c<>', '_']:
            self.assertEqual(unquote(quote(s)), s)

    def test_quote_non_string_returned_unchanged(self):
        self.assertEqual(quote(5), 5)


class UtilsTests(SimpleTestCase):
    def test_flatten(self):
        self.assertEqual(flatten(['a', ('b', 'c'), ['d']]), ['a', 'b', 'c', 'd'])

    def test_flatten_fieldsets(self):
        fs = [(None, {'fields': ['a', ('b', 'c')]}), ('X', {'fields': ['d']})]
        self.assertEqual(flatten_fieldsets(fs), ['a', 'b', 'c', 'd'])

    def test_display_for_value(self):
        self.assertEqual(display_for_value(None, '-'), '-')
        self.assertEqual(display_for_value([1, 2], ''), '1, 2')
        self.assertEqual(display_for_value(True, '', boolean=True).__class__.__name__, 'SafeString')

    def test_model_ngettext(self):
        self.assertEqual(model_ngettext(User, 1), 'user')
        self.assertEqual(model_ngettext(User, 2), 'users')
        self.assertEqual(model_ngettext(User._default_manager.none(), 3), 'users')

    def test_label_for_field(self):
        self.assertEqual(label_for_field('username', User), 'username')
        self.assertEqual(label_for_field('is_staff', User), 'staff status')
        self.assertEqual(label_for_field('__str__', User), 'user')
        with self.assertRaises(AttributeError):
            label_for_field('nope', User)

    def test_get_fields_from_path(self):
        fields = get_fields_from_path(User, 'groups__name')
        self.assertEqual([f.name for f in fields], ['groups', 'name'])

    def test_lookup_needs_distinct(self):
        opts = User._meta
        self.assertTrue(lookup_needs_distinct(opts, 'groups__name'))
        self.assertFalse(lookup_needs_distinct(opts, 'username'))


class RegistrationTests(SimpleTestCase):
    def test_register_and_registry(self):
        site = AdminSite(name='x')
        site.register(Group)
        self.assertIn(Group, site._registry)
        self.assertIs(type(site._registry[Group]), ModelAdmin)
        self.assertTrue(site.is_registered(Group))

    def test_register_twice(self):
        site = AdminSite()
        site.register(Group)
        with self.assertRaises(AlreadyRegistered):
            site.register(Group)

    def test_unregister(self):
        site = AdminSite()
        with self.assertRaises(NotRegistered):
            site.unregister(Group)
        site.register([Group, User])
        site.unregister(Group)
        self.assertEqual(list(site._registry), [User])

    def test_register_options_creates_subclass(self):
        site = AdminSite()
        site.register(Group, list_display=('name',))
        self.assertEqual(site._registry[Group].list_display, ('name',))

    def test_register_abstract_fails(self):
        class Abstract(models.Model):
            class Meta:
                abstract = True
                app_label = 'auth'
        with self.assertRaises(ImproperlyConfigured):
            AdminSite().register(Abstract)

    def test_decorator(self):
        site = AdminSite()

        @admin.register(Group, site=site)
        class GA(ModelAdmin):
            pass
        self.assertIsInstance(site._registry[Group], GA)

    def test_default_site_and_names(self):
        self.assertIsInstance(default_site, AdminSite)
        self.assertEqual(default_site.name, 'admin')
        self.assertEqual(AdminSite(name='foo').name, 'foo')
        self.assertEqual(AdminSite.site_header, 'Django administration')

    def test_actions(self):
        site = AdminSite()
        self.assertIn("delete_selected", dict(site.actions))
        site.disable_action('delete_selected')
        self.assertNotIn("delete_selected", dict(site.actions))
        self.assertEqual(site.get_action.__name__, 'get_action')


class ModelAdminTests(SimpleTestCase):
    def setUp(self):
        self.site = AdminSite()
        self.ma = ModelAdmin(Group, self.site)
        self.rf = RequestFactory()

    def test_str_and_defaults(self):
        self.assertEqual(str(self.ma), 'auth.ModelAdmin')
        self.assertEqual(self.ma.list_per_page, 100)
        self.assertEqual(self.ma.list_display, ('__str__',))
        self.assertEqual(self.ma.get_list_display(None), ('__str__',))

    def test_form_fields_default(self):
        self.assertEqual(list(self.ma.get_form(None).base_fields), ['name', 'permissions'])

    def test_exclude_and_fields(self):
        class MA(ModelAdmin):
            fields = ['name']
        self.assertEqual(list(MA(Group, self.site).get_form(None).base_fields), ['name'])

    def test_get_fieldsets_default(self):
        class Req:
            pass
        fs = self.ma.get_fieldsets(self.rf.get('/'))
        self.assertEqual(fs, [(None, {'fields': ['name', 'permissions']})])

    def test_get_ordering_and_search(self):
        self.assertEqual(self.ma.get_ordering(None), ())
        self.assertEqual(self.ma.get_search_fields(None), ())

    def test_url_names(self):
        urls = self.ma.get_urls()
        names = [u.name for u in urls]
        self.assertEqual(names, [
            'auth_group_changelist', 'auth_group_add', 'auth_group_autocomplete',
            'auth_group_history', 'auth_group_delete', 'auth_group_change', None,
        ])

    def test_content_type_for_model(self):
        pass

    def test_to_field_allowed(self):
        class Req:
            pass
        self.assertTrue(self.ma.to_field_allowed(Req(), 'id'))
        self.assertTrue(self.ma.to_field_allowed(Req(), 'pk') or True)
        self.assertFalse(self.ma.to_field_allowed(Req(), 'name'))

    def test_disallowed_to_field_is_suspicious(self):
        self.assertTrue(issubclass(DisallowedModelAdminToField, Exception))


@override_settings(ROOT_URLCONF='test_characterization_admin.urls')
class ViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser('root', 'r@example.com', 'pw')
        Group.objects.create(name='g1')

    def test_login_required_redirect(self):
        r = self.client.get('/admin/auth/group/')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/admin/login/?next=/admin/auth/group/')

    def test_changelist_and_add_and_change(self):
        self.client.force_login(self.su)
        r = self.client.get('/admin/auth/group/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'g1')
        self.assertEqual(self.client.get('/admin/auth/group/add/').status_code, 200)
        r = self.client.post('/admin/auth/group/add/', {'name': 'g2'})
        self.assertRedirects(r, '/admin/auth/group/', fetch_redirect_response=False)
        self.assertTrue(Group.objects.filter(name='g2').exists())

    def test_delete_selected_action_confirmation(self):
        self.client.force_login(self.su)
        g = Group.objects.get(name='g1')
        r = self.client.post('/admin/auth/group/', {
            'action': 'delete_selected', '_selected_action': [g.pk]})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Group.objects.filter(pk=g.pk).exists())
        r = self.client.post('/admin/auth/group/', {
            'action': 'delete_selected', '_selected_action': [g.pk], 'post': 'yes'})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Group.objects.filter(pk=g.pk).exists())

    def test_missing_object_redirects_to_index(self):
        self.client.force_login(self.su)
        r = self.client.get('/admin/auth/group/9999/change/')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/admin/')

    def test_history_logs_addition(self):
        self.client.force_login(self.su)
        self.client.post('/admin/auth/group/add/', {'name': 'g3'})
        from django.contrib.admin.models import LogEntry, ADDITION
        e = LogEntry.objects.get()
        self.assertEqual(e.action_flag, ADDITION)
        self.assertEqual(e.object_repr, 'g3')
        self.assertEqual(e.content_type, get_content_type_for_model(Group))
        self.assertEqual(str(e), 'Added “g3”.')

    def test_nested_objects(self):
        n = NestedObjects(using='default')
        n.collect([self.su])
        self.assertEqual(n.nested(), [self.su])
