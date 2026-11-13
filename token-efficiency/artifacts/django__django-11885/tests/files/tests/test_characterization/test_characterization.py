from django.contrib import admin
from django.contrib.admin import utils
from django.contrib.admin.sites import AlreadyRegistered, NotRegistered
from django.core.exceptions import FieldDoesNotExist, FieldError, ValidationError
from django.db.models import Count, F, Q, Sum
from django.db.models.deletion import Collector
from django.test import TestCase

from .models import Author, Book


class QuerySetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='Ann', age=30)
        cls.a2 = Author.objects.create(name='Bob', age=40)
        Book.objects.create(title='X', author=cls.a1)
        Book.objects.create(title='Y', author=cls.a1)

    def test_filter_exclude_get(self):
        self.assertEqual(Author.objects.filter(age__gt=35).get(), self.a2)
        self.assertEqual(list(Author.objects.exclude(name='Ann')), [self.a2])
        with self.assertRaises(Author.DoesNotExist):
            Author.objects.get(name='Zed')
        with self.assertRaises(Author.MultipleObjectsReturned):
            Author.objects.get(age__gt=0)

    def test_q_combinations(self):
        qs = Author.objects.filter(Q(name='Ann') | Q(age=40)).order_by('name')
        self.assertEqual([a.name for a in qs], ['Ann', 'Bob'])
        self.assertEqual(Author.objects.filter(~Q(name='Ann')).count(), 1)
        self.assertEqual(str(Q(a=1) & Q(b=2)), "(AND: ('a', 1), ('b', 2))")

    def test_aggregate_annotate(self):
        self.assertEqual(Author.objects.aggregate(s=Sum('age')), {'s': 70})
        counts = dict(Author.objects.annotate(n=Count('books')).values_list('name', 'n'))
        self.assertEqual(counts, {'Ann': 2, 'Bob': 0})

    def test_f_update_and_values(self):
        self.assertEqual(Author.objects.update(age=F('age') + 1), 2)
        self.assertEqual(sorted(Author.objects.values_list('age', flat=True)), [31, 41])
        self.assertEqual(Author.objects.order_by('-age').values('name')[0], {'name': 'Bob'})

    def test_related_manager_and_lookup(self):
        self.assertEqual(self.a1.books.count(), 2)
        self.assertEqual(Book.objects.filter(author__name='Ann').count(), 2)

    def test_get_or_create_and_bulk_create(self):
        self.assertTrue(Author.objects.get_or_create(name='Cy')[1])
        self.assertFalse(Author.objects.get_or_create(name='Cy')[1])
        Author.objects.bulk_create([Author(name='D'), Author(name='E')])
        self.assertEqual(Author.objects.count(), 5)

    def test_slicing_and_none(self):
        self.assertEqual(Author.objects.order_by('name')[1:].get(), self.a2)
        self.assertEqual(list(Author.objects.none()), [])
        with self.assertRaises(AssertionError):
            Author.objects.all()[1:].filter(name='x')

    def test_invalid_field_raises(self):
        with self.assertRaises(FieldError):
            list(Author.objects.filter(nope=1))


class DeletionTests(TestCase):
    def test_cascade_delete_counts(self):
        a = Author.objects.create(name='Ann')
        Book.objects.create(title='X', author=a)
        Book.objects.create(title='Y', author=a)
        total, per_model = a.delete()
        self.assertEqual(total, 3)
        self.assertEqual(per_model, {
            'test_characterization.Author': 1,
            'test_characterization.Book': 2,
        })

    def test_collector_collects_instances(self):
        a = Author.objects.create(name='Ann')
        b = Book.objects.create(title='X', author=a)
        c = Collector(using='default')
        c.collect([a])
        self.assertIn(a, c.data[Author])
        self.assertIn(b, {o for s in c.data.values() for o in s} | set(
            o for qs in c.fast_deletes for o in qs))
        self.assertEqual(c.delete()[0], 2)

    def test_queryset_delete_empty(self):
        self.assertEqual(Author.objects.filter(name='none').delete(), (0, {}))


class ModelMetaTests(TestCase):
    def test_meta_and_fields(self):
        opts = Author._meta
        self.assertEqual(opts.label, 'test_characterization.Author')
        self.assertEqual([f.name for f in opts.concrete_fields], ['id', 'name', 'age'])
        self.assertEqual(opts.get_field('name').max_length, 50)
        self.assertEqual(opts.pk.name, 'id')
        self.assertIs(Book._meta.get_field('author').remote_field.model, Author)

    def test_unknown_field(self):
        with self.assertRaises(FieldDoesNotExist):
            Author._meta.get_field('zzz')

    def test_instance_behaviour(self):
        a = Author(name='Q')
        self.assertIsNone(a.pk)
        self.assertEqual(str(a), 'Author object (None)')
        self.assertEqual(a.age, 0)
        a.save()
        self.assertEqual(Author(pk=a.pk), a)
        self.assertNotEqual(Author(pk=a.pk), Book(pk=a.pk))
        a.name = 'R'
        a.refresh_from_db()
        self.assertEqual(a.name, 'Q')

    def test_validation(self):
        with self.assertRaises(ValidationError) as cm:
            Author(name='x' * 51).full_clean()
        self.assertIn('name', cm.exception.error_dict)


class AdminUtilsTests(TestCase):
    def test_quote_unquote_roundtrip(self):
        s = 'a_b/c:d"e'
        self.assertEqual(utils.unquote(utils.quote(s)), s)
        self.assertEqual(utils.quote('a_b'), 'a_5Fb')

    def test_label_for_field(self):
        self.assertEqual(utils.label_for_field('name', Author), 'name')
        with self.assertRaises(AttributeError):
            utils.label_for_field('zzz', Author)

    def test_flatten(self):
        self.assertEqual(utils.flatten([1, [2, (3, 4)]]), [1, 2, (3, 4)])  # tuples are not flattened
        self.assertEqual(
            utils.flatten_fieldsets([(None, {'fields': ('a', ('b', 'c'))})]),
            ['a', 'b', 'c'])

    def test_lookup_needs_distinct(self):
        self.assertTrue(utils.lookup_needs_distinct(Author._meta, 'books__title'))
        self.assertFalse(utils.lookup_needs_distinct(Book._meta, 'author__name'))

    def test_nested_objects(self):
        a = Author.objects.create(name='Ann')
        Book.objects.create(title='X', author=a)
        n = utils.NestedObjects(using='default')
        n.collect([a])
        self.assertEqual(n.nested(lambda o: type(o).__name__), ['Author', ['Book']])


class AdminSiteTests(TestCase):
    def test_register_unregister(self):
        site = admin.AdminSite(name='tc')
        site.register(Author)
        self.assertTrue(site.is_registered(Author))
        self.assertIsInstance(site._registry[Author], admin.ModelAdmin)
        with self.assertRaises(AlreadyRegistered):
            site.register(Author)
        site.unregister(Author)
        self.assertFalse(site.is_registered(Author))
        with self.assertRaises(NotRegistered):
            site.unregister(Author)

    def test_register_decorator_and_options(self):
        site = admin.AdminSite(name='tc2')

        @admin.register(Book, site=site)
        class BookAdmin(admin.ModelAdmin):
            list_display = ('title',)

        self.assertIsInstance(site._registry[Book], BookAdmin)
        self.assertEqual(site._registry[Book].get_list_display(None), ('title',))

    def test_modeladmin_defaults(self):
        ma = admin.ModelAdmin(Author, admin.AdminSite(name='tc3'))
        self.assertEqual(ma.list_display, ('__str__',))
        self.assertEqual(ma.list_per_page, 100)
        self.assertEqual(ma.get_fields(None), ['name', 'age'])
        self.assertEqual(ma.get_search_fields(None), ())
