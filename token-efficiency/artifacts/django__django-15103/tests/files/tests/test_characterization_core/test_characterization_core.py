import datetime

from django.template import (
    Context, Engine, TemplateSyntaxError, Variable, VariableDoesNotExist,
)
from django.template.base import Template
from django.template.context import ContextPopException, RequestContext
from django.test import RequestFactory, SimpleTestCase
from django.utils.crypto import constant_time_compare, get_random_string
from django.utils.datastructures import (
    CaseInsensitiveMapping, ImmutableList, MultiValueDict, OrderedSet,
)
from django.utils.dateparse import parse_date, parse_datetime, parse_duration
from django.utils.deconstruct import deconstructible
from django.utils.encoding import force_bytes, force_str, iri_to_uri, smart_str
from django.utils.functional import cached_property, lazy
from django.utils.html import (
    conditional_escape, escape, format_html, strip_tags, urlize,
)
from django.utils.http import (
    base36_to_int, int_to_base36, url_has_allowed_host_and_scheme, urlencode,
)
from django.utils.itercompat import is_iterable
from django.utils.module_loading import import_string
from django.utils.safestring import SafeString, mark_safe
from django.utils.text import (
    Truncator, camel_case_to_spaces, capfirst, get_text_list,
    get_valid_filename, slugify, wrap,
)
from django.utils.timesince import timesince
from django.utils.tree import Node


@deconstructible
class DeconstructibleK:
    def __init__(self, a, b=2):
        pass


class TemplateTests(SimpleTestCase):
    def setUp(self):
        self.engine = Engine()

    def render(self, source, ctx=None):
        return self.engine.from_string(source).render(Context(ctx or {}))

    def test_variable_and_filters(self):
        self.assertEqual(self.render('{{ a|upper }}-{{ b.x }}', {'a': 'hi', 'b': {'x': 3}}), 'HI-3')

    def test_missing_variable_is_empty(self):
        self.assertEqual(self.render('[{{ nope }}]'), '[]')

    def test_autoescape(self):
        self.assertEqual(self.render('{{ a }}', {'a': '<b>'}), '&lt;b&gt;')
        self.assertEqual(self.render('{{ a|safe }}', {'a': '<b>'}), '<b>')
        self.assertEqual(self.render('{% autoescape off %}{{ a }}{% endautoescape %}', {'a': '<b>'}), '<b>')

    def test_for_loop_and_empty(self):
        self.assertEqual(self.render('{% for i in l %}{{ forloop.counter }}{{ i }}{% endfor %}', {'l': 'ab'}), '1a2b')
        self.assertEqual(self.render('{% for i in l %}x{% empty %}none{% endfor %}', {'l': []}), 'none')

    def test_if_elif_else(self):
        t = '{% if a > 1 %}big{% elif a == 1 %}one{% else %}small{% endif %}'
        self.assertEqual([self.render(t, {'a': n}) for n in (2, 1, 0)], ['big', 'one', 'small'])

    def test_unknown_tag_raises(self):
        with self.assertRaisesMessage(TemplateSyntaxError, "Invalid block tag on line 1: 'bogus'"):
            self.engine.from_string('{% bogus %}')

    def test_unclosed_tag_raises(self):
        with self.assertRaises(TemplateSyntaxError):
            self.engine.from_string('{% if x %}')

    def test_default_filters(self):
        self.assertEqual(self.render('{{ a|default:"d" }}|{{ n|length }}', {'a': '', 'n': [1, 2]}), 'd|2')

    def test_with_and_comment(self):
        self.assertEqual(self.render('{% with y=x %}{{ y }}{% endwith %}{# c #}', {'x': 5}), '5')

    def test_variable_resolve(self):
        self.assertEqual(Variable('a.b').resolve({'a': {'b': 1}}), 1)
        self.assertEqual(Variable('"lit"').resolve({}), 'lit')
        self.assertEqual(Variable('3').resolve({}), 3)
        with self.assertRaises(VariableDoesNotExist):
            Variable('a.b').resolve({})

    def test_callable_resolution(self):
        self.assertEqual(self.render('{{ f }}', {'f': lambda: 'called'}), 'called')

        def nocall():
            return 'x'
        nocall.do_not_call_in_templates = True
        self.assertTrue(self.render('{{ f }}', {'f': nocall}).startswith('&lt;function'))

    def test_context_push_pop_flatten(self):
        c = Context({'a': 1})
        c.push(a=2, b=3)
        self.assertEqual(c['a'], 2)
        self.assertEqual(c.flatten()['b'], 3)
        c.pop()
        self.assertEqual(c['a'], 1)
        self.assertNotIn('b', c)
        self.assertEqual(c.get('b', 'dflt'), 'dflt')
        with self.assertRaises(KeyError):
            c['b']

    def test_context_pop_too_far(self):
        with self.assertRaises(ContextPopException):
            Context().pop()

    def test_request_context(self):
        ctx = RequestContext(RequestFactory().get('/'), {'a': 1})
        self.assertEqual(ctx['a'], 1)

    def test_engine_string_if_invalid(self):
        e = Engine(string_if_invalid='INVALID')
        self.assertEqual(e.from_string('{{ x }}').render(Context()), 'INVALID')

    def test_template_class(self):
        self.assertEqual(Template('{{ a }}', engine=self.engine).render(Context({'a': 1})), '1')

    def test_include_and_extends_with_locmem(self):
        e = Engine(loaders=[('django.template.loaders.locmem.Loader', {
            'base': '[{% block b %}base{% endblock %}]',
            'child': '{% extends "base" %}{% block b %}child{% endblock %}',
            'inc': 'i={{ v }}',
        })])
        self.assertEqual(e.get_template('child').render(Context()), '[child]')
        self.assertEqual(e.from_string('{% include "inc" with v=1 %}').render(Context()), 'i=1')


class TextHtmlTests(SimpleTestCase):
    def test_escape(self):
        self.assertEqual(escape('<a href="x">&\'</a>'), '&lt;a href=&quot;x&quot;&gt;&amp;&#x27;&lt;/a&gt;')

    def test_conditional_escape_safe(self):
        self.assertEqual(conditional_escape(mark_safe('<b>')), '<b>')
        self.assertEqual(conditional_escape('<b>'), '&lt;b&gt;')

    def test_format_html(self):
        self.assertEqual(format_html('<i>{}</i>', '<x>'), '<i>&lt;x&gt;</i>')

    def test_strip_tags(self):
        self.assertEqual(strip_tags('<p>Hello <b>world</b></p>'), 'Hello world')

    def test_urlize(self):
        self.assertEqual(urlize('see http://a.com now'),
                         'see <a href="http://a.com">http://a.com</a> now')

    def test_safestring(self):
        s = mark_safe('x')
        self.assertIsInstance(s, SafeString)
        self.assertNotIsInstance(s + 'y', SafeString)
        self.assertIsInstance(s + mark_safe('y'), SafeString)
        self.assertIs(mark_safe(s), s)

    def test_slugify(self):
        self.assertEqual(slugify(' Héllo Wörld! '), 'hello-world')
        self.assertEqual(slugify('Héllo', allow_unicode=True), 'héllo')

    def test_truncator(self):
        self.assertEqual(Truncator('one two three four').words(2), 'one two…')
        self.assertEqual(Truncator('abcdefghij').chars(5), 'abcd…')
        self.assertEqual(Truncator('short').chars(10), 'short')

    def test_misc_text(self):
        self.assertEqual(capfirst('abc'), 'Abc')
        self.assertEqual(get_text_list(['a', 'b', 'c']), 'a, b or c')
        self.assertEqual(wrap('aaa bbb ccc', 7), 'aaa bbb\nccc')
        self.assertEqual(get_valid_filename('a b/c.txt'), 'a_bc.txt')
        self.assertEqual(camel_case_to_spaces('HelloWorldFoo'), 'hello world foo')


class HttpEncodingTests(SimpleTestCase):
    def test_urlencode(self):
        self.assertEqual(urlencode({'a': [1, 2], 'b': 'x y'}, doseq=True), 'a=1&a=2&b=x+y')

    def test_base36(self):
        self.assertEqual(int_to_base36(35), 'z')
        self.assertEqual(base36_to_int('10'), 36)
        with self.assertRaises(ValueError):
            base36_to_int('1' * 14)

    def test_allowed_host(self):
        f = url_has_allowed_host_and_scheme
        self.assertTrue(f('/path', allowed_hosts=None))
        self.assertTrue(f('http://a.com/x', allowed_hosts={'a.com'}))
        self.assertFalse(f('http://evil.com/x', allowed_hosts={'a.com'}))
        self.assertFalse(f('//evil.com', allowed_hosts={'a.com'}))
        self.assertFalse(f('javascript:alert(1)', allowed_hosts={'a.com'}))

    def test_encoding(self):
        self.assertEqual(force_bytes('é'), b'\xc3\xa9')
        self.assertEqual(force_str(b'\xc3\xa9'), 'é')
        self.assertEqual(iri_to_uri('/é?a=ü'), '/%C3%A9?a=%C3%BC')
        self.assertEqual(smart_str(None), 'None')


class DatastructureTests(SimpleTestCase):
    def test_multivaluedict(self):
        d = MultiValueDict({'a': [1, 2]})
        self.assertEqual(d['a'], 2)
        self.assertEqual(d.getlist('a'), [1, 2])
        self.assertEqual(d.getlist('z'), [])
        d.appendlist('z', 5)
        self.assertEqual(d['z'], 5)
        with self.assertRaises(KeyError):
            d['missing']

    def test_orderedset(self):
        s = OrderedSet([3, 1, 3, 2])
        self.assertEqual(list(s), [3, 1, 2])
        s.discard(1)
        self.assertEqual(len(s), 2)

    def test_immutable_list(self):
        with self.assertRaisesMessage(AttributeError, 'ImmutableList object is immutable.'):
            ImmutableList([1, 2]).append(3)

    def test_case_insensitive_mapping(self):
        m = CaseInsensitiveMapping({'Foo': 1})
        self.assertEqual(m['fOO'], 1)
        self.assertEqual(list(m), ['Foo'])


class FunctionalTests(SimpleTestCase):
    def test_cached_property(self):
        calls = []

        class A:
            @cached_property
            def x(self):
                calls.append(1)
                return 7
        a = A()
        self.assertEqual((a.x, a.x), (7, 7))
        self.assertEqual(len(calls), 1)

    def test_lazy(self):
        calls = []
        value = lazy(lambda: calls.append(1) or 'v', str)()
        self.assertEqual(calls, [])
        self.assertEqual(str(value), 'v')

    def test_deconstructible(self):
        path, args, kwargs = DeconstructibleK(1, b=3).deconstruct()
        self.assertTrue(path.endswith('.DeconstructibleK'))
        self.assertEqual((args, kwargs), ((1,), {'b': 3}))


class MiscUtilTests(SimpleTestCase):
    def test_dateparse(self):
        self.assertEqual(parse_date('2020-01-02'), datetime.date(2020, 1, 2))
        self.assertIsNone(parse_date('garbage'))
        with self.assertRaises(ValueError):
            parse_date('2020-13-45')
        self.assertEqual(parse_datetime('2020-01-02T03:04:05').hour, 3)
        self.assertEqual(parse_duration('1 02:03:04'), datetime.timedelta(days=1, hours=2, minutes=3, seconds=4))

    def test_timesince(self):
        now = datetime.datetime(2020, 1, 1)
        self.assertEqual(timesince(now - datetime.timedelta(days=2, hours=3), now), '2\xa0days, 3\xa0hours')
        self.assertEqual(timesince(now, now), '0\xa0minutes')

    def test_import_string(self):
        self.assertIs(import_string('django.utils.text.slugify'), slugify)
        with self.assertRaises(ImportError):
            import_string('nodots')

    def test_crypto(self):
        self.assertTrue(constant_time_compare('a', 'a'))
        self.assertFalse(constant_time_compare('a', 'b'))
        self.assertEqual(len(get_random_string(12)), 12)

    def test_is_iterable(self):
        self.assertTrue(is_iterable([]))
        self.assertFalse(is_iterable(1))

    def test_tree_node(self):
        n = Node(children=['a'], connector='AND')
        n.add('b', 'AND')
        self.assertEqual(len(n), 2)
        self.assertIn('b', n)
