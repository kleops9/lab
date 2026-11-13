from types import SimpleNamespace
from unittest import skipUnless

from django.contrib.admindocs import utils, views
from django.contrib.admindocs.middleware import XViewMiddleware
from django.contrib.admindocs.utils import (
    get_view_name, parse_docstring, parse_rst, replace_named_groups,
    replace_unnamed_groups, trim_docstring,
)
from django.db import models
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import include, path, re_path

try:
    import docutils  # noqa
except ImportError:
    docutils = None


def sample_view(request):
    pass


class CallableView:
    def __call__(self, request):
        pass


class TrimDocstringTests(SimpleTestCase):
    def test_empty_values(self):
        self.assertEqual(trim_docstring(None), '')
        self.assertEqual(trim_docstring(''), '')
        self.assertEqual(trim_docstring('  \n  '), '')

    def test_indentation_removed_from_following_lines(self):
        doc = """
        First line
          second indented
        """
        self.assertEqual(trim_docstring(doc), 'First line\n  second indented')

    def test_first_line_at_column_zero_counts_for_indent(self):
        # The first line is included in the minimum indent, so nothing is
        # removed from following lines.
        doc = 'First\n    second'
        self.assertEqual(trim_docstring(doc), 'First\n    second')

    def test_tabs_expanded(self):
        self.assertEqual(trim_docstring('a\n\tb'), 'a\n        b')


class ParseDocstringTests(SimpleTestCase):
    def test_title_only(self):
        self.assertEqual(parse_docstring('Title'), ('Title', '', {}))

    def test_title_and_body(self):
        self.assertEqual(parse_docstring('Title\n\nBody text'), ('Title', 'Body text', {}))

    def test_metadata_block(self):
        title, body, metadata = parse_docstring('T\n\nBody\n\nSome-Key: value')
        self.assertEqual((title, body, metadata), ('T', 'Body', {'Some-Key': 'value'}))

    def test_none(self):
        self.assertEqual(parse_docstring(None), ('', '', {}))

    def test_multiple_body_paragraphs_without_metadata(self):
        title, body, metadata = parse_docstring('T\n\nOne\n\nTwo')
        self.assertEqual(body, 'One\n\nTwo')
        self.assertEqual(metadata, {})


class GroupReplacementTests(SimpleTestCase):
    def test_named_groups(self):
        self.assertEqual(replace_named_groups(r'^(?P<a>\w+)/b/(\w+)$'), r'^<a>/b/(\w+)$')
        self.assertEqual(replace_named_groups(r'^(?P<a>\w+)/b/(?P<c>\w+)/$'), '^<a>/b/<c>/$')

    def test_named_group_nested_parens(self):
        self.assertEqual(replace_named_groups(r'^(?P<a>(x|y))/b'), '^<a>/b')

    def test_named_groups_no_groups(self):
        self.assertEqual(replace_named_groups('^abc/$'), '^abc/$')

    def test_unnamed_groups(self):
        self.assertEqual(replace_unnamed_groups(r'^b/(\w+)$'), '^b/<var>$')
        self.assertEqual(replace_unnamed_groups(r'^b/((x|y)\w+)$'), '^b/<var>$')

    def test_unnamed_matcher_also_hits_named_groups(self):
        # Quirk: named groups are matched by the "(" matcher too, and the
        # prefix is duplicated; callers must replace named groups first.
        self.assertEqual(
            replace_unnamed_groups(r'^(?P<a>\w+)/b/(\w+)$'),
            r'^<var>/b/^(?P<a>\w+)/b/<var>$',
        )

    def test_unnamed_groups_no_groups(self):
        self.assertEqual(replace_unnamed_groups('^abc/$'), '^abc/$')

    def test_unnamed_group_escaped_paren_ignored_in_nesting(self):
        self.assertEqual(replace_unnamed_groups(r'^a/(\w+\))/b'), '^a/<var>/b')


class SimplifyRegexTests(SimpleTestCase):
    def test_simplify(self):
        self.assertEqual(
            views.simplify_regex(r'^(?P<sport_slug>\w+)/athletes/(?P<athlete_slug>\w+)/$'),
            '/<sport_slug>/athletes/<athlete_slug>/',
        )

    def test_unnamed_and_leading_slash(self):
        self.assertEqual(views.simplify_regex(r'^a/(\d+)/$'), '/a/<var>/')
        self.assertEqual(views.simplify_regex('/abc'), '/abc')

    def test_optional_marker_stripped(self):
        self.assertEqual(views.simplify_regex('^a/b?$'), '/a/b')

    def test_empty(self):
        self.assertEqual(views.simplify_regex(''), '/')


class ViewNameTests(SimpleTestCase):
    def test_function(self):
        self.assertEqual(get_view_name(sample_view), __name__ + '.sample_view')

    def test_method_uses_qualname(self):
        self.assertEqual(get_view_name(CallableView.__call__), __name__ + '.CallableView.__call__')

    def test_callable_instance_uses_class_name(self):
        self.assertEqual(get_view_name(CallableView()), __name__ + '.CallableView')


class HelperTests(SimpleTestCase):
    def test_get_return_data_type(self):
        self.assertEqual(views.get_return_data_type('get_foo_list'), 'List')
        self.assertEqual(views.get_return_data_type('get_foo_count'), 'Integer')
        self.assertEqual(views.get_return_data_type('get_foo'), '')
        self.assertEqual(views.get_return_data_type('foo_list'), '')

    def test_readable_field_data_type(self):
        self.assertEqual(views.get_readable_field_data_type(models.CharField(max_length=7)), 'String (up to 7)')
        self.assertEqual(views.get_readable_field_data_type(models.IntegerField()), 'Integer')

    def test_extract_views_from_urlpatterns(self):
        inner = [path('x/', sample_view, name='x')]
        patterns = [
            re_path(r'^a/$', sample_view, name='a'),
            path('inc/', include((inner, 'app'), namespace='ns')),
        ]
        result = views.extract_views_from_urlpatterns(patterns)
        self.assertEqual(result, [
            (sample_view, '^a/$', None, 'a'),
            (sample_view, 'inc/x/', ['ns'], 'x'),
        ])

    def test_extract_views_rejects_non_patterns(self):
        with self.assertRaises(TypeError):
            views.extract_views_from_urlpatterns(['nope'])


@override_settings(ROOT_URLCONF='admin_docs.urls')
@skipUnless(docutils, 'docutils required')
class ParseRstTests(SimpleTestCase):
    def test_default_role_uses_context(self):
        html = parse_rst('`title`', 'model')
        self.assertIn('href="/admindocs/models/title/"', html)

    def test_explicit_roles(self):
        self.assertIn('href="/admindocs/views/a.b/"', parse_rst(':view:`A.B`', 'model'))
        self.assertIn('href="/admindocs/filters/#upper"', parse_rst(':filter:`upper`', 'model'))
        self.assertIn('href="/admindocs/tags/#if"', parse_rst(':tag:`if`', 'model'))
        self.assertIn('href="/admindocs/templates/a/b.html/"', parse_rst(':template:`a/b.html`', 'model'))

    def test_result_is_safe(self):
        self.assertTrue(hasattr(parse_rst('x', 'model'), '__html__'))

    def test_raw_directive_disabled(self):
        html = parse_rst('.. raw:: html\n\n   <b>hi</b>', 'model')
        self.assertNotIn('<b>hi</b>', html)

    def test_roles_table(self):
        self.assertEqual(set(utils.ROLES), {'model', 'view', 'template', 'filter', 'tag'})


class XViewMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.mw = XViewMiddleware(lambda r: HttpResponse())
        self.rf = RequestFactory()

    def _request(self, method='head', active=True, staff=True, addr='1.2.3.4'):
        request = getattr(self.rf, method)('/', REMOTE_ADDR=addr)
        request.user = SimpleNamespace(is_active=active, is_staff=staff)
        return request

    def test_requires_user(self):
        request = self.rf.head('/')
        with self.assertRaises(AssertionError):
            self.mw.process_view(request, sample_view, (), {})

    def test_staff_head_gets_header(self):
        response = self.mw.process_view(self._request(), sample_view, (), {})
        self.assertEqual(response['X-View'], __name__ + '.sample_view')

    def test_non_staff_ignored(self):
        self.assertIsNone(self.mw.process_view(self._request(staff=False), sample_view, (), {}))
        self.assertIsNone(self.mw.process_view(self._request(active=False), sample_view, (), {}))

    def test_get_ignored(self):
        self.assertIsNone(self.mw.process_view(self._request('get'), sample_view, (), {}))

    @override_settings(INTERNAL_IPS=['10.0.0.1'])
    def test_internal_ip(self):
        request = self._request(staff=False, addr='10.0.0.1')
        self.assertIsNotNone(self.mw.process_view(request, sample_view, (), {}))
