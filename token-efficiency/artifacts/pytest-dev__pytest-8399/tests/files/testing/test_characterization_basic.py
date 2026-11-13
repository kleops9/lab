"""Characterization tests for assorted _pytest modules."""
import os
import sys
from pathlib import Path

import pytest
from _pytest.compat import get_real_func, is_generator, safe_getattr
from _pytest.mark.expression import Expression, ParseError
from _pytest.monkeypatch import MonkeyPatch
from _pytest.outcomes import Exit, Failed, OutcomeException, Skipped, XFailed
from _pytest.pathlib import (
    bestrelpath,
    commonpath,
    ensure_deletable,
    get_lock_path,
    import_path,
    ImportMode,
    maybe_delete_a_numbered_dir,
    make_numbered_dir,
    resolve_package_path,
)


# ---- mark expressions ----
@pytest.mark.parametrize(
    "expr, names, expected",
    [
        ("a", {"a"}, True),
        ("a", set(), False),
        ("a and b", {"a", "b"}, True),
        ("a and b", {"a"}, False),
        ("a or b", {"b"}, True),
        ("not a", set(), True),
        ("not (a or b)", {"c"}, True),
        ("a and not b or c", {"c"}, True),
        ("true", set(), False),
        ("false", {"false"}, True),
        ("", {"x"}, False),
        ("1+", {"1+"}, True),
        ("a.b-c", {"a.b-c"}, True),
    ],
)
def test_expression_evaluate(expr, names, expected):
    assert Expression.compile(expr).evaluate(lambda n: n in names) is expected


@pytest.mark.parametrize("expr", ["a and", "(a", "a b", "a)", "and"])
def test_expression_parse_errors(expr):
    with pytest.raises(ParseError):
        Expression.compile(expr)


def test_expression_parse_error_message_has_column():
    with pytest.raises(ParseError) as ei:
        Expression.compile("a and")
    assert ei.value.column == 6
    assert "expected not OR left parenthesis OR identifier" in ei.value.message
    assert str(ei.value) == "at column 6: " + ei.value.message




# ---- outcomes ----
def test_outcome_exceptions_hierarchy():
    assert issubclass(Skipped, OutcomeException)
    assert issubclass(Failed, OutcomeException)
    assert issubclass(XFailed, Failed)
    assert issubclass(OutcomeException, BaseException)
    assert not issubclass(OutcomeException, Exception)
    assert issubclass(Exit, Exception)


def test_pytest_fail_skip_exit_raise():
    with pytest.raises(Failed) as ei:
        pytest.fail("boom", pytrace=False)
    assert ei.value.msg == "boom"
    assert ei.value.pytrace is False
    assert repr(ei.value) == "boom"

    with pytest.raises(Skipped) as ei2:
        pytest.skip("why", allow_module_level=True)
    assert ei2.value.allow_module_level is True
    assert ei2.value.msg == "why"

    with pytest.raises(Exit) as ei3:
        pytest.exit("bye", returncode=3)
    assert ei3.value.returncode == 3
    assert ei3.value.msg == "bye"


def test_outcome_exception_requires_str_msg():
    with pytest.raises(TypeError):
        OutcomeException(msg=123)  # type: ignore[arg-type]


def test_outcome_exception_no_msg_repr():
    assert repr(OutcomeException()) == "<OutcomeException instance>"


def test_importorskip_returns_module_and_skips_missing():
    assert pytest.importorskip("os") is os
    with pytest.raises(Skipped):
        pytest.importorskip("no_such_module_xyz")


def test_importorskip_minversion():
    with pytest.raises(Skipped) as ei:
        pytest.importorskip("pytest", minversion="9999")
    assert "9999" in ei.value.msg


# ---- compat ----
def test_is_generator():
    def gen():
        yield 1

    async def coro():
        pass

    assert is_generator(gen)
    assert not is_generator(lambda: 1)
    assert not is_generator(coro)


def test_get_real_func_unwraps_wrapped():
    import functools

    def f():
        pass

    @functools.wraps(f)
    def w():
        pass

    assert get_real_func(w) is f
    assert get_real_func(f) is f


def test_safe_getattr_swallows_exceptions():
    class A:
        @property
        def p(self):
            raise ValueError

    assert safe_getattr(A(), "p", "dflt") == "dflt"
    assert safe_getattr(A(), "missing", 5) == 5


# ---- monkeypatch ----
def test_monkeypatch_setattr_and_undo():
    mp = MonkeyPatch()
    mp.setattr(os, "sep", "X")
    assert os.sep == "X"
    mp.undo()
    assert os.sep == "/"


def test_monkeypatch_setattr_missing_raises_unless_not_raising():
    mp = MonkeyPatch()
    with pytest.raises(AttributeError):
        mp.setattr(os, "nope_attr", 1)
    mp.setattr(os, "nope_attr", 1, raising=False)
    assert os.nope_attr == 1  # type: ignore[attr-defined]
    mp.undo()
    assert not hasattr(os, "nope_attr")


def test_monkeypatch_dotted_string_target():
    mp = MonkeyPatch()
    mp.setattr("os.sep", "Y")
    assert os.sep == "Y"
    mp.undo()
    with pytest.raises(TypeError):
        mp.setattr("os.sep")  # value required with string target


def test_monkeypatch_env_and_prepend_path():
    mp = MonkeyPatch()
    with pytest.warns(pytest.PytestWarning):
        mp.setenv("CHAR_X", 1)  # type: ignore[arg-type]
    assert os.environ["CHAR_X"] == "1"
    mp.delenv("CHAR_X")
    assert "CHAR_X" not in os.environ
    with pytest.raises(KeyError):
        mp.delenv("CHAR_X")
    mp.delenv("CHAR_X", raising=False)
    mp.setenv("CHAR_P", "a")
    mp.setenv("CHAR_P", "b", prepend=":")
    assert os.environ["CHAR_P"] == "b:a"
    mp.undo()
    assert "CHAR_P" not in os.environ


def test_monkeypatch_syspath_and_context():
    with MonkeyPatch.context() as mp:
        mp.setitem(os.environ, "CHAR_I", "1")
        mp.delitem(os.environ, "CHAR_I")
        mp.setattr(sys, "path", ["/char/path"])
    assert "/char/path" not in sys.path
    assert "CHAR_I" not in os.environ


# ---- pathlib ----
def test_bestrelpath_and_commonpath(tmp_path):
    a = tmp_path / "a" / "b"
    b = tmp_path / "a" / "c"
    assert commonpath(a, b) == tmp_path / "a"
    assert bestrelpath(a, b) == os.path.join("..", "c")
    assert bestrelpath(a, a) == "."
    assert bestrelpath(a, a / "x") == "x"


def test_numbered_dirs(tmp_path):
    d0 = make_numbered_dir(tmp_path, prefix="run-")
    d1 = make_numbered_dir(tmp_path, prefix="run-")
    assert d0.name == "run-0"
    assert d1.name == "run-1"
    assert (tmp_path / "run-current").resolve() == d1.resolve()


def test_maybe_delete_a_numbered_dir_removes_dir(tmp_path):
    d = tmp_path / "x-0"
    d.mkdir()
    (d / "f").write_text("hi")
    maybe_delete_a_numbered_dir(d)
    assert not d.exists()


def test_lock_path_and_ensure_deletable(tmp_path):
    assert get_lock_path(tmp_path / "d").name == ".lock"
    lock = tmp_path / ".lock"
    lock.write_text("")
    # a fresh lock file is not deletable by consider_lock_dead_if_created_before
    assert ensure_deletable(tmp_path, consider_lock_dead_if_created_before=0) is False


def test_import_path_prepend_and_package_resolution(tmp_path, monkeypatch):
    pkg = tmp_path / "charpkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "mod.py").write_text("X = 7\n")
    monkeypatch.setattr(sys, "path", list(sys.path))
    mod = import_path(pkg / "mod.py", mode=ImportMode.prepend)
    assert mod.__name__ == "charpkg.mod"
    assert mod.X == 7
    assert sys.path[0] == str(tmp_path)
    assert resolve_package_path(pkg / "mod.py") == pkg
    sys.modules.pop("charpkg.mod", None)
    sys.modules.pop("charpkg", None)


def test_import_path_missing_file(tmp_path):
    with pytest.raises(ImportError):
        import_path(tmp_path / "nope.py")


def test_resolve_package_path_none_for_plain_module(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("")
    assert resolve_package_path(f) is None
    assert isinstance(Path(str(f)), Path)
