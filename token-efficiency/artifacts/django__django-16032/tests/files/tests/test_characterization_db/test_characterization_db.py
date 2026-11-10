from django.core.exceptions import FieldDoesNotExist, FieldError, ValidationError
from django.db import connection, models
from django.db.models import Count, F, Q
from django.db.models.sql import Query
from django.db.models.sql.constants import INNER, LOUTER
from django.db.models.sql.where import AND, OR, WhereNode
from django.test import SimpleTestCase, TestCase

from .models import Author, Book


class FieldTests(SimpleTestCase):
    def test_char_field_to_python_and_defaults(self):
        f = models.CharField(max_length=5)
        self.assertEqual(f.to_python(12), "12")
        self.assertIsNone(f.to_python(None))
        self.assertEqual(f.get_internal_type(), "CharField")
        self.assertFalse(f.null)
        self.assertTrue(f.editable)

    def test_integer_field_to_python(self):
        f = models.IntegerField()
        self.assertEqual(f.to_python("5"), 5)
        with self.assertRaises(ValidationError) as cm:
            f.to_python("x")
        self.assertEqual(cm.exception.code, "invalid")

    def test_clean_blank_and_null(self):
        with self.assertRaises(ValidationError) as cm:
            models.IntegerField().clean(None, None)
        self.assertEqual(cm.exception.code, "null")
        with self.assertRaises(ValidationError) as cm:
            models.CharField(max_length=3).clean("", None)
        self.assertEqual(cm.exception.code, "blank")
        # null=True alone does not allow None; blank=True is also needed.
        with self.assertRaises(ValidationError):
            models.IntegerField(null=True).clean(None, None)
        self.assertIsNone(models.IntegerField(null=True, blank=True).clean(None, None))

    def test_max_length_validator(self):
        with self.assertRaises(ValidationError) as cm:
            models.CharField(max_length=2).clean("abc", None)
        self.assertEqual(cm.exception.error_list[0].code, "max_length")

    def test_choices_and_flatchoices(self):
        f = models.CharField(max_length=1, choices=[("a", "A"), ("b", "B")])
        self.assertEqual(f.flatchoices, [("a", "A"), ("b", "B")])
        with self.assertRaises(ValidationError) as cm:
            f.validate("z", None)
        self.assertEqual(cm.exception.code, "invalid_choice")
        self.assertEqual(f.get_choices(include_blank=True)[0], ("", "---------"))

    def test_boolean_to_python(self):
        f = models.BooleanField()
        self.assertIs(f.to_python("t"), True)
        self.assertIs(f.to_python("0"), False)
        with self.assertRaises(ValidationError):
            f.to_python("maybe")

    def test_decimal_field(self):
        f = models.DecimalField(max_digits=4, decimal_places=2)
        self.assertEqual(str(f.to_python("1.5")), "1.5")

    def test_deconstruct(self):
        f = models.CharField(max_length=7, null=True)
        name, path, args, kwargs = f.deconstruct()
        self.assertEqual(path, "django.db.models.CharField")
        self.assertEqual(args, [])
        self.assertEqual(kwargs, {"max_length": 7, "null": True})

    def test_creation_counter_ordering_and_equality(self):
        a, b = models.IntegerField(), models.IntegerField()
        self.assertTrue(a < b)
        self.assertNotEqual(a, b)
        self.assertEqual(len({a, b}), 2)

    def test_meta_field_access(self):
        meta = Author._meta
        self.assertEqual([f.name for f in meta.fields], ["id", "name", "age"])
        self.assertEqual(meta.get_field("name").column, "name")
        with self.assertRaises(FieldDoesNotExist):
            meta.get_field("nope")

    def test_foreign_key_attributes(self):
        fk = Book._meta.get_field("author")
        self.assertEqual(fk.attname, "author_id")
        self.assertEqual(fk.related_model, Author)
        self.assertEqual(fk.remote_field.related_name, "books")
        self.assertEqual(Author._meta.get_field("books").related_model, Book)

    def test_field_lookups_registered(self):
        f = models.IntegerField()
        for name in ("exact", "gt", "in", "isnull", "range"):
            self.assertIsNotNone(f.get_lookup(name))
        self.assertIsNone(f.get_lookup("bogus"))
        self.assertIsNotNone(models.DateField().get_transform("year"))

    def test_get_default(self):
        self.assertEqual(Book._meta.get_field("pages").get_default(), 100)
        self.assertIsNone(Author._meta.get_field("age").get_default())
        self.assertEqual(Author._meta.get_field("name").get_default(), "")


class WhereNodeTests(SimpleTestCase):
    def test_empty_where_is_falsy(self):
        w = WhereNode()
        self.assertFalse(w)
        self.assertEqual(w.connector, AND)

    def test_or_q_builds_or_node(self):
        q = Query(Author)
        q.add_q(Q(name="a") | Q(age=1))
        self.assertEqual(q.where.children[0].connector, OR)
        self.assertEqual(len(q.where.children[0].children), 2)


class QueryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a1 = Author.objects.create(name="a1", age=30)
        cls.a2 = Author.objects.create(name="a2", age=None)
        Book.objects.create(title="b1", author=cls.a1, pages=10)
        Book.objects.create(title="b2", author=cls.a1, pages=20)

    def compile(self, qs):
        return qs.query.get_compiler("default").as_sql()

    def test_query_defaults(self):
        q = Query(Author)
        self.assertEqual(q.model, Author)
        self.assertFalse(q.distinct)
        self.assertEqual(q.order_by, ())
        self.assertEqual(q.low_mark, 0)
        self.assertIsNone(q.high_mark)
        self.assertEqual(q.alias_map, {})

    def test_simple_sql(self):
        sql, params = self.compile(Author.objects.filter(name="x"))
        self.assertIn('FROM "test_characterization_db_author"', sql)
        self.assertIn('WHERE "test_characterization_db_author"."name" = %s', sql)
        self.assertEqual(params, ("x",))

    def test_clone_independent(self):
        q = Author.objects.all().query
        c = q.clone()
        c.add_q(Q(name="x"))
        self.assertFalse(q.where)
        self.assertTrue(c.where)

    def test_slicing_marks(self):
        q = Author.objects.all()[1:3].query
        self.assertEqual((q.low_mark, q.high_mark), (1, 3))
        self.assertTrue(q.is_sliced)
        q.clear_limits()
        self.assertFalse(q.is_sliced)

    def test_join_types(self):
        q = Book.objects.filter(author__name="a1").query
        self.assertEqual(list(q.alias_map.values())[-1].join_type, INNER)
        q = Author.objects.filter(Q(books__title="b1") | Q(name="a2")).query
        self.assertEqual(list(q.alias_map.values())[-1].join_type, LOUTER)

    def test_isnull_and_or_results(self):
        self.assertEqual(Author.objects.filter(age__isnull=True).get(), self.a2)
        qs = Author.objects.filter(Q(name="a1") | Q(name="a2"))
        self.assertEqual(qs.count(), 2)

    def test_unknown_field_error(self):
        with self.assertRaises(FieldError) as cm:
            list(Author.objects.filter(bogus=1))
        self.assertIn("Cannot resolve keyword 'bogus'", str(cm.exception))

    def test_unknown_lookup_error(self):
        with self.assertRaises(FieldError):
            list(Author.objects.filter(name__bogus=1))

    def test_get_count_and_exists(self):
        q = Author.objects.all().query
        self.assertEqual(q.get_count(using="default"), 2)
        self.assertTrue(q.has_results(using="default"))
        self.assertFalse(Author.objects.none().exists())

    def test_annotation_and_group_by(self):
        qs = Author.objects.annotate(n=Count("books")).order_by("name")
        self.assertEqual([(a.name, a.n) for a in qs], [("a1", 2), ("a2", 0)])
        self.assertIn("GROUP BY", self.compile(qs)[0])

    def test_f_expression_update(self):
        Book.objects.update(pages=F("pages") + 1)
        self.assertEqual(
            sorted(Book.objects.values_list("pages", flat=True)), [11, 21]
        )

    def test_order_by_and_reverse(self):
        qs = Author.objects.order_by("-name")
        self.assertEqual([a.name for a in qs], ["a2", "a1"])
        self.assertEqual([a.name for a in qs.reverse()], ["a1", "a2"])
        self.assertIn(
            'ORDER BY "test_characterization_db_author"."name" DESC',
            self.compile(qs)[0],
        )

    def test_values_select_related(self):
        self.assertEqual(
            list(Book.objects.order_by("title").values_list("title", "author__name")),
            [("b1", "a1"), ("b2", "a1")],
        )
        with self.assertNumQueries(1):
            [b.author.name for b in Book.objects.select_related("author")]

    def test_delete_and_update(self):
        self.assertEqual(Book.objects.filter(pages=10).delete()[0], 1)
        self.assertEqual(Author.objects.filter(name="a1").update(age=5), 1)

    def test_combinators(self):
        qs = Author.objects.filter(name="a1").union(Author.objects.filter(name="a2"))
        self.assertEqual(len(qs), 2)
        self.assertIn("UNION", self.compile(qs)[0])

    def test_distinct_sql(self):
        sql = self.compile(Author.objects.distinct())[0]
        self.assertTrue(sql.startswith("SELECT DISTINCT"))
