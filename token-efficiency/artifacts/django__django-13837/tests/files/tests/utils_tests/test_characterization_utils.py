import datetime

from django.test import SimpleTestCase
from django.utils import text
from django.utils.baseconv import BaseConverter, base16, base64
from django.utils.crypto import constant_time_compare, get_random_string, pbkdf2
from django.utils.datastructures import (
    CaseInsensitiveMapping, ImmutableList, MultiValueDict,
    MultiValueDictKeyError, OrderedSet,
)
from django.utils.dateparse import (
    parse_date, parse_datetime, parse_duration, parse_time,
)
from django.utils.deprecation import RemovedInDjango40Warning
from django.utils.duration import duration_string
from django.utils.encoding import (
    DjangoUnicodeDecodeError, escape_uri_path, force_bytes, force_str,
    iri_to_uri, smart_str, uri_to_iri,
)
from django.utils.functional import cached_property, lazy, partition
from django.utils.html import (
    escape, escapejs, format_html, linebreaks, strip_tags, urlize,
)
from django.utils.http import (
    base36_to_int, int_to_base36, is_same_domain, urlencode,
    urlsafe_base64_decode, urlsafe_base64_encode,
)
from django.utils.safestring import SafeString, mark_safe
from django.utils.timesince import timesince
from django.utils.topological_sort import (
    CyclicDependencyError, stable_topological_sort, topological_sort_as_sets,
)
from django.utils.tree import Node


class TextTests(SimpleTestCase):
    def test_wrap(self):
        self.assertEqual(text.wrap('aaa bbb ccc', 7), 'aaa bbb\nccc')

    def test_truncate_chars_and_words(self):
        self.assertEqual(text.Truncator('Hello world').chars(8), 'Hello w…')
        self.assertEqual(text.Truncator('Hello world').chars(8, truncate='..'), 'Hello ..')
        self.assertEqual(text.Truncator('one two three').words(2), 'one two…')
        self.assertEqual(text.Truncator('short').chars(10), 'short')

    def test_truncate_html(self):
        self.assertEqual(
            text.Truncator('<p>one two three</p>').words(2, html=True),
            '<p>one two…</p>',
        )

    def test_slugify(self):
        self.assertEqual(text.slugify(' Héllo, World_1 '), 'hello-world_1')
        self.assertEqual(text.slugify('Héllo', allow_unicode=True), 'héllo')

    def test_camel_case_and_phone(self):
        self.assertEqual(text.camel_case_to_spaces('SomeHTTPThing'), 'some http thing')
        self.assertEqual(text.phone2numeric('1-800-FLOWERS'), '1-800-3569377')

    def test_get_valid_filename(self):
        self.assertEqual(text.get_valid_filename(' a b/c?.txt'), 'a_bc.txt')
        self.assertEqual(text.get_valid_filename('..'), '..')

    def test_normalize_newlines_and_unescape(self):
        self.assertEqual(text.normalize_newlines('a\r\nb\rc'), 'a\nb\nc')
        with self.assertWarns(RemovedInDjango40Warning):
            self.assertEqual(text.unescape_entities('&lt;a&gt; &amp;'), '<a> &')

    def test_smart_split_and_list(self):
        self.assertEqual(list(text.smart_split('a "b c" d')), ['a', '"b c"', 'd'])
        self.assertEqual(text.get_text_list(['a', 'b', 'c']), 'a, b or c')
        self.assertEqual(text.get_text_list(['a']), 'a')
        self.assertEqual(text.get_text_list([]), '')

    def test_compress_and_capfirst(self):
        self.assertEqual(text.capfirst('abc'), 'Abc')
        self.assertEqual(text.capfirst(''), '')
        self.assertEqual(text.compress_sequence(['a'] * 3).__class__.__name__, 'generator')


class HtmlTests(SimpleTestCase):
    def test_escape(self):
        self.assertEqual(escape('<a href="x">&\''), '&lt;a href=&quot;x&quot;&gt;&amp;&#x27;')
        self.assertIsInstance(escape('x'), SafeString)

    def test_escapejs(self):
        self.assertEqual(escapejs('<a>\n'), '\\u003Ca\\u003E\\u000A')

    def test_format_html(self):
        self.assertEqual(format_html('<b>{}</b>', '<i>'), '<b>&lt;i&gt;</b>')

    def test_strip_tags_linebreaks(self):
        self.assertEqual(strip_tags('<p>Hi <b>there</b></p>'), 'Hi there')
        self.assertEqual(linebreaks('a\n\nb\nc'), '<p>a</p>\n\n<p>b<br>c</p>')

    def test_urlize(self):
        self.assertEqual(
            urlize('see http://example.com.'),
            'see <a href="http://example.com">http://example.com</a>.',
        )


class SafeStringTests(SimpleTestCase):
    def test_mark_safe(self):
        s = mark_safe('<b>')
        self.assertIsInstance(s, SafeString)
        self.assertEqual(mark_safe(s), s)
        self.assertIs(mark_safe(s), s)
        self.assertNotIsInstance(s + 'x', SafeString)
        self.assertIsInstance(s + mark_safe('x'), SafeString)

    def test_mark_safe_decorator(self):
        @mark_safe
        def f():
            return '<b>'
        self.assertIsInstance(f(), SafeString)


class DatastructureTests(SimpleTestCase):
    def test_multivaluedict(self):
        d = MultiValueDict({'a': [1, 2], 'b': []})
        self.assertEqual(d['a'], 2)
        self.assertEqual(d.getlist('a'), [1, 2])
        self.assertEqual(d.get('b', 'dflt'), 'dflt')
        with self.assertRaises(MultiValueDictKeyError):
            d['missing']
        d.appendlist('c', 5)
        self.assertEqual(d.getlist('c'), [5])
        self.assertEqual(d.getlist('zz', ['x']), ['x'])

    def test_ordered_set(self):
        s = OrderedSet([3, 1, 3, 2])
        self.assertEqual(list(s), [3, 1, 2])
        s.discard(1)
        self.assertEqual(len(s), 2)
        self.assertNotIn(1, s)

    def test_immutable_list(self):
        l = ImmutableList([1, 2])
        with self.assertRaisesMessage(AttributeError, 'ImmutableList object is immutable.'):
            l.append(3)

    def test_case_insensitive_mapping(self):
        m = CaseInsensitiveMapping({'Content-Type': 'x'})
        self.assertEqual(m['content-type'], 'x')
        self.assertEqual(list(m), ['Content-Type'])


class DateParseTests(SimpleTestCase):
    def test_parse_date_time(self):
        self.assertEqual(parse_date('2020-02-03'), datetime.date(2020, 2, 3))
        self.assertIsNone(parse_date('bad'))
        with self.assertRaises(ValueError):
            parse_date('2020-13-45')
        self.assertEqual(parse_time('10:20:30.5'), datetime.time(10, 20, 30, 500000))

    def test_parse_datetime(self):
        dt = parse_datetime('2020-02-03T04:05:06+02:00')
        self.assertEqual(dt.utcoffset(), datetime.timedelta(hours=2))
        self.assertIsNone(parse_datetime('nope'))
        self.assertEqual(parse_datetime('2020-02-03 04:05').minute, 5)

    def test_parse_duration(self):
        self.assertEqual(parse_duration('1 02:03:04'), datetime.timedelta(days=1, hours=2, minutes=3, seconds=4))
        self.assertEqual(parse_duration('P1DT1H'), datetime.timedelta(days=1, hours=1))
        self.assertIsNone(parse_duration('x'))

    def test_duration_string(self):
        self.assertEqual(duration_string(datetime.timedelta(days=1, seconds=61)), '1 00:01:01')


class EncodingTests(SimpleTestCase):
    def test_force(self):
        self.assertEqual(force_str(b'a'), 'a')
        self.assertEqual(force_bytes('é'), b'\xc3\xa9')
        self.assertEqual(smart_str(1), '1')
        self.assertEqual(force_str(None, strings_only=True), None)
        with self.assertRaises(DjangoUnicodeDecodeError):
            force_str(b'\xff')

    def test_uri(self):
        self.assertEqual(iri_to_uri('/é?a=ü'), '/%C3%A9?a=%C3%BC')
        self.assertEqual(uri_to_iri('/%C3%A9'), '/é')
        self.assertEqual(escape_uri_path('/a b'), '/a%20b')


class HttpTests(SimpleTestCase):
    def test_base36(self):
        self.assertEqual(int_to_base36(35), 'z')
        self.assertEqual(base36_to_int('10'), 36)
        with self.assertRaises(ValueError):
            base36_to_int('1' * 14)
        with self.assertRaises(ValueError):
            int_to_base36(-1)

    def test_urlsafe_base64(self):
        enc = urlsafe_base64_encode(b'\xff\xfe')
        self.assertEqual(enc, '__4')
        self.assertEqual(urlsafe_base64_decode(enc), b'\xff\xfe')

    def test_urlencode(self):
        self.assertEqual(urlencode({'a': [1, 2], 'b': 'x y'}, doseq=True), 'a=1&a=2&b=x+y')
        self.assertEqual(urlencode({'a': None}) if False else urlencode({'a': 1}), 'a=1')
        with self.assertRaises(TypeError):
            urlencode({'a': None})

    def test_is_same_domain(self):
        self.assertTrue(is_same_domain('a.example.com', '.example.com'))
        self.assertTrue(is_same_domain('example.com', '.example.com'))
        self.assertFalse(is_same_domain('evil.com', 'example.com'))


class FunctionalTests(SimpleTestCase):
    def test_cached_property(self):
        calls = []

        class A:
            @cached_property
            def x(self):
                calls.append(1)
                return 5
        a = A()
        self.assertEqual((a.x, a.x), (5, 5))
        self.assertEqual(len(calls), 1)

    def test_lazy(self):
        calls = []
        l = lazy(lambda: calls.append(1) or 'v', str)()
        self.assertEqual(calls, [])
        self.assertEqual(str(l), 'v')

    def test_partition(self):
        self.assertEqual(partition(lambda x: x > 1, [0, 1, 2, 3]), ([0, 1], [2, 3]))


class MiscTests(SimpleTestCase):
    def test_baseconv(self):
        self.assertEqual(base16.encode(255), 'FF')
        self.assertEqual(base16.decode('FF'), 255)
        self.assertEqual(base64.encode(-64), '$10')
        self.assertEqual(BaseConverter('01').encode(5), '101')
        self.assertEqual(BaseConverter('0').sign, '-')

    def test_crypto(self):
        self.assertTrue(constant_time_compare('a', b'a'))
        self.assertFalse(constant_time_compare('a', 'b'))
        self.assertEqual(len(get_random_string(12)), 12)
        self.assertEqual(len(pbkdf2('p', 's', 1)), 32)

    def test_timesince(self):
        now = datetime.datetime(2020, 1, 1)
        self.assertEqual(timesince(now - datetime.timedelta(days=8), now), '1\xa0week, 1\xa0day')
        self.assertEqual(timesince(now + datetime.timedelta(days=1), now), '0\xa0minutes')

    def test_topological_sort(self):
        self.assertEqual(
            list(topological_sort_as_sets({1: {2}, 2: {3}, 3: set()})),
            [{3}, {2}, {1}],
        )
        self.assertEqual(stable_topological_sort([1, 2, 3], {1: {2}, 2: set(), 3: set()}), [2, 3, 1])
        with self.assertRaises(CyclicDependencyError):
            list(topological_sort_as_sets({1: {2}, 2: {1}}))

    def test_tree_node(self):
        n = Node([('a', 1)], connector='OR')
        n.add(('b', 2), 'OR')
        self.assertEqual(str(n), '(OR: (\'a\', 1), (\'b\', 2))')
        n.negate()
        self.assertTrue(n.negated)
        self.assertEqual(len(n), 2)
