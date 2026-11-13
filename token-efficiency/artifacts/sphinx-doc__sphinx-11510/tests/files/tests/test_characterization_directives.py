"""Characterization tests for sphinx.directives."""

import pytest
from docutils import nodes

from sphinx import addnodes
from sphinx.config import Config
from sphinx.directives import optional_int
from sphinx.directives.code import LiteralIncludeReader, dedent_lines
from sphinx.directives.other import int_or_nothing

SRC = "line1\nline2\n    line3\nline4\nline5\n"


@pytest.fixture
def src(tmp_path):
    p = tmp_path / 'f.txt'
    p.write_text(SRC, encoding='utf-8')
    return str(p)


def read(src, **opts):
    return LiteralIncludeReader(src, opts, Config()).read()


def doctree(app, text, name='index'):
    (app.srcdir / f'{name}.rst').write_text(text, encoding='utf-8')
    app.builder.read()
    return app.env.get_doctree(name)


def test_helpers():
    assert optional_int(None) is None
    assert optional_int('3') == 3
    with pytest.raises(ValueError):
        optional_int('-1')
    assert int_or_nothing('') == 999
    assert int_or_nothing('2') == 2


def test_dedent_lines():
    assert dedent_lines(['  a\n', '   b\n'], None) == ['a\n', ' b\n']
    assert dedent_lines(['  a\n', '\n'], 2) == ['a\n', '\n']
    assert dedent_lines(['ab\n'], 1) == ['b\n']


def test_reader_plain(src):
    assert read(src) == (SRC, 5)


def test_reader_lines_and_markers(src):
    assert read(src, lines='1,3-4') == ('line1\n    line3\nline4\n', 3)
    assert read(src, **{'start-at': 'line2', 'end-at': 'line4'})[0] == \
        'line2\n    line3\nline4\n'
    assert read(src, **{'start-after': 'line2', 'end-before': 'line5'})[0] == \
        '    line3\nline4\n'
    # end-before matching only the first line is skipped, so it is "not found"
    with pytest.raises(ValueError, match='end-before pattern not found'):
        read(src, **{'end-before': 'line1'})


def test_reader_prepend_append_dedent(src):
    text, n = read(src, lines='3', dedent=4, prepend='P', append='A')
    assert text == 'P\nline3\nA\n'
    assert n == 3
    assert read(src, lines='3', dedent=None)[0] == 'line3\n'


def test_reader_lineno_match(src):
    reader = LiteralIncludeReader(src, {'start-at': 'line3', 'lineno-match': True},
                                  Config())
    reader.read()
    assert reader.lineno_start == 3
    reader = LiteralIncludeReader(src, {'lines': '2-3', 'lineno-match': True}, Config())
    reader.read()
    assert reader.lineno_start == 2
    reader = LiteralIncludeReader(src, {'lines': '1,3', 'lineno-match': True}, Config())
    with pytest.raises(ValueError, match='disjoint'):
        reader.read()


def test_reader_errors(src, tmp_path):
    with pytest.raises(ValueError, match='Cannot use both'):
        LiteralIncludeReader(src, {'start-after': 'a', 'start-at': 'b'}, Config())
    with pytest.raises(ValueError, match='start-at pattern not found'):
        read(src, **{'start-at': 'zzz'})
    with pytest.raises(ValueError, match='start-after pattern not found'):
        read(src, **{'start-after': 'zzz'})
    with pytest.raises(ValueError, match='end-at pattern not found'):
        read(src, **{'end-at': 'zzz'})
    with pytest.raises(ValueError, match='end-before pattern not found'):
        read(src, **{'end-before': 'zzz'})
    with pytest.raises(OSError, match='not found'):
        read(str(tmp_path / 'missing'))
    py = tmp_path / 'm.py'
    py.write_text('x = 1\n', encoding='utf-8')
    with pytest.raises(ValueError, match='not found in include file'):
        read(str(py), pyobject='nope')


def test_reader_diff_and_pyobject(src, tmp_path):
    old = tmp_path / 'old.txt'
    old.write_text('line1\nOLD\n', encoding='utf-8')
    text, n = read(src, diff=str(old))
    assert text.startswith(f'--- {old}\n+++ {src}\n')
    assert '-OLD\n' in text and '+line2\n' in text
    assert n == len(text.splitlines())

    py = tmp_path / 'm.py'
    py.write_text('x = 1\n\ndef f():\n    return 1\n\ny = 2\n', encoding='utf-8')
    assert read(str(py), pyobject='f')[0] == 'def f():\n    return 1\n'


def test_reader_encoding_error(tmp_path):
    p = tmp_path / 'bad.txt'
    p.write_bytes(b'\xff\xfe')
    with pytest.raises(UnicodeError, match='encoding'):
        read(str(p))


@pytest.mark.sphinx('dummy', testroot='basic')
def test_highlight_and_code_block(app):
    tree = doctree(app, '.. highlight:: c\n   :linenothreshold: 5\n\n'
                        '.. code-block:: python\n   :linenos:\n   :caption: Cap\n\n'
                        '   x = 1\n\n.. code-block::\n\n   plain\n')
    hl = next(tree.findall(addnodes.highlightlang))
    assert (hl['lang'], hl['linenothreshold'], hl['force']) == ('c', 5, False)
    container = next(tree.findall(nodes.container))
    assert container['literal_block'] is True
    assert container.next_node(nodes.caption).astext() == 'Cap'
    blocks = list(tree.findall(nodes.literal_block))
    assert blocks[0]['language'] == 'python' and blocks[0]['linenos'] is True
    # language falls back to the highlight directive's value
    assert blocks[1]['language'] == 'c'


@pytest.mark.sphinx('dummy', testroot='basic')
def test_literalinclude_directive(app):
    (app.srcdir / 'inc.txt').write_text(SRC, encoding='utf-8')
    tree = doctree(app, '.. literalinclude:: inc.txt\n   :lines: 2\n   :language: text\n')
    lb = next(tree.findall(nodes.literal_block))
    assert lb.astext() == 'line2\n'
    assert lb['language'] == 'text'


@pytest.mark.sphinx('dummy', testroot='basic')
def test_other_directives(app):
    tree = doctree(app, 'Title\n=====\n\n.. centered:: mid\n\n'
                        '.. tabularcolumns:: LL\n\n'
                        '.. hlist::\n   :columns: 2\n\n   * a\n   * b\n   * c\n\n'
                        '.. only:: html\n\n   para\n\n'
                        '.. seealso:: stuff\n')
    assert next(tree.findall(addnodes.centered)).astext() == 'mid'
    assert next(tree.findall(addnodes.tabular_col_spec))['spec'] == 'LL'
    hl = next(tree.findall(addnodes.hlist))
    assert hl['ncolumns'] == '2'
    cols = [len(c[0]) for c in hl.findall(addnodes.hlistcol)]
    assert cols == [2, 1]
    only = next(tree.findall(addnodes.only))
    assert only['expr'] == 'html'
    assert next(tree.findall(addnodes.seealso)).astext() == "stuff"


@pytest.mark.sphinx('dummy', testroot='basic')
def test_toctree_and_hlist_warning(app, warning):
    (app.srcdir / 'other.rst').write_text('Other\n=====\n', encoding='utf-8')
    tree = doctree(app, 'T\n=\n\n.. toctree::\n   :maxdepth: 2\n\n   other\n   missing\n\n'
                        '.. hlist::\n\n   not a list\n')
    tt = next(tree.findall(addnodes.toctree))
    assert tt['entries'] == [(None, 'other')]
    assert tt['includefiles'] == ['other']
    assert tt['maxdepth'] == 2
    out = warning.getvalue()
    assert 'toctree contains reference to nonexisting document' in out
    assert 'hlist content is not a list' in out
