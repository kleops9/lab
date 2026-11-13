import datetime
import decimal

from django.core.exceptions import FieldError, ValidationError
from django.db import connection, models
from django.db.models import Count, F, Q
from django.db.models.sql import Query
from django.db.models.sql.constants import INNER, LOUTER
from django.db.models.sql.where import AND, OR
from django.test import TestCase

from .models import Author, Book


class FieldTests(TestCase):
    def test_charfield_to_python_and_validation(self):
        f = models.CharField(max_length=3)
        self.assertEqual(f.to_python(12), '12')
        self.assertIsNone(f.to_python(None))
        with self.assertRaises(ValidationError):
            f.clean('abcd', None)
        with self.assertRaises(ValidationError) as cm:
            f.clean(None, None)
        self.assertEqual(cm.exception.code, 'null')

    def test_integerfield_to_python(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python('5'), 5)
        with self.assertRaises(ValidationError) as cm:
            f.to_python('x')
        self.assertEqual(cm.exception.code, 'invalid')

    def test_booleanfield_to_python(self):
        f = models.BooleanField()
        self.assertIs(f.to_python('t'), True)
        self.assertIs(f.to_python('0'), False)
        with self.assertRaises(ValidationError):
            f.to_python('maybe')

    def test_decimal_and_date_to_python(self):
        self.assertEqual(
            models.DecimalField(max_digits=5, decimal_places=2).to_python('1.5'),
            decimal.Decimal('1.5'))
        self.assertEqual(models.DateField().to_python('2020-01-02'), datetime.date(2020, 1, 2))
        with self.assertRaises(ValidationError):
            models.DateField().to_python('2020-13-45')

    def test_field_creation_counter_orders_fields(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertLess(a, b)
        self.assertNotEqual(a, b)

    def test_get_internal_type_and_db_type(self):
        self.assertEqual(models.CharField(max_length=3).get_internal_type(), 'CharField')
        self.assertEqual(models.AutoField(primary_key=True).get_internal_type(), 'AutoField')
        self.assertEqual(models.IntegerField().db_type(connection), 'integer')

    def test_choices_and_flatchoices(self):
        f = models.CharField(max_length=1, choices=[('a', 'A'), ('G', [('b', 'B')])])
        self.assertEqual(f.flatchoices, [('a', 'A'), ('b', 'B')])
        with self.assertRaises(ValidationError) as cm:
            f.validate('z', None)
        self.assertEqual(cm.exception.code, 'invalid_choice')

    def test_default_and_has_default(self):
        self.assertFalse(models.IntegerField().has_default())
        self.assertEqual(models.IntegerField(default=3).get_default(), 3)
        self.assertEqual(models.IntegerField(default=lambda: 4).get_default(), 4)
        self.assertEqual(models.CharField(max_length=1).get_default(), '')
        self.assertIsNone(models.CharField(max_length=1, null=True).get_default())

    def test_deconstruct(self):
        name, path, args, kwargs = models.CharField(max_length=3, null=True).deconstruct()
        self.assertEqual(path, 'django.db.models.CharField')
        self.assertEqual(kwargs, {'max_length': 3, 'null': True})

    def test_field_meta_attributes(self):
        f = Book._meta.get_field('author')
        self.assertEqual(f.attname, 'author_id')
        self.assertEqual(f.column, 'author_id')
        self.assertTrue(f.many_to_one)
        self.assertIs(f.remote_field.model, Author)
        rel = Author._meta.get_field('books')
        self.assertTrue(rel.one_to_many)
        self.assertEqual(rel.get_accessor_name(), 'books')
        self.assertIs(rel.field, f)

    def test_fk_to_python_and_db_type(self):
        f = Book._meta.get_field('author')
        self.assertEqual(f.to_python('3'), 3)
        self.assertEqual(f.db_type(connection), 'integer')

    def test_check_charfield_without_max_length(self):
        errors = models.CharField()._check_max_length_attribute()
        self.assertEqual([e.id for e in errors], ['fields.E120'])

    def test_pk_flags(self):
        self.assertTrue(Author._meta.pk.primary_key)
        self.assertTrue(Author._meta.pk.unique)

    def test_filefield_deconstruct(self):
        f = models.FileField(upload_to='x')
        self.assertEqual(f.get_internal_type(), 'FileField')
        self.assertEqual(f.deconstruct()[3], {'upload_to': 'x'})

    def test_slug_and_email_validators(self):
        with self.assertRaises(ValidationError):
            models.SlugField().run_validators('bad slug')
        with self.assertRaises(ValidationError):
            models.EmailField().run_validators('nope')
        self.assertEqual(models.SlugField().max_length, 50)


class QueryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name='a1', age=10)
        cls.a2 = Author.objects.create(name='a2', age=None)
        Book.objects.create(title='b1', author=cls.a1)
        Book.objects.create(title='b2', author=cls.a1)

    def test_sql_shape(self):
        sql = str(Author.objects.filter(name='x').values('name').query)
        self.assertEqual(
            sql,
            'SELECT "test_characterization_db_author"."name" FROM '
            '"test_characterization_db_author" WHERE '
            '"test_characterization_db_author"."name" = x')

    def test_query_clone_independent(self):
        q = Query(Author)
        q2 = q.clone()
        q2.add_q(Q(name='x'))
        self.assertEqual(len(q.where.children), 0)
        self.assertEqual(len(q2.where.children), 1)

    def test_where_connector_and_negation(self):
        q = Query(Author)
        q.add_q(Q(name='x') | Q(age=1))
        self.assertEqual(q.where.children[0].connector, OR)
        self.assertEqual(q.where.connector, AND)
        q = Query(Author)
        q.add_q(~Q(name='x'))
        self.assertTrue(q.where.children[0].negated)

    def test_join_types(self):
        q = Author.objects.filter(books__title='b1').query
        self.assertEqual([j.join_type for j in q.alias_map.values()], [None, INNER])
        q = Author.objects.filter(Q(books__title='b1') | Q(name='a2')).query
        self.assertEqual([j.join_type for j in q.alias_map.values()], [None, LOUTER])

    def test_filter_results(self):
        self.assertEqual(Author.objects.filter(books__title='b1').count(), 1)
        self.assertEqual(list(Author.objects.filter(age__isnull=True)), [self.a2])
        self.assertEqual(Author.objects.exclude(books__title='b1').get(), self.a2)

    def test_annotate_group_by_and_aggregate(self):
        qs = Author.objects.annotate(n=Count('books')).order_by('name')
        self.assertEqual([a.n for a in qs], [2, 0])
        self.assertEqual(Book.objects.aggregate(c=Count('id')), {'c': 2})

    def test_unknown_field_raises(self):
        with self.assertRaises(FieldError):
            Author.objects.filter(nope=1)
        with self.assertRaises(FieldError):
            Author.objects.filter(name__nope=1)

    def test_get_count_and_has_results(self):
        q = Author.objects.all().query
        self.assertEqual(q.get_count('default'), 2)
        self.assertTrue(q.has_results('default'))

    def test_ordering_and_limits(self):
        q = Author.objects.order_by('-name')[1:2].query
        self.assertEqual((q.low_mark, q.high_mark), (1, 2))
        self.assertEqual(q.order_by, ('-name',))
        self.assertEqual(list(Author.objects.order_by('-name')[1:2]), [self.a1])

    def test_update_and_delete(self):
        self.assertEqual(Author.objects.filter(name='a1').update(age=F('age') + 1), 1)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.age, 11)
        self.assertEqual(Book.objects.filter(author=self.a1).delete()[0], 2)

    def test_names_to_path(self):
        q = Query(Book)
        path, final, targets, rest = q.names_to_path(['author', 'name'], Book._meta)
        self.assertEqual(final, Author._meta.get_field('name'))
        self.assertEqual(len(path), 1)
        self.assertEqual(rest, [])

    def test_select_related_and_distinct(self):
        q = Book.objects.select_related('author').query
        self.assertEqual(q.select_related, {'author': {}})
        self.assertTrue(Book.objects.distinct().query.distinct)
