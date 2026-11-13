"""Characterization tests for sphinx.directives and sphinx.environment adapters/collectors."""

import pytest
from docutils import nodes

from sphinx import addnodes
from sphinx.environment.adapters.indexentries import IndexEntries
from sphinx.environment.adapters.toctree import TocTree
from sphinx.testing import restructuredtext


@pytest.mark.sphinx('dummy', testroot='metadata')
def test_metadata_collector(app):
    app.build()
    md = app.env.metadata['index']
    assert md['author'] == 'David Goodger'
    assert md['authors'] == ['Me', 'Myself', 'I']
    assert md['organization'] == 'humankind'
    assert md['version'] == '1'
    assert md['nocomments'] == ''
    assert md['orphan'] == ''
    # tocdepth is converted to int
    assert md['tocdepth'] == 1


@pytest.mark.sphinx('dummy', testroot='toctree')
def test_toctree_collector_and_relations(app):
    app.build()
    env = app.env
    assert env.toctree_includes['index'] == ['foo', 'bar', 'baz']
    assert env.toctree_includes['foo'] == ['quux']
    assert env.titles['index'].astext() == "Welcome to Sphinx Tests’s documentation!"
    assert env.titles['foo'].astext() == 'foo'
    assert 'index' in env.files_to_rebuild['foo']
    assert env.tocs['foo'][0].astext().startswith('foo')
    relations = env.collect_relations()
    assert relations['index'] == [None, None, 'foo']
    assert relations['foo'] == ['index', 'index', 'quux']
    assert relations['baz'] == ['index', 'bar', None]
    assert env.toc_secnumbers['foo']['#foo-1'] == (1, 2)
    assert env.toc_num_entries['foo'] == 4


@pytest.mark.sphinx('dummy', testroot='toctree')
def test_toctree_adapter(app):
    app.build()
    tt = TocTree(app.env)
    assert tt.get_toctree_ancestors('quux') == ['quux', 'foo']
    assert tt.get_toctree_ancestors('index') == []
    toc = tt.get_toc_for('foo', app.builder)
    assert isinstance(toc, nodes.bullet_list)
    assert 'foo.1' in toc.astext()
    tree = tt.get_toctree_for('index', app.builder, collapse=False)
    assert isinstance(tree, addnodes.compact_paragraph)
    assert tree['toctree'] is True
    assert 'foo' in tree.astext() and 'bar' in tree.astext()


@pytest.mark.sphinx('dummy', testroot='toctree')
def test_toctree_note_and_resolve(app):
    app.build()
    tt = TocTree(app.env)
    node = addnodes.toctree()
    node['includefiles'] = ['foo']
    node['entries'] = [(None, 'foo')]
    node['maxdepth'] = -1
    node['glob'] = False
    node['hidden'] = False
    node['includehidden'] = False
    node['numbered'] = 0
    node['titlesonly'] = False
    tt.note('bar', node)
    assert app.env.toctree_includes['bar'] == ['foo']
    resolved = tt.resolve('bar', app.builder, node)
    assert 'foo' in resolved.astext()


@pytest.mark.sphinx('dummy', freshenv=True)
def test_index_entries_variants(app):
    text = (".. index:: single: alpha; beta\n"
            ".. index:: pair: gamma; delta\n")
    restructuredtext.parse(app, text)
    index = IndexEntries(app.env).create_index(app.builder)
    keys = [k for k, _ in index]
    assert keys == sorted(keys)
    flat = {name: sub for _, entries in index for name, sub in entries}
    assert flat['alpha'][1][0][0] == 'beta'
    # pair creates a reversed entry too
    assert flat['gamma'][1][0][0] == 'delta'
    assert flat['delta'][1][0][0] == 'gamma'


@pytest.mark.sphinx('dummy', freshenv=True)
def test_toctree_directive_options(app):
    doctree = restructuredtext.parse(
        app, ".. toctree::\n   :hidden:\n   :maxdepth: 2\n\n   foo\n   bar\n")
    node = list(doctree.findall(addnodes.toctree))[0]
    assert node['hidden'] is True
    assert node['maxdepth'] == 2
    # documents that do not exist are dropped from the node
    assert node['entries'] == []
    assert node['includefiles'] == []


@pytest.mark.sphinx('dummy', freshenv=True)
def test_other_directives(app):
    doctree = restructuredtext.parse(
        app, ".. centered:: hello\n\n.. hlist::\n   :columns: 2\n\n   * a\n   * b\n   * c\n")
    assert list(doctree.findall(addnodes.centered))[0].astext() == 'hello'
    assert list(doctree.findall(addnodes.hlist))[0]['ncolumns'] == '2'
    doctree = restructuredtext.parse(app, ".. seealso:: stuff\n\n.. versionadded:: 1.0\n")
    assert list(doctree.findall(addnodes.seealso))
    vm = list(doctree.findall(addnodes.versionmodified))[0]
    assert vm['type'] == 'versionadded'
    assert vm['version'] == '1.0'


@pytest.mark.sphinx('dummy', freshenv=True)
def test_code_block_directive(app):
    doctree = restructuredtext.parse(
        app, ".. code-block:: python\n   :linenos:\n   :emphasize-lines: 2\n"
             "   :caption: cap\n\n   a = 1\n   b = 2\n")
    lit = list(doctree.findall(nodes.literal_block))[0]
    assert lit['language'] == 'python'
    assert lit['linenos'] is True
    assert lit['highlight_args']['hl_lines'] == [2]
    assert lit.astext() == 'a = 1\nb = 2'
    assert list(doctree.findall(nodes.caption))[0].astext() == 'cap'
