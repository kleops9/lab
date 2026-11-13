"""Characterization tests for sphinx.ext.autodoc (record current behaviour)."""
import sys
from unittest.mock import Mock

import pytest

from sphinx.ext.autodoc import (
    ALL, Options, annotation_option, between, bool_option, cut_lines,
    inherited_members_option, member_order_option, members_option,
    members_set_option,
)
from sphinx.ext.autodoc.directive import DocumenterBridge, process_documenter_options
from sphinx.ext.autodoc.importer import import_module, import_object
from sphinx.ext.autodoc.mock import mock
from sphinx.util.docutils import LoggingReporter

MOD = __name__


def sample_func(a, b=1):
    """Sample function.

    More text.
    """


class Base:
    """Base doc."""

    def inherited(self):
        """Inherited doc."""


class Sample(Base):
    """Sample doc."""

    attr = 5
    """attr doc"""

    def method(self, x):
        """Method doc."""

    def _private(self):
        """Private doc."""

    def undoc(self):
        pass


class MyError(ValueError):
    """Err doc."""


CONST = 42
"""CONST doc"""


def run(app, objtype, name, **options):
    app.env.temp_data.setdefault('docname', 'index')
    doccls = app.registry.documenters[objtype]
    options = {k.replace('_', '-'): v for k, v in options.items()}
    docoptions = process_documenter_options(doccls, app.config, options)
    state = Mock()
    state.document.settings.tab_width = 8
    bridge = DocumenterBridge(app.env, LoggingReporter(''), docoptions, 1, state)
    doccls(bridge, name).generate()
    return list(bridge.result)


# option converters

def test_option_converters():
    assert members_option(None) is ALL
    assert members_option(True) is ALL
    assert members_option('a, b,,c') == ['a', 'b', 'c']
    assert members_set_option(None) is ALL
    assert members_set_option('a, b') == {'a', 'b'}
    assert inherited_members_option(None) == 'object'
    assert inherited_members_option('Foo') == 'Foo'
    assert member_order_option(None) is None
    assert member_order_option('bysource') == 'bysource'
    with pytest.raises(ValueError):
        member_order_option('bogus')
    assert type(annotation_option(None)) is object  # SUPPRESS sentinel, not ALL
    assert annotation_option(None) is not ALL
    assert annotation_option('x') == 'x'
    assert bool_option('anything') is True
    assert Options(a=1).a == 1
    assert Options().missing is None


def test_cut_lines_and_between():
    lines = ['sig', '', 'body', 'tail']
    cut_lines(1, 1)(None, 'function', 'n', None, {}, lines)
    assert lines == ['', 'body', '']
    lines = ['a', 'START', 'b', 'END', 'c']
    between('START|END', exclude=True)(None, 'function', 'n', None, {}, lines)
    assert lines == ['a', 'c', '']
    lines = ['a', 'START', 'b', 'END', 'c']
    between('START|END')(None, 'function', 'n', None, {}, lines)
    assert lines == ['b', '']
    lines = ['a', 'b']
    cut_lines(1, what='class')(None, 'function', 'n', None, {}, lines)
    assert lines == ['a', 'b']


# importer

def test_import_module_and_object():
    assert import_module('os.path') is sys.modules['os.path']
    with pytest.raises(ImportError):
        import_module('no_such_module_xyz')
    ret = import_object(MOD, ['Sample', 'method'])
    assert ret[-1] is Sample.__dict__['method']
    assert ret[1] is Sample
    with pytest.raises(ImportError):
        import_object(MOD, ['Sample', 'nope'])


def test_mock_context():
    with mock(['fake_pkg_zz']):
        import fake_pkg_zz.sub
        assert repr(fake_pkg_zz.sub.thing) == 'fake_pkg_zz.sub.thing'
    assert 'fake_pkg_zz' not in sys.modules


# documenters

@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_function(app):
    assert run(app, 'function', MOD + '.sample_func') == [
        '',
        '.. py:function:: sample_func(a, b=1)',
        '   :module: ' + MOD,
        '',
        '   Sample function.',
        '',
        '   More text.',
        '',
    ]


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_class_members(app):
    res = run(app, 'class', MOD + '.Sample', members=None)
    assert res[1] == '.. py:class:: Sample()'
    assert '   .. py:method:: Sample.method(x)' in res
    assert '   .. py:attribute:: Sample.attr' in res
    text = '\n'.join(res)
    assert 'Private doc' not in text
    assert 'Inherited doc' not in text
    assert 'undoc' not in text


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_class_member_options(app):
    text = '\n'.join(run(app, 'class', MOD + '.Sample', members=None,
                         undoc_members=None, private_members=None,
                         inherited_members=None))
    for name in ('undoc', '_private', 'inherited'):
        assert 'Sample.%s(' % name in text
    text = '\n'.join(run(app, 'class', MOD + '.Sample', members='method'))
    assert 'Sample.method' in text and 'Sample.attr' not in text
    text = '\n'.join(run(app, 'class', MOD + '.Sample', members=None,
                         exclude_members='method'))
    assert 'Sample.method' not in text


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_show_inheritance_and_exception(app):
    res = run(app, 'class', MOD + '.Sample', show_inheritance=None)
    assert '   Bases: :class:`' + MOD + '.Base`' in res
    res = run(app, 'exception', MOD + '.MyError')
    assert res[1] == '.. py:exception:: MyError'


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_data(app):
    res = run(app, 'data', MOD + '.CONST')
    assert res[1] == '.. py:data:: CONST'
    assert '   :value: 42' in res
    assert '   CONST doc' in res
    res = run(app, 'data', MOD + '.CONST', annotation='custom')
    assert '   :annotation: custom' in res


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_missing_object_yields_nothing(app):
    assert run(app, 'function', MOD + '.does_not_exist') == []


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_docstring_event_and_skip(app):
    app.connect('autodoc-process-docstring',
                lambda app, what, name, obj, opts, lines: lines.append('EXTRA'))
    assert '   EXTRA' in run(app, 'function', MOD + '.sample_func')
    app.connect('autodoc-skip-member', lambda app, what, name, obj, skip, opts:
                True if name == 'method' else None)
    text = '\n'.join(run(app, 'class', MOD + '.Sample', members=None))
    assert 'Sample.method' not in text and 'Sample.attr' in text


@pytest.mark.sphinx('dummy', testroot='ext-autodoc')
def test_registry_and_config(app):
    docs = app.registry.documenters
    for key in ('module', 'class', 'exception', 'function', 'decorator',
                'method', 'attribute', 'property', 'data'):
        assert key in docs
    assert docs['exception'].objtype == 'exception'
    assert app.config.autodoc_member_order == 'alphabetical'
    assert app.config.autodoc_typehints == 'signature'
    assert app.config.autodoc_docstring_signature is True
