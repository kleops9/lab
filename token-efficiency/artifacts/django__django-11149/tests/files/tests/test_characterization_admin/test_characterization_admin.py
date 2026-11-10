from django.contrib import admin
from django.contrib.admin import utils
from django.contrib.admin.sites import AlreadyRegistered, NotRegistered
from django.contrib.auth.models import Permission, User
from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, SimpleTestCase, TestCase

from .models import Author, Book


class UtilsTests(SimpleTestCase):
    def test_quote_unquote_roundtrip(self):
        self.assertEqual(utils.quote('a/b_c'), 'a_2Fb_5Fc')
        self.assertEqual(utils.unquote('a_2Fb_5Fc'), 'a/b_c')
        self.assertEqual(utils.quote(5), 5)  # non-strings pass through

    def test_flatten(self):
        self.assertEqual(utils.flatten([1, [2, 3], (4, 5)]), [1, 2, 3, 4, 5])
        self.assertEqual(
            utils.flatten_fieldsets([(None, {'fields': ['a', ('b', 'c')]})]),
            ['a', 'b', 'c'],
        )

    def test_display_for_value(self):
        self.assertEqual(utils.display_for_value(None, 'E'), 'E')
        self.assertEqual(utils.display_for_value(True, ''), 'True')
        self.assertEqual(utils.display_for_value([1, 2], ''), '1, 2')
        self.assertEqual(utils.display_for_value('', 'E'), '')
        self.assertEqual(utils.display_for_value(3, ''), '3')

    def test_display_for_field_boolean_and_choices(self):
        from django.db import models
        self.assertIn('yes.svg', utils.display_for_field(True, models.BooleanField(), '-'))
        f = models.CharField(choices=[('a', 'Alpha')])
        self.assertEqual(utils.display_for_field('a', f, '-'), 'Alpha')
        self.assertEqual(utils.display_for_field(None, f, '-'), '-')

    def test_label_for_field(self):
        self.assertEqual(utils.label_for_field('name', Author), 'full name')
        self.assertEqual(utils.label_for_field('shout', Author), 'Loud')
        self.assertEqual(utils.label_for_field('__str__', Author), 'author')
        with self.assertRaises(AttributeError):
            utils.label_for_field('nope', Author)

    def test_lookup_needs_distinct(self):
        opts = Author._meta
        self.assertTrue(utils.lookup_needs_distinct(opts, 'books__title'))
        self.assertFalse(utils.lookup_needs_distinct(opts, 'name__icontains'))

    def test_model_format_dict_and_ngettext(self):
        self.assertEqual(utils.model_format_dict(Author)['verbose_name'], 'author')
        self.assertEqual(utils.model_format_dict(Author)['verbose_name_plural'], 'authors')
        self.assertEqual(utils.model_ngettext(Author, 1), 'author')
        self.assertEqual(utils.model_ngettext(Author, 2), 'authors')

    def test_help_text_for_field(self):
        self.assertEqual(utils.help_text_for_field('name', Author), '')
        self.assertEqual(utils.help_text_for_field('nope', Author), '')

    def test_prepare_lookup_value(self):
        self.assertEqual(utils.prepare_lookup_value('a__in', 'x,y'), ['x', 'y'])
        self.assertIs(utils.prepare_lookup_value('a__isnull', 'False'), False)
        self.assertEqual(utils.prepare_lookup_value('a', 'x,y'), 'x,y')


class SiteTests(SimpleTestCase):
    def test_register_unregister(self):
        site = admin.AdminSite(name='t')
        site.register(Author)
        self.assertTrue(site.is_registered(Author))
        self.assertIs(type(site._registry[Author]), admin.ModelAdmin)
        with self.assertRaises(AlreadyRegistered):
            site.register(Author)
        site.unregister(Author)
        with self.assertRaises(NotRegistered):
            site.unregister(Author)

    def test_register_iterable_and_options(self):
        site = admin.AdminSite()
        site.register([Author, Book], list_display=('pk',))
        self.assertEqual(site._registry[Book].list_display, ('pk',))
        self.assertEqual(site._registry[Author].list_display, ('pk',))

    def test_register_abstract_fails(self):
        from django.db import models

        class Abs(models.Model):
            class Meta:
                abstract = True
                app_label = 'test_characterization_admin'
        with self.assertRaises(ImproperlyConfigured):
            admin.AdminSite().register(Abs)

    def test_actions_and_defaults(self):
        site = admin.AdminSite()
        self.assertEqual([name for name, _ in site.actions], ['delete_selected'])
        site.disable_action('delete_selected')
        self.assertEqual(list(site.actions), [])
        self.assertEqual(admin.AdminSite(name='foo').name, 'foo')
        self.assertEqual(admin.site.name, 'admin')

    def test_each_context(self):
        site = admin.AdminSite()
        req = RequestFactory().get('/')
        req.user = User(username='u')
        ctx = site.each_context(req)
        self.assertEqual(ctx['site_title'], 'Django site admin')
        self.assertEqual(ctx['site_header'], 'Django administration')
        self.assertFalse(ctx['has_permission'])


class ModelAdminTests(SimpleTestCase):
    def test_default_form_fields(self):
        ma = admin.ModelAdmin(Author, admin.AdminSite())
        self.assertEqual(list(ma.get_form(None).base_fields), ['name', 'books'])
        self.assertEqual(ma.get_fields(None), ['name', 'books'])
        self.assertEqual(ma.get_list_display(None), ('__str__',))

    def test_exclude(self):
        class MA(admin.ModelAdmin):
            exclude = ['books']
        self.assertEqual(MA(Author, admin.AdminSite()).get_fields(None), ['name'])

    def test_get_action_choices(self):
        ma = admin.ModelAdmin(Author, admin.AdminSite())
        req = RequestFactory().get('/')
        req.user = User(is_superuser=True, is_active=True)
        self.assertEqual(ma.get_action_choices(req)[0], ('', '---------'))


class PermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username='staff', is_staff=True)

    def request(self, user=None):
        r = RequestFactory().get('/')
        r.user = user or User.objects.get(pk=self.user.pk)
        return r

    def grant(self, *codenames):
        self.user.user_permissions.add(*Permission.objects.filter(codename__in=codenames))

    def test_model_admin_permissions(self):
        ma = admin.ModelAdmin(Author, admin.AdminSite())
        self.assertFalse(ma.has_view_permission(self.request()))
        self.grant('view_author')
        req = self.request()
        self.assertTrue(ma.has_view_permission(req))
        self.assertFalse(ma.has_change_permission(req))
        self.grant('change_author')
        req = self.request()
        self.assertTrue(ma.has_change_permission(req))
        self.assertFalse(ma.has_add_permission(req))

    def test_change_implies_view(self):
        self.grant('change_author')
        ma = admin.ModelAdmin(Author, admin.AdminSite())
        self.assertTrue(ma.has_view_permission(self.request()))

    def test_m2m_inline_permissions(self):
        class I(admin.TabularInline):
            model = Author.books.through
        i = I(Author, admin.AdminSite())
        self.assertFalse(i.has_view_permission(self.request()))
        self.assertFalse(i.has_change_permission(self.request()))
        self.grant('view_book')
        req = self.request()
        self.assertTrue(i.has_view_permission(req))
        # Current behaviour: view permission alone also grants add, change
        # and delete on an auto-created through model inline.
        self.assertTrue(i.has_change_permission(req))
        self.assertTrue(i.has_add_permission(req, None))
        self.assertTrue(i.has_delete_permission(req))

    def test_superuser_has_all(self):
        su = User.objects.create(username='su', is_staff=True, is_superuser=True)
        ma = admin.ModelAdmin(Book, admin.AdminSite())
        req = self.request(su)
        self.assertTrue(all([
            ma.has_add_permission(req), ma.has_change_permission(req),
            ma.has_delete_permission(req), ma.has_view_permission(req),
        ]))

    def test_nested_objects(self):
        a = Author.objects.create(name='x')
        b = Book.objects.create(title='t')
        a.books.add(b)
        n = utils.NestedObjects(using='default')
        n.collect([b])
        self.assertEqual(n.model_objs[Book], {b})
