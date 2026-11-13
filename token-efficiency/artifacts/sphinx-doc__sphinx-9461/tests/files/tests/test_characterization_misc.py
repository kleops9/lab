"""Characterization tests for sphinx.util, sphinx.domains and sphinx.ext.autodoc."""

import pytest

from sphinx.domains.python import _parse_arglist
from sphinx.ext.autodoc import ALL, annotation_option, bool_option, members_option
from sphinx.ext.autodoc.importer import import_module, import_object
from sphinx.util import (FilenameUniqDict, docname_join, encode_uri, parselinenos,
                         split_into, relative_uri, rpartition,
                         md5)
from sphinx.util.docstrings import prepare_docstring, separate_metadata
from sphinx.util.inspect import (isclassmethod, isstaticmethod, isenumclass, isabstractmethod,
                                 signature, stringify_signature, safe_getattr, getdoc)
from sphinx.util.typing import stringify
from sphinx.util.nodes import split_explicit_title, make_id
from sphinx.util.matching import Matcher, patfilter, patmatch
from sphinx.util.i18n import format_date
from sphinx.util.tags import Tags
from typing import Dict, List, Optional


def test_option_converters():
    assert bool_option(None) is True
    assert bool_option('x') is True
    assert members_option(None) is ALL
    assert members_option(True) is ALL
    assert members_option('a, b,,c') == ['a', 'b', 'c']
    assert annotation_option('foo') == 'foo'


def test_import_helpers():
    mod = import_module('os.path')
    assert mod.__name__ in ('posixpath', 'ntpath')
    obj = import_object('os.path', ['join'])
    assert obj[-1] is mod.join


def test_import_object_failure():
    with pytest.raises(Exception):
        import_object('no_such_module_xyz', [])


def test_parselinenos():
    assert parselinenos('1,3-4', 10) == [0, 2, 3]
    assert parselinenos('3-', 5) == [2, 3, 4]
    assert parselinenos('-2', 5) == [0, 1]
    with pytest.raises(ValueError):
        parselinenos('x', 5)


def test_docname_join_and_uri():
    assert docname_join('a/b', 'c') == 'a/c'
    assert docname_join('a/b', '/c') == 'c'
    assert relative_uri('a/b.html', 'a/c.html') == 'c.html'
    assert relative_uri('a/b.html', 'c.html') == '../c.html'
    assert relative_uri('a.html', 'a.html') == ''
    assert encode_uri('http://x/ä b') == 'http://x/%C3%A4+b'


def test_split_into_and_rpartition():
    assert split_into(2, 'sep', 'a;b') == ['a', 'b']
    with pytest.raises(ValueError):
        split_into(3, 'sep', 'a;b')
    assert rpartition('a.b.c', '.') == ('a.b', 'c')
    assert rpartition('abc', '.') == ('', 'abc')


def test_filename_uniq_dict():
    d = FilenameUniqDict()
    assert d.add_file('doc1', 'a.png') == 'a.png'
    assert d.add_file('doc2', 'a.png') == 'a.png'
    assert d.add_file('doc2', 'dir/a.png') == 'a1.png'
    assert d.purge_doc('doc2') is None
    assert 'dir/a.png' not in d


def test_md5():
    assert md5(b'abc').hexdigest() == '900150983cd24fb0d6963f7d28e17f72'


def test_prepare_docstring():
    doc = """First line.

        Indented body.
          more
    """
    assert prepare_docstring(doc) == ['First line.', '', 'Indented body.', '  more', '']
    assert prepare_docstring('') == []


def test_separate_metadata():
    text = ':meta private:\n\nBody\n:param x: y'
    body, meta = separate_metadata(text)
    assert meta == {'private': ''}
    assert 'Body' in body


def test_inspect_predicates():
    class A:
        @classmethod
        def c(cls): pass

        @staticmethod
        def s(): pass

        def m(self): pass

    assert isclassmethod(A.__dict__['c']) is True
    assert isstaticmethod(A.__dict__['s'], A, 's') is True
    assert isstaticmethod(A.__dict__['m'], A, 'm') is False
    assert safe_getattr(A, 'nope', 'dflt') == 'dflt'
    with pytest.raises(AttributeError):
        safe_getattr(A, 'nope')


def test_signature_stringify():
    def f(a, b: int = 1, *args, c: str = 'x', **kw) -> None: pass

    sig = signature(f)
    assert stringify_signature(sig) == "(a, b: int = 1, *args, c: str = 'x', **kw) -> None"
    assert stringify_signature(sig, show_annotation=False) == "(a, b=1, *args, c='x', **kw)"
    assert stringify_signature(sig, show_return_annotation=False).endswith("**kw)")


def test_getdoc():
    def f():
        """doc"""
    assert getdoc(f) == 'doc'


def test_stringify_types():
    assert stringify(int) == 'int'
    assert stringify(None) == 'None'
    assert stringify(Optional[int]) == 'Optional[int]'
    assert stringify(Dict[str, List[int]]) == 'Dict[str, List[int]]'


def test_nodes_helpers():
    assert split_explicit_title('Title <target>') == (True, 'Title', 'target')
    assert split_explicit_title('target') == (False, 'target', 'target')


def test_matching():
    assert patmatch('foo/bar.rst', 'foo/*.rst')
    assert not patmatch('foo/a/bar.rst', 'foo/*.rst')
    assert patfilter(['a.py', 'b.txt'], '*.py') == ['a.py']
    m = Matcher(['*.tmp', 'build/**'])
    assert m('x.tmp')
    assert not m('x.py')


def test_tags():
    t = Tags(['a'])
    assert t.eval_condition('a')
    assert not t.eval_condition('b')
    assert t.eval_condition('a and not b')
    t.add('b')
    assert t.eval_condition('b')
    t.remove('b')
    assert 'b' not in t


def test_pseudo_parse_and_parse_arglist():
    plist = _parse_arglist('a, b=1, *args')
    names = [p.astext() for p in plist.traverse(lambda n: n.tagname == 'desc_parameter')]
    assert names == ['a', 'b=1', '*args']


def test_format_date():
    import datetime
    d = datetime.date(2020, 3, 5)
    assert format_date('%Y-%m-%d', date=d, language='en') == '2020-03-05'
    assert format_date('%B', date=d, language='en') == 'March'
