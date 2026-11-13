"""Characterization tests for sphinx.locale, sphinx.errors, sphinx.project, sphinx.versioning."""
import copy
import os
import pickle

import pytest

from sphinx import locale
from sphinx.errors import (ConfigError, ExtensionError, PycodeError, SphinxError,
                           SphinxParallelError, ThemeError)
from sphinx.project import Project
from sphinx.versioning import VERSIONING_RATIO, get_ratio, levenshtein_distance


@pytest.fixture
def clean_translators():
    saved = dict(locale.translators)
    yield
    locale.translators.clear()
    locale.translators.update(saved)


# ---- locale ----

def test_proxy_without_args_returns_plain_str():
    assert type(locale._TranslationProxy('abc')) is str


def test_proxy_is_lazy_and_behaves_like_string():
    p = locale._TranslationProxy(lambda s: s.upper(), 'abc')
    assert str(p) == 'ABC'
    assert p + 'x' == 'ABCx'
    assert 'x' + p == 'xABC'
    assert p * 2 == 'ABCABC'
    assert 2 * p == 'ABCABC'
    assert p.lower() == 'abc'
    assert repr(p) == "i'ABC'"
    assert p.encode('utf-8') == b'ABC'
    assert p.encode() == b'ABC'
    assert dir(p) == dir(str)


def test_proxy_mod_and_rmod():
    p = locale._TranslationProxy(lambda s: s, 'hi %s')
    assert p % 'there' == 'hi there'
    q = locale._TranslationProxy(lambda s: s, 'there')
    assert 'hi %s' % q == 'hi there'


def test_proxy_pickle_and_copy():
    p = locale._TranslationProxy(str.upper, 'abc')
    assert copy.copy(p) is p
    assert str(pickle.loads(pickle.dumps(p))) == 'ABC'


def test_proxy_repr_broken():
    def boom(s):
        raise ValueError
    assert repr(locale._TranslationProxy(boom, 'a')) == '<_TranslationProxy broken>'


def test_init_without_catalogs(clean_translators):
    tr, has = locale.init([], 'de', 'cc_none', 'ns')
    assert has is False
    assert type(tr).__name__ == 'NullTranslations'
    assert locale.get_translator('cc_none', 'ns') is tr
    assert locale.is_translator_registered('cc_none', 'ns')


def test_init_with_real_catalog(clean_translators):
    d = os.path.dirname(locale.__file__)
    tr, has = locale.init([d], 'de', 'sphinx', 'ns_real')
    assert has is True
    assert tr.gettext('Attention') == 'Achtung'
    # country code falls back to base language
    tr2, has2 = locale.init([d], 'de_AT', 'sphinx', 'ns_real2')
    assert has2 is True
    assert tr2.gettext('Attention') == 'Achtung'


def test_get_translation_lazy_then_eager(clean_translators):
    _ = locale.get_translation('cc_lazy', 'ns_lazy')
    assert not locale.is_translator_registered('cc_lazy', 'ns_lazy')
    msg = _('hello')
    assert isinstance(msg, locale._TranslationProxy)
    locale.init([], 'en', 'cc_lazy', 'ns_lazy')
    assert _('hello') == 'hello'
    assert type(_('hello')) is str
    assert str(msg) == 'hello'
    # with more than one extra arg, ngettext is used
    assert _('one', 'many', 1) == 'one'
    assert _('one', 'many', 2) == 'many'


def test_setlocale_swallows_errors():
    import locale as pylocale
    locale.setlocale(pylocale.LC_ALL, 'no_SUCH.locale')


def test_admonition_labels():
    assert set(locale.admonitionlabels) == {
        'attention', 'caution', 'danger', 'error', 'hint', 'important',
        'note', 'seealso', 'tip', 'warning'}


# ---- errors ----

def test_error_categories():
    assert SphinxError.category == 'Sphinx error'
    assert ConfigError.category == 'Configuration error'
    assert ThemeError.category == 'Theme error'
    assert issubclass(ExtensionError, SphinxError)
    assert not issubclass(PycodeError, SphinxError)


def test_extension_error_str_repr():
    e = ExtensionError('msg')
    assert str(e) == 'msg'
    assert repr(e) == "ExtensionError('msg')"
    orig = ValueError('bad')
    e = ExtensionError('msg', orig)
    assert e.orig_exc is orig
    assert str(e) == 'msg (exception: bad)'
    assert repr(e) == "ExtensionError('msg', ValueError('bad'))"


def test_parallel_and_pycode_errors():
    e = SphinxParallelError('m', 'tb')
    assert str(e) == 'm' and e.traceback == 'tb'
    assert str(PycodeError('x')) == 'x'
    assert str(PycodeError('x', 1)) == 'x (exception was: 1)'


# ---- project ----

@pytest.fixture
def proj(tmp_path):
    (tmp_path / 'index.rst').write_text('x')
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'sub' / 'page.rst').write_text('x')
    (tmp_path / 'notes.txt').write_text('x')
    (tmp_path / '_sources').mkdir()
    (tmp_path / '_sources' / 'skip.rst').write_text('x')
    return Project(str(tmp_path), {'.rst': 'restructuredtext'})


def test_project_discover(proj):
    # top-level _sources is not excluded by the '**/_sources' pattern
    assert proj.discover() == {'index', 'sub/page', '_sources/skip'}
    assert proj.docnames == {'index', 'sub/page', '_sources/skip'}
    assert proj.discover(['sub/**']) == {'index', '_sources/skip'}


def test_project_path2doc(proj):
    assert proj.path2doc('index.rst') == 'index'
    assert proj.path2doc('sub/page.rst') == 'sub/page'
    assert proj.path2doc(proj.srcdir + '/sub/page.rst') == 'sub/page'
    assert proj.path2doc('notes.txt') is None


def test_project_doc2path(proj):
    assert proj.doc2path('sub/page') == os.path.join(proj.srcdir, 'sub', 'page.rst')
    assert proj.doc2path('sub/page', False) == os.path.join('sub', 'page.rst')
    # nonexistent doc uses first suffix
    assert proj.doc2path('nope', False) == 'nope.rst'


def test_project_restore(proj):
    other = Project(proj.srcdir, {'.rst': 'restructuredtext'})
    other.discover()
    proj.restore(other)
    assert proj.docnames is other.docnames


# ---- versioning ----

def test_levenshtein_distance():
    assert levenshtein_distance('abc', 'abc') == 0
    assert levenshtein_distance('kitten', 'sitting') == 3
    assert levenshtein_distance('', 'abc') == 3
    assert levenshtein_distance('abc', '') == 3


def test_get_ratio():
    assert get_ratio('abc', 'abc') == 0
    assert get_ratio('', 'abc') == VERSIONING_RATIO
    assert get_ratio('abc', '') == VERSIONING_RATIO
    assert get_ratio('abcd', 'abce') == pytest.approx(25.0)
