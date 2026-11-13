import datetime
import enum
import os
from typing import Dict, List, Optional

import pytest

from sphinx.domains import Domain, Index, ObjType
from sphinx.domains.python import PythonDomain
from sphinx.domains.std import StandardDomain
from sphinx.errors import ExtensionError
from sphinx.util import (
    encode_uri, import_object, md5, parselinenos, split_index_msg, split_into,
)
from sphinx.util.docstrings import prepare_commentdoc, prepare_docstring
from sphinx.util.i18n import format_date
from sphinx.util.inspect import isenumclass, object_description, safe_getattr, signature
from sphinx.util.matching import Matcher, compile_matchers, patfilter, patmatch
from sphinx.util.nodes import split_explicit_title
from sphinx.util.osutil import copyfile, ensuredir, make_filename, os_path, relative_uri
from sphinx.util.rst import escape
from sphinx.util.tags import Tags
from sphinx.util.typing import stringify


def test_split_into():
    assert split_into(2, "single", "a; b") == ["a", "b"]
    with pytest.raises(ValueError):
        split_into(2, "pair", "a")


def test_split_index_msg():
    assert split_index_msg("single", "a; b") == ["a", "b"]
    assert split_index_msg("see", "a; b") == ["a", "b"]


def test_parselinenos():
    assert parselinenos("1,3-4", 10) == [0, 2, 3]
    assert parselinenos("3-", 5) == [2, 3, 4]
    assert parselinenos("-2", 5) == [0, 1]
    # out-of-range numbers are not rejected
    assert parselinenos("9", 5) == [8]
    with pytest.raises(ValueError):
        parselinenos("x", 5)


def test_import_object():
    assert import_object("os.path.join").__name__ == "join"
    with pytest.raises(ExtensionError):
        import_object("nonexistent_mod_xyz.a")


def test_encode_uri_and_md5():
    # spaces become "+" in the query-style quoting
    assert encode_uri("http://a/b c") == "http://a/b+c"
    assert md5(b"a").hexdigest() == "0cc175b9c0f1b6a831c399e269772661"


def test_matching():
    assert patmatch("foo/bar.txt", "foo/*.txt")
    assert not patmatch("foo/a/bar.txt", "foo/*.txt")
    assert patmatch("foo/a/bar.txt", "foo/**.txt")
    assert patfilter(["a.py", "b.txt"], "*.py") == ["a.py"]
    m = Matcher(["*.rst", "x/**"])
    assert m("a.rst") and m("x/y/z") and not m("a.py")
    assert compile_matchers(["a*"])[0]("abc")


def test_prepare_docstring():
    assert prepare_docstring("  Hello\n\n    indented\n  end\n") == [
        "Hello", "", "  indented", "end", ""]
    assert prepare_docstring("First\n  second\n") == ["First", "second", ""]
    assert prepare_docstring("") == []
    assert prepare_commentdoc("#: a\n#: b") == ["a", "b", ""]
    assert prepare_commentdoc("plain") == []


def test_rst_escape():
    assert escape(":ref:`x`") == "\\:ref\\:\\`x\\`"
    assert escape(".. x") == "\\.. x"


def test_osutil(tmp_path):
    assert relative_uri("a/b.html", "a/c.html") == "c.html"
    assert relative_uri("a/b.html", "c/d.html") == "../c/d.html"
    assert relative_uri("a.html", "a.html") == ""
    assert make_filename("Hello World!") == "HelloWorld"
    assert make_filename("!!!") == "sphinx"
    d = tmp_path / "x" / "y"
    ensuredir(str(d))
    ensuredir(str(d))
    assert d.is_dir()
    s = tmp_path / "s"
    s.write_text("hi")
    copyfile(str(s), str(tmp_path / "t"))
    assert (tmp_path / "t").read_text() == "hi"
    assert os_path("a/b") == "a" + os.sep + "b"


def test_tags():
    t = Tags(["a"])
    assert "a" in t.tags
    assert t.eval_condition("a and not b")
    assert not t.eval_condition("b")
    t.add("b")
    assert t.eval_condition("a and b")
    t.remove("b")
    assert "b" not in t
    with pytest.raises(ValueError):
        t.eval_condition("a b")


def test_stringify():
    assert stringify(int) == "int"
    assert stringify(List[int]) == "List[int]"
    assert stringify(Optional[str]) == "Optional[str]"
    assert stringify(Dict[str, int]) == "Dict[str, int]"
    assert stringify(None) == "None"
    assert stringify(type(None)) == "None"


def test_inspect():
    class E(enum.Enum):
        A = 1

    assert isenumclass(E) and not isenumclass(1)
    assert safe_getattr(object(), "nope", "dflt") == "dflt"
    with pytest.raises(AttributeError):
        safe_getattr(object(), "nope")

    def f(a, b: int = 2, *args, c=3, **kw) -> str:
        pass

    assert str(signature(f)) == "(a, b: int = 2, *args, c=3, **kw) -> str"
    assert object_description({"b": 1, "a": 2}) == "{'a': 2, 'b': 1}"
    assert object_description({3, 1, 2}) == "{1, 2, 3}"


def test_split_explicit_title():
    assert split_explicit_title("title <target>") == (True, "title", "target")
    assert split_explicit_title("target") == (False, "target", "target")


def test_format_date():
    d = datetime.date(2020, 1, 2)
    assert format_date("%Y-%m-%d", date=d, language=None) == "2020-01-02"
    assert format_date("%B", date=d, language="en") == "January"


def test_domain_base_classes():
    o = ObjType("thing", "ref", "ref2", searchprio=3)
    assert o.roles == ("ref", "ref2") and o.attrs["searchprio"] == 3

    class D(Domain):
        name = "d"
        label = "D"

    assert D.initial_data == {}
    assert D.data_version == 0 and Domain.object_types == {}
    assert Index.name is None


def test_builtin_domain_attrs():
    assert StandardDomain.name == "std"
    assert {"term", "token", "label", "doc", "cmdoption"} <= set(StandardDomain.object_types)
    assert "ref" in StandardDomain.roles and "doc" in StandardDomain.roles
    assert PythonDomain.name == "py"
    assert {"module", "function"} <= set(PythonDomain.object_types)
    assert PythonDomain.initial_data["objects"] == {}
