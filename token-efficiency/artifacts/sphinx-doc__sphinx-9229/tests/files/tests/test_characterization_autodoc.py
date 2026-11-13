"""Characterization tests for sphinx.ext.autodoc."""

import sys
from unittest.mock import Mock

import pytest

from sphinx.ext.autodoc import (ALL, EMPTY, SUPPRESS, Options, annotation_option, bool_option,
                                exclude_members_option, identity, inherited_members_option,
                                members_option, merge_special_members_option)
from sphinx.ext.autodoc.directive import DocumenterBridge, process_documenter_options
from sphinx.ext.autodoc.importer import import_module, import_object
from sphinx.ext.autodoc.mock import ismock, mock
from sphinx.util.docutils import LoggingReporter


def do_autodoc(app, objtype, name, options=None):
    app.env.temp_data.setdefault('docname', 'index')
    doccls = app.registry.documenters[objtype]
    docoptions = process_documenter_options(doccls, app.config, options or {})
    state = Mock()
    state.document.settings.tab_width = 8
    bridge = DocumenterBridge(app.env, LoggingReporter(''), docoptions, 1, state)
    documenter = doccls(bridge, name)
    documenter.generate()
    return list(bridge.result)


# ---- option converters ----

def test_option_converters():
    assert members_option(None) is ALL
    assert members_option(True) is ALL
    assert members_option('a, b,,c') == ['a', 'b', 'c']
    assert exclude_members_option(None) is EMPTY
    assert exclude_members_option('a,b') == {'a', 'b'}
    assert inherited_members_option(None) == 'object'
    assert inherited_members_option('Base') == 'Base'
    assert bool_option(None) is True
    assert annotation_option(None) is SUPPRESS
    assert annotation_option('int') == 'int'
    assert identity(5) == 5


def test_merge_special_members_option():
    opts = {'special-members': ['__init__']}
    merge_special_members_option(opts)
    assert opts['special-members'] == ['__init__']
    opts = {'special-members': ALL}
    merge_special_members_option(opts)
    assert opts['special-members'] is ALL
    opts = {'members': ['a'], 'special-members': ['__init__']}
    merge_special_members_option(opts)
    assert opts['members'] == ['a', '__init__']


def test_options_object():
    assert Options(a=1).a == 1
    assert Options(a=1).missing is None
    assert Options(a=1).copy() == {'a': 1}


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_process_documenter_options(app):
    doccls = app.registry.documenters['module']
    opts = process_documenter_options(doccls, app.config,
                                      {'members': None, 'undoc-members': None})
    assert opts.members is ALL
    assert opts.undoc_members is True
    with pytest.raises(Exception):
        process_documenter_options(doccls, app.config, {'bogus': None})


# ---- importer ----

def test_import_object_variants():
    assert import_module('os.path') is sys.modules['os.path']
    assert import_object('os.path', ['join'])[-1] is sys.modules['os.path'].join
    assert import_object('sphinx.ext.autodoc', ['Options', 'copy'])[-1] is Options.copy


def test_import_object_failure():
    with pytest.raises(Exception) as exc:
        import_object('os.path', ['nonexistent'])
    assert 'nonexistent' in str(exc.value)
    with pytest.raises(Exception):
        import_object('no_such_module_xyz', [])


# ---- mock ----

def test_mock_context():
    with mock(['fake_mod_a']):
        import fake_mod_a.sub as sub
        assert ismock(sys.modules['fake_mod_a'])
        assert ismock(sub)
        assert repr(sub) == 'fake_mod_a.sub'
    assert 'fake_mod_a' not in sys.modules
    assert not ismock(object())


# ---- generated output ----

@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_function_output(app):
    out = do_autodoc(app, 'function', 'target.functions.func')
    assert out[0] == ''
    assert out[1].startswith('.. py:function:: func()')
    assert '   :module: target.functions' in out


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_class_members_output(app):
    out = do_autodoc(app, 'class', 'target.classes.Foo', {'members': None})
    assert '.. py:class:: Foo()' in out
    assert '   :module: target.classes' in out
    without = do_autodoc(app, 'class', 'target.classes.Foo')
    assert without == out[:len(without)]


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_module_members_and_noindex(app):
    out = do_autodoc(app, 'module', 'target.functions',
                     {'members': None, 'noindex': None})
    assert not any('py:function' in line for line in out)  # undocumented: skipped
    out = do_autodoc(app, 'module', 'target.functions',
                     {'members': None, 'noindex': None, 'undoc-members': None})
    assert '.. py:module:: target.functions' in out
    assert '   :noindex:' in out
    assert any('.. py:function:: func()' in line for line in out)


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_missing_object_warns(app, warning):
    assert do_autodoc(app, 'function', 'target.functions.nonexistent') == []
    assert 'failed to import function' in warning.getvalue()


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_registered_documenters_and_defaults(app):
    assert {'module', 'class', 'function', 'method', 'attribute', 'data',
            'exception', 'decorator', 'property'} <= set(app.registry.documenters)
    assert app.config.autodoc_default_options == {}
    assert app.config.autodoc_typehints == 'signature'
    assert app.config.autodoc_member_order == 'alphabetical'
    assert app.config.autoclass_content == 'class'


@pytest.mark.sphinx('html', testroot='ext-autodoc',
                    confoverrides={'autodoc_typehints': 'none'})
def test_typehints_none(app):
    out = do_autodoc(app, 'function', 'target.typehints.incr')
    assert '.. py:function:: incr(a, b=1)' in out


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_typehints_signature(app):
    out = do_autodoc(app, 'function', 'target.typehints.incr')
    assert '.. py:function:: incr(a: int, b: int = 1) -> int' in out


@pytest.mark.sphinx('html', testroot='ext-autodoc')
def test_member_order_alphabetical_default(app):
    out = do_autodoc(app, 'class', 'target.methods.Base', {'members': None})
    names = [line.split('::')[1].split('(')[0].strip() for line in out
             if line.startswith('   .. py:method::')]
    assert names == sorted(names)
