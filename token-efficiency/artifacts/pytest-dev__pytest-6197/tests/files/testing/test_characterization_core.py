import os
import warnings

import pytest
from _pytest.mark.structures import Mark
from _pytest.mark.structures import MarkDecorator
from _pytest.outcomes import Failed
from _pytest.outcomes import OutcomeException
from _pytest.outcomes import Skipped
from _pytest.outcomes import XFailed
from _pytest.pathlib import ensure_reset_dir
from _pytest.pathlib import get_lock_path


class TestApprox:
    def test_defaults(self):
        assert 0.1 + 0.2 == pytest.approx(0.3)
        assert 1.0 != pytest.approx(1.1)

    def test_rel_abs(self):
        assert 100 == pytest.approx(101, rel=0.02)
        assert 1 == pytest.approx(1.5, abs=1)

    def test_collections(self):
        assert [0.1 + 0.2, 1] == pytest.approx([0.3, 1])
        assert {"a": 0.1 + 0.2} == pytest.approx({"a": 0.3})
        assert [1, 2] != pytest.approx([1, 2, 3])
        assert {"a": 1} != pytest.approx({"b": 1})

    def test_nan_and_inf(self):
        nan = float("nan")
        assert nan != pytest.approx(nan)
        assert nan == pytest.approx(nan, nan_ok=True)
        assert float("inf") == pytest.approx(float("inf"))

    def test_repr(self):
        assert repr(pytest.approx(1.0)) == "1.0 ± 1.0e-06"

    def test_negative_tolerance_raises(self):
        with pytest.raises(ValueError):
            pytest.approx(1, rel=-1) == 2


class TestRaises:
    def test_basic(self):
        with pytest.raises(ZeroDivisionError) as ei:
            1 / 0
        assert ei.type is ZeroDivisionError
        assert "division" in str(ei.value)
        assert ei.match("division")

    def test_no_exception_fails(self):
        with pytest.raises(Failed) as ei:
            with pytest.raises(ValueError):
                pass
        assert "DID NOT RAISE" in str(ei.value)

    def test_match(self):
        with pytest.raises(ValueError, match=r"bad \d"):
            raise ValueError("bad 1")
        with pytest.raises(AssertionError):
            with pytest.raises(ValueError, match="zzz"):
                raise ValueError("bad")

    def test_wrong_type_propagates(self):
        with pytest.raises(KeyError):
            with pytest.raises(ValueError):
                raise KeyError(1)

    def test_callable_form(self):
        ei = pytest.raises(ValueError, int, "x")
        assert ei.errisinstance(ValueError)

    def test_non_exception_class(self):
        with pytest.raises(TypeError):
            pytest.raises("not a class")


class TestOutcomes:
    def test_hierarchy(self):
        assert issubclass(Failed, OutcomeException)
        assert issubclass(Skipped, OutcomeException)
        assert issubclass(XFailed, Failed)

    def test_fail_skip_xfail(self):
        with pytest.raises(Failed) as ei:
            pytest.fail("boom")
        assert ei.value.msg == "boom"
        with pytest.raises(Skipped) as ei:
            pytest.skip("why")
        assert ei.value.msg == "why"
        assert ei.value.allow_module_level is False
        with pytest.raises(XFailed):
            pytest.xfail("x")

    def test_importorskip(self):
        assert pytest.importorskip("os") is os
        with pytest.raises(Skipped):
            pytest.importorskip("no_such_module_xyz")
        with pytest.raises(Skipped):
            pytest.importorskip("os", minversion="999")


class TestMarks:
    def test_mark_decorator(self):
        @pytest.mark.foo(1, a=2)
        def f():
            pass

        (m,) = f.pytestmark
        assert isinstance(m, Mark)
        assert (m.name, m.args, m.kwargs) == ("foo", (1,), {"a": 2})

    def test_marks_accumulate(self):
        @pytest.mark.foo
        @pytest.mark.bar
        def f():
            pass

        assert [m.name for m in f.pytestmark] == ["bar", "foo"]

    def test_with_args(self):
        md = pytest.mark.foo.with_args(3)
        assert isinstance(md, MarkDecorator)
        assert md.args == (3,)
        assert md.name == "foo"

    def test_parametrize_ids(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.mark.parametrize("x,y", [(1, 2), pytest.param(3, 4, id="custom")])
            def test_a(x, y): pass
            @pytest.mark.parametrize("x", ["a", 1.5, None])
            def test_b(x): pass
            """
        )
        res = testdir.runpytest("--collect-only", "-q")
        res.stdout.fnmatch_lines(
            [
                "*test_a[[]1-2[]]",
                "*test_a[[]custom[]]",
                "*test_b[[]a[]]",
                "*test_b[[]1.5[]]",
                "*test_b[[]None[]]",
            ]
        )

    def test_skipif_xfail_outcomes(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.mark.skipif(True, reason="r")
            def test_s(): pass
            @pytest.mark.xfail
            def test_x(): assert 0
            @pytest.mark.xfail
            def test_xp(): pass
            @pytest.mark.xfail(strict=True)
            def test_xs(): pass
            """
        )
        out = testdir.runpytest().parseoutcomes()
        assert out["skipped"] == 1
        assert out["xfailed"] == 1
        assert out["xpassed"] == 1
        assert out["failed"] == 1

    def test_strict_markers(self, testdir):
        testdir.makepyfile("import pytest\n@pytest.mark.nope\ndef test_a(): pass\n")
        assert testdir.runpytest().ret == 0
        res = testdir.runpytest("--strict-markers")
        assert res.ret != 0
        res.stdout.fnmatch_lines(["*'nope' not found in `markers`*"])

    def test_select_by_expression(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.mark.foo
            def test_one(): pass
            def test_two(): pass
            """
        )
        testdir.runpytest("-m", "foo").assert_outcomes(passed=1)
        testdir.runpytest("-m", "not foo").assert_outcomes(passed=1)
        testdir.runpytest("-k", "two").assert_outcomes(passed=1)


class TestFixtures:
    def test_scopes_and_teardown_order(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            log = []
            @pytest.fixture(scope="module")
            def m():
                log.append("m+"); yield; log.append("m-")
            @pytest.fixture
            def f(m):
                log.append("f+"); yield; log.append("f-")
            def test_1(f): pass
            def test_2(f): pass
            def test_z():
                assert log == ["m+", "f+", "f-", "f+", "f-"]
            """
        )
        testdir.runpytest().assert_outcomes(passed=3)

    def test_params_and_ids(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.fixture(params=[1, 2], ids=["one", "two"])
            def p(request): return request.param
            def test_a(p): pass
            """
        )
        testdir.runpytest("--collect-only", "-q").stdout.fnmatch_lines(
            ["*test_a[[]one[]]", "*test_a[[]two[]]"]
        )

    def test_missing_fixture_error(self, testdir):
        testdir.makepyfile("def test_a(nope): pass")
        res = testdir.runpytest()
        res.stdout.fnmatch_lines(["*fixture 'nope' not found*"])
        assert res.parseoutcomes()["error"] == 1

    def test_usefixtures_and_autouse(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            seen = []
            @pytest.fixture(autouse=True)
            def a(): seen.append("a")
            @pytest.fixture
            def u(): seen.append("u")
            @pytest.mark.usefixtures("u")
            def test_x(): assert seen == ["a", "u"]
            """
        )
        testdir.runpytest().assert_outcomes(passed=1)

    def test_override_in_module(self, testdir):
        testdir.makeconftest(
            "import pytest\n@pytest.fixture\ndef v(): return 'root'\n"
        )
        testdir.makepyfile(
            """
            import pytest
            @pytest.fixture
            def v(v): return v + '+mod'
            def test_a(v): assert v == 'root+mod'
            """
        )
        testdir.runpytest().assert_outcomes(passed=1)


class TestMonkeypatch:
    def test_setattr_setenv_undo(self, monkeypatch):
        import os.path as op

        orig = op.sep
        monkeypatch.setattr(op, "sep", "X")
        assert op.sep == "X"
        monkeypatch.setenv("CHAR_FOO", "1")
        assert os.environ["CHAR_FOO"] == "1"
        monkeypatch.undo()
        assert op.sep == orig
        assert "CHAR_FOO" not in os.environ

    def test_missing_attr_raises(self, monkeypatch):
        with pytest.raises(AttributeError):
            monkeypatch.setattr(os, "nope_attr", 1)
        monkeypatch.setattr(os, "nope_attr", 1, raising=False)
        assert os.nope_attr == 1
        monkeypatch.undo()
        assert not hasattr(os, "nope_attr")

    def test_delitem_missing(self, monkeypatch):
        d = {"a": 1}
        monkeypatch.delitem(d, "a")
        assert d == {}
        with pytest.raises(KeyError):
            monkeypatch.delitem(d, "a")
        monkeypatch.delitem(d, "a", raising=False)

    def test_string_target(self, monkeypatch):
        monkeypatch.setattr("os.sep", "Q")
        assert os.sep == "Q"


class TestRecwarn:
    def test_warns(self):
        with pytest.warns(UserWarning, match="hi") as rec:
            warnings.warn("hi there", UserWarning)
        assert len(rec) == 1
        assert rec[0].category is UserWarning

    def test_warns_fails_when_none(self):
        with pytest.raises(Failed):
            with pytest.warns(UserWarning):
                pass

    def test_recwarn(self, recwarn):
        warnings.warn("a", DeprecationWarning)
        assert len(recwarn) == 1
        w = recwarn.pop(DeprecationWarning)
        assert str(w.message) == "a"
        assert len(recwarn) == 0


class TestTmpdirAndPathlib:
    def test_tmp_path(self, tmp_path):
        assert tmp_path.is_dir()
        assert tmp_path.name.startswith("test_tmp_path")

    def test_tmpdir_factory_numbered(self, tmpdir_factory):
        a = tmpdir_factory.mktemp("grp")
        b = tmpdir_factory.mktemp("grp")
        assert a != b
        assert a.basename == "grp0" and b.basename == "grp1"

    def test_ensure_reset_dir(self, tmp_path):
        d = tmp_path / "d"
        d.mkdir()
        (d / "f").write_text("x")
        ensure_reset_dir(d)
        assert d.is_dir() and not list(d.iterdir())

    def test_lock_path(self, tmp_path):
        assert get_lock_path(tmp_path).name == ".lock"


class TestRunBehaviour:
    def test_exit_codes(self, testdir):
        testdir.makepyfile(test_a="def test_a(): pass")
        assert testdir.runpytest("test_a.py").ret == 0
        testdir.makepyfile(test_b="def test_b(): assert 0")
        assert testdir.runpytest("test_b.py").ret == 1
        assert testdir.runpytest("test_a.py", "-k", "nomatch_zzz").ret == 5
        assert testdir.runpytest("--bogus-option").ret == 4
        testdir.makepyfile(test_c="def test_c(:\n")
        assert testdir.runpytest("test_c.py").ret == 2

    def test_assertion_rewrite_message(self, testdir):
        testdir.makepyfile("def test_a():\n    assert [1, 2] == [1, 3]\n")
        res = testdir.runpytest()
        res.stdout.fnmatch_lines(["*At index 1 diff*"])

    def test_addoption_and_ini(self, testdir):
        testdir.makeconftest(
            """
            def pytest_addoption(parser):
                parser.addoption("--flag", action="store_true", default=False)
                parser.addini("name", "doc", default="dflt")
            """
        )
        testdir.makepyfile(
            """
            def test_a(pytestconfig):
                assert pytestconfig.getoption("flag") is True
                assert pytestconfig.getini("name") == "fromini"
            """
        )
        testdir.makeini("[pytest]\nname = fromini\n")
        testdir.runpytest("--flag").assert_outcomes(passed=1)

    def test_capture_fixtures(self, capsys):
        print("out")
        assert capsys.readouterr().out == "out\n"
