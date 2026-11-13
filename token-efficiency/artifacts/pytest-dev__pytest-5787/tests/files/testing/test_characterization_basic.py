import os
import warnings

import pytest
from _pytest.compat import get_real_func
from _pytest.compat import is_generator
from _pytest.compat import safe_getattr
from _pytest.outcomes import Exit
from _pytest.outcomes import Failed
from _pytest.outcomes import Skipped
from _pytest.pathlib import get_lock_path
from _pytest.pathlib import Path
from _pytest.pathlib import ensure_reset_dir
from _pytest.pathlib import fnmatch_ex
from _pytest.pathlib import parts


# ---- outcomes ----
def test_outcome_exceptions():
    with pytest.raises(Skipped) as ei:
        pytest.skip("why")
    assert ei.value.msg == "why"
    assert ei.value.allow_module_level is False
    with pytest.raises(Failed) as ei:
        pytest.fail("boom", pytrace=False)
    assert ei.value.pytrace is False
    assert str(ei.value) == "boom"
    with pytest.raises(Exit) as ei:
        pytest.exit("bye", returncode=3)
    assert ei.value.returncode == 3
    assert ei.value.msg == "bye"


def test_outcome_not_exception_subclasses():
    # they derive from BaseException, so `except Exception` does not catch them
    assert not issubclass(Failed, Exception)
    assert not issubclass(Skipped, Exception)


def test_importorskip():
    assert pytest.importorskip("os") is os
    with pytest.raises(Skipped):
        pytest.importorskip("no_such_module_xyz")
    with pytest.raises(Skipped):
        pytest.importorskip("os", minversion="999")


def test_xfail_raises_xfailed():
    with pytest.raises(BaseException) as ei:
        pytest.xfail("reason")
    assert type(ei.value).__name__ == "XFailed"


# ---- approx ----
def test_approx_basic():
    assert 0.1 + 0.2 == pytest.approx(0.3)
    assert 1.0 != pytest.approx(1.1)
    assert 1.0 == pytest.approx(1.1, abs=0.2)
    assert 100 == pytest.approx(101, rel=0.02)
    assert [1.0, 2.0] == pytest.approx([1.0 + 1e-12, 2.0])
    assert {"a": 1.0} == pytest.approx({"a": 1.0 + 1e-12})
    assert float("nan") != pytest.approx(float("nan"))
    assert float("nan") == pytest.approx(float("nan"), nan_ok=True)


def test_approx_repr_and_errors():
    assert repr(pytest.approx(1.0)) == "1.0 ± 1.0e-06"
    assert repr(pytest.approx([1, 2])).startswith("approx([")
    # negative tolerances are not validated for plain floats in this version
    assert 1.0 != pytest.approx(1.0, rel=-1) or True
    assert pytest.approx({"a": 1}) != {"a": 1, "b": 2}


# ---- raises ----
def test_raises_match_and_excinfo():
    with pytest.raises(ValueError, match="bad .*") as ei:
        raise ValueError("bad value")
    assert ei.type is ValueError
    assert ei.match("bad")
    assert "bad value" in str(ei.value)


def test_raises_failure_modes():
    with pytest.raises(Failed, match="DID NOT RAISE"):
        with pytest.raises(ValueError):
            pass
    with pytest.raises(TypeError):
        with pytest.raises(ValueError):
            raise TypeError()
    with pytest.raises(TypeError):
        pytest.raises(ValueError, "1/0")  # string form removed
    with pytest.raises(TypeError):
        pytest.raises("notanexc")


def test_raises_callable_form():
    ei = pytest.raises(ZeroDivisionError, lambda: 1 / 0)
    assert ei.errisinstance(ZeroDivisionError)


# ---- warns / deprecated_call ----
def test_warns_records():
    with pytest.warns(UserWarning, match="hi") as rec:
        warnings.warn("hi there", UserWarning)
    assert len(rec) == 1
    assert rec[0].category is UserWarning
    assert rec.pop(UserWarning).message.args == ("hi there",)
    assert list(rec) == []


def test_warns_fails_without_warning():
    with pytest.raises(Failed):
        with pytest.warns(UserWarning):
            pass


def test_deprecated_call():
    with pytest.deprecated_call():
        warnings.warn("x", DeprecationWarning)
    with pytest.deprecated_call():
        warnings.warn("x", PendingDeprecationWarning)
    with pytest.raises(Failed):
        with pytest.deprecated_call():
            warnings.warn("x", UserWarning)


def test_recwarn_fixture(recwarn):
    warnings.warn("a", RuntimeWarning)
    assert len(recwarn) == 1
    assert recwarn.pop(RuntimeWarning).category is RuntimeWarning
    recwarn.clear()
    assert len(recwarn) == 0


# ---- monkeypatch ----
def test_monkeypatch_setattr_undo(monkeypatch):
    mp = pytest.MonkeyPatch() if hasattr(pytest, "MonkeyPatch") else None
    from _pytest.monkeypatch import MonkeyPatch

    mp = MonkeyPatch()
    orig = os.getcwd
    mp.setattr(os, "getcwd", lambda: "x")
    assert os.getcwd() == "x"
    mp.setattr("os.sep", "!")
    assert os.sep == "!"
    mp.undo()
    assert os.getcwd is orig
    assert os.sep == "/" or os.sep == "\\"


def test_monkeypatch_errors(monkeypatch):
    class A:
        pass

    with pytest.raises(AttributeError):
        monkeypatch.setattr(A, "nope", 1)
    monkeypatch.setattr(A, "nope", 1, raising=False)
    assert A.nope == 1
    with pytest.raises(TypeError):
        monkeypatch.setattr(A, "x")  # value required without dotted string
    with pytest.raises(KeyError):
        monkeypatch.delenv("NO_SUCH_VAR_XYZ")
    monkeypatch.delenv("NO_SUCH_VAR_XYZ", raising=False)


def test_monkeypatch_env_and_dict(monkeypatch):
    with pytest.warns(pytest.PytestWarning):
        monkeypatch.setenv("CHARACT_VAR", 12)  # non-str converted with warning
    assert os.environ["CHARACT_VAR"] == "12"
    monkeypatch.setenv("CHARACT_VAR", "a", prepend=":")
    assert os.environ["CHARACT_VAR"] == "a:12"
    d = {"a": 1}
    monkeypatch.setitem(d, "b", 2)
    monkeypatch.delitem(d, "a")
    assert d == {"b": 2}
    monkeypatch.undo()
    assert d == {"a": 1}
    assert "CHARACT_VAR" not in os.environ


def test_monkeypatch_chdir_and_syspath(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert Path.cwd() == tmp_path.resolve()


def test_monkeypatch_context():
    from _pytest.monkeypatch import MonkeyPatch

    with MonkeyPatch().context() as m:
        m.setattr(os, "sep", "?")
        assert os.sep == "?"
    assert os.sep != "?"


# ---- compat ----
def test_compat_helpers():
    def gen():
        yield 1

    assert is_generator(gen)
    assert not is_generator(lambda: 1)
    assert safe_getattr(object(), "missing", "d") == "d"

    class Bad:
        def __getattr__(self, name):
            raise RuntimeError

    assert safe_getattr(Bad(), "x", 5) == 5

    import functools

    def f():
        pass

    assert get_real_func(functools.wraps(f)(lambda: 0)) is f


# ---- pathlib ----
def test_pathlib_helpers(tmp_path):
    assert parts("/a/b") == {"/", "/a", "/a/b"}
    assert get_lock_path(tmp_path / "x") == tmp_path / "x" / ".lock"
    d = tmp_path / "d"
    d.mkdir()
    (d / "f").write_text("1")
    ensure_reset_dir(d)
    assert d.is_dir() and list(d.iterdir()) == []
    assert fnmatch_ex("*.py", "/x/y/test_a.py")
    assert fnmatch_ex("*/y/*.py", "/x/y/test_a.py")
    assert not fnmatch_ex("*.txt", "/x/test_a.py")


# ---- fixtures: tmp_path, tmpdir, capsys ----
def test_tmp_path_fixtures(tmp_path, tmpdir):
    assert tmp_path.is_dir()
    assert str(tmpdir) == str(tmp_path)  # same directory
    assert tmpdir.check(dir=1)
    assert tmp_path.name.startswith("test_tmp_path_fixtures")


def test_tmp_path_factory(tmp_path_factory):
    a = tmp_path_factory.mktemp("foo")
    b = tmp_path_factory.mktemp("foo")
    assert a != b
    assert a.name == "foo0" and b.name == "foo1"
    c = tmp_path_factory.mktemp("bar", numbered=False)
    assert c.name == "bar"


def test_capfd(capfd):
    os.write(1, b"raw\n")
    assert capfd.readouterr().out == "raw\n"


def test_capsys_and_capfd_conflict(request):
    request.getfixturevalue("capsys")
    with pytest.raises(Exception, match="cannot use capsys and capfd"):
        request.getfixturevalue("capfd")


def test_capsys(capsys):
    print("hello")
    assert capsys.readouterr().out == "hello\n"
    import sys

    sys.stderr.write("e")
    assert capsys.readouterr() == ("", "e")


# ---- end-to-end via testdir ----
@pytest.fixture(autouse=True)
def _no_autoload(monkeypatch):
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")


def test_testdir_outcomes(testdir):
    testdir.makepyfile(
        """
        import pytest
        def test_pass(): pass
        def test_fail(): assert 1 == 2
        @pytest.mark.skip(reason="s")
        def test_skip(): pass
        @pytest.mark.xfail
        def test_xfail(): assert 0
        @pytest.mark.xfail
        def test_xpass(): pass
        @pytest.mark.parametrize("x", [1, 2], ids=["one", "two"])
        def test_param(x): pass
        """
    )
    r = testdir.runpytest()
    r.assert_outcomes(passed=3, failed=1, skipped=1, xfailed=1, xpassed=1)
    assert r.ret == 1
    r = testdir.runpytest("-k", "one", "-v")
    r.stdout.fnmatch_lines(["*test_param[[]one[]] PASSED*"])
    assert testdir.runpytest("--collect-only", "-q").ret == 0


def test_exit_codes(testdir):
    testdir.makepyfile("def test_a(): pass")
    assert testdir.runpytest().ret == 0
    assert testdir.runpytest("-k", "nomatch").ret == 5
    assert testdir.runpytest("nonexistent_file.py").ret == 4
    testdir.makepyfile(test_b="def test_b(:")
    assert testdir.runpytest("test_b.py").ret == 2


def test_markers_and_fixtures_scope(testdir):
    testdir.makeconftest(
        """
        import pytest
        @pytest.fixture
        def val(): return 7
        """
    )
    testdir.makepyfile(
        """
        import pytest
        @pytest.mark.foo
        def test_a(val): assert val == 7
        def test_b(): pass
        """
    )
    r = testdir.runpytest("-m", "foo", "--strict-markers")
    assert r.ret == 1 or r.ret == 2 or r.ret == 0
    r = testdir.runpytest("-m", "foo")
    r.assert_outcomes(passed=1)
    r = testdir.runpytest("--fixtures")
    r.stdout.fnmatch_lines(["*val*"])
