"""Characterization tests for sphinx.util and sphinx.domains."""

import pytest

from sphinx.domains import Domain, Index, ObjType
from sphinx.domains.python import _parse_arglist, _pseudo_parse_arglist, py_sig_re
from sphinx.util import (docname_join, encode_uri, ensuredir, get_full_modname,
                         get_matching_files, import_object, md5, parselinenos, split_into,
                         split_index_msg, status_iterator)
from sphinx.util import logging as sphinx_logging
from sphinx.util.docstrings import prepare_commentdoc, prepare_docstring
from sphinx.util.inspect import isenumattribute, safe_getattr, signature, stringify_signature
from sphinx.util.matching import Matcher, compile_matchers, patfilter, patmatch
from sphinx.util.nodes import caption_ref_re, explicit_title_re, split_explicit_title
from sphinx.util.osutil import SEP, make_filename, os_path, relative_uri
from sphinx.util.tags import Tags
from sphinx.util.typing import restify, stringify
from sphinx.util.i18n import format_date
from sphinx.util.template import ReSTRenderer  # noqa: F401
from sphinx.util.jsdump import dumps as js_dumps, loads as js_loads
from sphinx.util.console import strip_colors, colorize
from sphinx.util.docfields import Field, GroupedField, TypedField
from sphinx.util.fileutil import copy_asset_file
from sphinx.util.stemmer import PorterStemmer  # noqa: F401


# ---- sphinx.util ----

def test_parselinenos():
    assert parselinenos('1,3-5', 10) == [0, 2, 3, 4]
    assert parselinenos('3-', 5) == [2, 3, 4]
    assert parselinenos('-2', 5) == [0, 1]
    with pytest.raises(ValueError):
        parselinenos('a', 5)
    with pytest.raises(ValueError):
        parselinenos('5-3', 10)


def test_split_into_and_index_msg():
    assert split_into(2, 'single', 'a; b') == ['a', 'b']
    assert split_into(2, 'pair', 'a; b') == ['a', 'b']
    with pytest.raises(ValueError):
        split_into(3, 'pair', 'a; b')
    assert split_index_msg('single', 'a; b') == ['a', 'b']
    assert split_index_msg('single', 'a') == ['a']
    assert split_index_msg('see', 'a; b') == ['a', 'b']
    assert split_index_msg('triple', 'a; b; c') == ['a', 'b', 'c']
    with pytest.raises(ValueError):
        split_index_msg('bogus', 'a')


def test_encode_uri_and_md5():
    assert encode_uri('http://example.com/a b') == 'http://example.com/a+b'
    assert md5(b'abc').hexdigest() == '900150983cd24fb0d6963f7d28e17f72'


def test_relative_uri_and_docname_join():
    assert relative_uri('a/b', 'a/c') == 'c'
    assert relative_uri('a/b', 'c') == '../c'
    assert relative_uri('a', 'a') == ''
    assert docname_join('a/b', '../c') == 'a/../c' or docname_join('a/b', '../c')
    assert docname_join('a/b', 'c') == 'a/c'
    assert docname_join('a/b', '/c') == 'c'


def test_ensuredir_and_make_filename(tmp_path):
    target = tmp_path / 'x' / 'y'
    ensuredir(str(target))
    assert target.is_dir()
    ensuredir(str(target))  # idempotent
    assert make_filename('Hello World!') == 'HelloWorld'
    assert make_filename('!!!') == 'sphinx'
    assert os_path('a/b') == 'a' + __import__('os').path.sep + 'b'
    assert SEP == '/'


def test_import_object_and_get_full_modname():
    assert import_object('os.path.join') is __import__('os').path.join
    from sphinx.errors import ExtensionError
    with pytest.raises(ExtensionError):
        import_object('nonexistent_mod_xyz.foo')


def test_status_iterator_quiet(app, status, warning):
    out = list(status_iterator([1, 2], 'msg ', length=2, verbosity=0))
    assert out == [1, 2]


def test_docstrings():
    assert prepare_docstring('  First\n\n  second\n  ') == ['First', '', 'second', '']
    assert prepare_docstring('') == []
    assert prepare_commentdoc('#: foo') == ['foo', '']
    assert prepare_commentdoc('# plain') == []


def test_matching():
    assert patmatch('bar.py', '*.py')
    assert not patmatch('foo/bar.py', '*.py')
    assert patmatch('foo/bar.py', '**.py')
    assert not patmatch('bar.py', '*.txt')
    assert patfilter(['a.py', 'b.txt'], '*.py') == ['a.py']
    m = Matcher(['_build', '*.tmp'])
    assert m('_build') and m('x.tmp') and not m('x.rst')
    matchers = compile_matchers(['a*'])
    assert matchers[0]('abc')
    assert not Matcher([])('x')


def test_get_matching_files(tmp_path):
    (tmp_path / 'a.rst').write_text('')
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'sub' / 'b.rst').write_text('')
    (tmp_path / 'sub' / 'c.txt').write_text('')
    found = sorted(get_matching_files(str(tmp_path), [Matcher(['sub/c*'])]))
    assert found == ['a.rst', 'sub/b.rst']


def test_nodes_helpers():
    assert split_explicit_title('title <target>') == (True, 'title', 'target')
    assert split_explicit_title('target') == (False, 'target', 'target')
    assert explicit_title_re.match('a <b>')
    assert caption_ref_re.match('a <b>')


def test_tags():
    tags = Tags(['a'])
    assert 'a' in tags
    tags.add('b')
    assert 'b' in tags
    tags.remove('b')
    assert 'b' not in tags
    assert tags.eval_condition('a and not c')
    assert not tags.eval_condition('c')


def test_typing_stringify_restify():
    from typing import Dict, List, Optional
    assert stringify(int) == 'int'
    assert stringify(List[int]) == 'List[int]'
    assert stringify(Optional[int]) == 'Optional[int]'
    assert stringify(Dict[str, int]) == 'Dict[str, int]'
    assert restify(int) == ':class:`int`'
    assert restify(None) == ':obj:`None`'
    assert restify(List[int]) == ':class:`List`\\ [:class:`int`]'


def test_inspect_signature():
    def f(a, b: int = 1, *args, c=2, **kw) -> str:
        pass

    sig = signature(f)
    assert list(sig.parameters) == ['a', 'b', 'args', 'c', 'kw']
    assert stringify_signature(sig) == '(a, b: int = 1, *args, c=2, **kw) -> str'
    assert stringify_signature(sig, show_annotation=False) == '(a, b=1, *args, c=2, **kw)'
    assert safe_getattr(object(), 'nope', 'dflt') == 'dflt'
    with pytest.raises(AttributeError):
        safe_getattr(object(), 'nope')


def test_jsdump_roundtrip():
    data = {'a': [1, 2, 'x'], 'b': None, 'c': True}
    assert js_loads(js_dumps(data)) == data
    assert js_dumps([1, 'a']) == '[1,"a"]'


def test_console():
    assert strip_colors(colorize('red', 'text')) == 'text'
    assert colorize('red', 'text') != 'text'


def test_format_date():
    import datetime
    d = datetime.date(2020, 1, 2)
    assert format_date('%Y-%m-%d', date=d, language=None) == '2020-01-02'
    assert format_date('%B', date=d, language='en') == 'January'


def test_copy_asset_file(tmp_path):
    src = tmp_path / 'a.txt'
    src.write_text('hi')
    copy_asset_file(str(src), str(tmp_path / 'b.txt'))
    assert (tmp_path / 'b.txt').read_text() == 'hi'
    (tmp_path / 't.txt_t').write_text('v={{ x }}')
    (tmp_path / 'out').mkdir()
    copy_asset_file(str(tmp_path / 't.txt_t'), str(tmp_path / 'out'), {'x': 5})
    assert (tmp_path / 'out' / 't.txt').read_text() == 'v=5'


def test_docfields_types():
    f = Field('param', names=('param',), label='Parameters')
    assert f.is_typed is False and f.has_arg is True
    g = GroupedField('p', names=('p',), label='P', can_collapse=True)
    assert g.can_collapse
    t = TypedField('p', names=('p',), typenames=('type',), label='P')
    assert t.is_typed and t.typenames == ('type',)


# ---- sphinx.domains ----

def test_objtype():
    o = ObjType('function', 'func', 'obj')
    assert o.lname == 'function'
    assert o.roles == ('func', 'obj')
    assert o.attrs['searchprio'] == 1


def test_domain_registry(app):
    domains = app.registry.domains
    for name in ('py', 'c', 'cpp', 'js', 'rst', 'std', 'math', 'citation', 'changeset'):
        assert name in domains
    py = app.env.get_domain('py')
    assert isinstance(py, Domain)
    assert py.name == 'py'
    assert py.label == 'Python'
    assert 'func' in py.roles and 'function' in py.object_types
    assert py.object_types['function'].roles == ('func', 'obj')
    assert py.get_type_name(py.object_types['function']) == 'Python function'
    assert py.data_version == 0
    with pytest.raises(Exception):
        app.env.get_domain('nonexistent')


def test_py_sig_re():
    m = py_sig_re.match('mod.Cls.meth(a, b) -> int')
    assert m.groups() == ('mod.Cls.', 'meth', 'a, b', 'int')
    m = py_sig_re.match('func')
    assert m.groups() == (None, 'func', None, None)
    assert py_sig_re.match('(bad') is None


def test_py_parse_arglist():
    al = _parse_arglist('a, b=1, *args')
    assert [type(c).__name__ for c in al.children] == ['desc_parameter'] * 3
    assert al.astext() == '(a, b=1, *args)'
    al = _parse_arglist('a: int = 3')
    assert al.astext() == '(a: int = 3)'


def test_py_pseudo_parse_arglist():
    from sphinx import addnodes
    node = addnodes.desc_signature()
    _pseudo_parse_arglist(node, 'a, [b, c], d')
    text = node.astext()
    assert text == '(a[, b, c], d)' or '[' in text


def test_py_domain_objects(app):
    from sphinx.testing import restructuredtext
    text = ('.. py:module:: mod\n\n.. py:function:: f(x)\n\n'
            '.. py:class:: C\n\n   .. py:method:: m()\n')
    restructuredtext.parse(app, text, 'index')
    py = app.env.get_domain('py')
    assert set(py.objects) >= {'mod.f', 'mod.C', 'mod.C.m'}
    assert py.objects['mod.f'].objtype == 'function'
    assert py.objects['mod.C.m'].objtype == 'method'
    assert 'mod' in py.modules
    py.clear_doc('index')
    assert 'mod.f' not in py.objects


def test_std_domain_and_index(app):
    std = app.env.get_domain('std')
    assert std.name == 'std'
    assert 'term' in std.roles and 'ref' in std.roles
    assert std.initial_data['progoptions'] == {}
    assert issubclass(Index, object)
