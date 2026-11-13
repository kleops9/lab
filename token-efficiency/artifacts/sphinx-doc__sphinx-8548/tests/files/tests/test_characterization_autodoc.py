"""Characterization tests for sphinx.ext.autodoc."""

import pytest

from sphinx.ext.autodoc import (ALL, INSTANCEATTR, SUPPRESS, annotation_option,
                                bool_option, members_option, merge_special_members_option,
                                exclude_members_option, cut_lines, between, py_ext_sig_re)
from sphinx.ext.autodoc.importer import import_module, import_object
from sphinx.ext.autodoc.mock import mock, _MockObject as MockObject

from .test_ext_autodoc import do_autodoc


def test_option_converters():
    assert bool_option(None) is True
    assert members_option(None) is ALL
    assert members_option(True) is ALL
    assert members_option("a, b,,c") == ["a", "b", "c"]
    assert exclude_members_option(None) is not None
    assert exclude_members_option("a,b") == {"a", "b"}
    assert annotation_option(None) is SUPPRESS
    assert annotation_option("x") == "x"


def test_merge_special_members():
    opts = {"special-members": ["__a__"]}
    merge_special_members_option(opts)
    assert opts["members"] == ["__a__"]
    opts = {"members": ["x"], "special-members": ["__a__"]}
    merge_special_members_option(opts)
    assert opts["members"] == ["x", "__a__"]
    opts = {"members": ALL, "special-members": ["__a__"]}
    merge_special_members_option(opts)
    assert opts["members"] is ALL


def test_signature_regex():
    m = py_ext_sig_re.match("mod.Cls.meth(a, b) -> int")
    assert m.groups() == (None, "mod.Cls.", "meth", "a, b", "int")
    assert m.group(4) == "a, b"
    assert py_ext_sig_re.match("name").group(3) == "name"


def test_cut_lines_and_between():
    lines = ["a", "b", "c", "d"]
    cut_lines(1, 1)(None, "function", "x", None, {}, lines)
    assert lines == ["b", "c", ""]
    lines = ["x", "--", "keep", "--", "y"]
    between("--", exclude=False)(None, "function", "x", None, {}, lines)
    assert lines == ["keep", ""]
    lines = ["x", "--", "keep", "--", "y"]
    between("--", exclude=True)(None, "function", "x", None, {}, lines)
    assert lines == ["x", "y", ""]


def test_import_module_and_object(rootdir):
    import sys
    sys.path.insert(0, str(rootdir / "test-ext-autodoc"))
    try:
        mod = import_module("target")
        assert mod.__name__ == "target"
        parent = import_object("target.classes", ["Foo"])
        assert parent[-1].__name__ == "Foo"
        with pytest.raises(Exception) as ei:
            import_object("target.classes", ["Nope"])
        assert "Nope" in str(ei.value)
        with pytest.raises(Exception):
            import_object("no_such_module_xyz", [])
    finally:
        sys.path.remove(str(rootdir / "test-ext-autodoc"))


def test_mock():
    with mock(["fake_pkg_zz"]):
        import fake_pkg_zz.sub as sub
        assert isinstance(sub.Anything, MockObject)
        class C(sub.Base):
            pass
        assert C.__mro__
    import sys
    assert "fake_pkg_zz" not in sys.modules


@pytest.mark.sphinx("html", testroot="ext-autodoc")
def test_autodoc_function(app):
    actual = do_autodoc(app, "function", "target.functions.func")
    assert list(actual)[:3] == ["", ".. py:function:: func()", "   :module: target.functions"]


@pytest.mark.sphinx("html", testroot="ext-autodoc")
def test_autodoc_class_members(app):
    actual = list(do_autodoc(app, "class", "target.classes.Foo", {"members": None}))
    assert actual[1] == ".. py:class:: Foo()"
    assert "   :module: target.classes" in actual


@pytest.mark.sphinx("html", testroot="ext-autodoc")
def test_autodoc_missing_object(app):
    actual = do_autodoc(app, "function", "target.nonexistent")
    assert list(actual) == []
    assert "failed to import function" in app._warning.getvalue()


@pytest.mark.sphinx("html", testroot="ext-autodoc")
def test_autodoc_module_members(app):
    actual = list(do_autodoc(app, "module", "target.functions", {"members": None}))
    assert ".. py:module:: target.functions" in actual
    assert not any(l.startswith(".. py:function::") for l in actual)
