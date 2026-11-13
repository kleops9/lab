from django.contrib import admin
from django.contrib.admin import AdminSite, ModelAdmin, SimpleListFilter
from django.contrib.admin.checks import ModelAdminChecks
from django.contrib.admin.sites import AlreadyRegistered, NotRegistered
from django.contrib.admin.utils import (
    display_for_value, label_for_field, lookup_needs_distinct, model_ngettext,
    quote, unquote,
)
from django.contrib.auth.models import Group, User
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


def ids(model_admin):
    return [e.id for e in model_admin.check()]


class UtilsTests(SimpleTestCase):
    def test_quote_roundtrip(self):
        s = 'a/b_c:d"e'
        self.assertEqual(quote(s), 'a_2Fb_5Fc_3Ad_22e')
        self.assertEqual(unquote(quote(s)), s)

    def test_quote_non_string_passthrough(self):
        self.assertEqual(quote(5), 5)

    def test_model_ngettext(self):
        self.assertEqual(model_ngettext(User, 1), 'user')
        self.assertEqual(model_ngettext(User, 2), 'users')

    def test_display_for_value(self):
        self.assertEqual(display_for_value(None, '-'), '-')
        self.assertEqual(display_for_value(True, '-'), 'True')
        self.assertEqual(display_for_value([1, 2], '-'), '1, 2')
        self.assertEqual(display_for_value(3, '-'), '3')

    def test_label_for_field(self):
        self.assertEqual(label_for_field('username', User), 'username')
        self.assertEqual(label_for_field('first_name', User), 'first name')
        self.assertEqual(label_for_field('__str__', User), 'user')

    def test_label_for_field_unknown(self):
        with self.assertRaises(AttributeError):
            label_for_field('nope', User)

    def test_label_for_field_from_admin_method(self):
        class MA(ModelAdmin):
            def shout(self, obj):
                return 'x'
            shout.short_description = 'Loud'
        self.assertEqual(label_for_field('shout', User, MA(User, AdminSite())), 'Loud')

    def test_lookup_needs_distinct(self):
        self.assertFalse(lookup_needs_distinct(User._meta, 'username'))
        self.assertTrue(lookup_needs_distinct(User._meta, 'groups__name'))


class SiteTests(SimpleTestCase):
    def test_register_unregister(self):
        site = AdminSite(name='mysite')
        self.assertFalse(site.is_registered(User))
        site.register(User)
        self.assertTrue(site.is_registered(User))
        self.assertIs(type(site._registry[User]), ModelAdmin)
        with self.assertRaises(AlreadyRegistered):
            site.register(User)
        site.unregister(User)
        with self.assertRaises(NotRegistered):
            site.unregister(User)

    def test_register_iterable_and_options(self):
        site = AdminSite()
        site.register([User, Group], list_display=('pk',))
        self.assertEqual(site._registry[User].list_display, ('pk',))
        self.assertEqual(site._registry[Group].list_display, ('pk',))

    def test_register_abstract_fails(self):
        from django.db import models

        class Abs(models.Model):
            class Meta:
                abstract = True
                app_label = 'auth'
        with self.assertRaises(ImproperlyConfigured):
            AdminSite().register(Abs)

    def test_urls_and_names(self):
        urls, app_name, namespace = AdminSite(name='mysite').urls
        self.assertEqual((app_name, namespace), ('admin', 'mysite'))
        self.assertTrue(len(urls) > 3)

    def test_default_site_is_adminsite_instance(self):
        self.assertIsInstance(admin.site, AdminSite)
        self.assertEqual(admin.site.name, 'admin')


class ModelAdminTests(SimpleTestCase):
    def setUp(self):
        self.site = AdminSite()

    def test_defaults(self):
        ma = ModelAdmin(User, self.site)
        self.assertEqual(ma.list_display, ('__str__',))
        self.assertEqual(ma.list_per_page, 100)

    def test_get_fields_default(self):
        self.assertEqual(ModelAdmin(Group, self.site).get_fields(None), ['name', 'permissions'])

    def test_fieldsets_default(self):
        fs = ModelAdmin(Group, self.site).get_fieldsets(None)
        self.assertEqual(fs, [(None, {'fields': ['name', 'permissions']})])

    def test_search_and_ordering_defaults(self):
        ma = ModelAdmin(Group, self.site)
        self.assertEqual(ma.get_search_fields(None), ())
        self.assertEqual(ma.get_ordering(None), ())

    def test_get_urls_names(self):
        names = [u.name for u in ModelAdmin(Group, self.site).get_urls()]
        self.assertEqual(names, [
            'auth_group_changelist', 'auth_group_add', 'auth_group_autocomplete',
            'auth_group_history',
            'auth_group_delete', 'auth_group_change', None,
        ])

    def test_permissions_from_user_perms(self):
        class U:
            def has_perm(self, p):
                return p == 'auth.view_group'

        class R:
            user = U()
        ma = ModelAdmin(Group, self.site)
        self.assertTrue(ma.has_view_permission(R()))
        self.assertFalse(ma.has_change_permission(R()))
        self.assertFalse(ma.has_add_permission(R()))
        self.assertFalse(ma.has_delete_permission(R()))


class ChecksTests(SimpleTestCase):
    def make(self, **attrs):
        return type('MA', (ModelAdmin,), attrs)(User, AdminSite())

    def test_valid(self):
        self.assertEqual(ids(self.make(list_display=('username', 'email'))), [])

    def test_list_display_missing(self):
        self.assertEqual(ids(self.make(list_display=('nope',))), ['admin.E108'])

    def test_list_display_m2m(self):
        self.assertEqual(ids(self.make(list_display=('groups',))), ['admin.E109'])

    def test_list_display_callable_and_admin_attr(self):
        ma = self.make(list_display=(lambda o: 1, 'helper'), helper=lambda s, o: 1)
        self.assertEqual(ids(ma), [])

    def test_list_display_not_list(self):
        self.assertEqual(ids(self.make(list_display='username')), ['admin.E107'])

    def test_list_display_links_not_in_display(self):
        ma = self.make(list_display=('username',), list_display_links=('email',))
        self.assertEqual(ids(ma), ['admin.E111'])

    def test_misc_errors(self):
        self.assertEqual(ids(self.make(list_filter=('nope',))), ['admin.E116'])
        self.assertEqual(ids(self.make(ordering=('nope',))), ['admin.E033'])
        self.assertEqual(ids(self.make(list_per_page='x')), ['admin.E118'])

    def test_fields_and_fieldsets_conflict(self):
        ma = self.make(fields=('username',), fieldsets=((None, {'fields': ('username',)}),))
        self.assertEqual(ids(ma), ['admin.E005'])

    def test_checks_class(self):
        self.assertIs(ModelAdmin.checks_class, ModelAdminChecks)


class FilterTests(SimpleTestCase):
    def test_simple_list_filter_requires_attrs(self):
        class F(SimpleListFilter):
            pass
        with self.assertRaises(ImproperlyConfigured):
            F(None, {}, User, ModelAdmin(User, AdminSite()))

    def test_simple_list_filter_works(self):
        class F(SimpleListFilter):
            title = 'T'
            parameter_name = 'p'

            def lookups(self, request, model_admin):
                return [('1', 'One')]

            def queryset(self, request, queryset):
                return queryset
        f = F(None, {'p': ['1']}, User, ModelAdmin(User, AdminSite()))
        self.assertTrue(f.has_output())
        self.assertEqual(f.value(), ['1'])
        self.assertEqual(f.used_parameters, {'p': ['1']})
        self.assertEqual(f.expected_parameters(), ['p'])
