"""Characterization tests for _pytest.config, outcomes, monkeypatch, recwarn, pathlib, compat."""
import os
import sys
import warnings

import pytest
from _pytest.config import _prepareconfig
from _pytest.config import get_config
from _pytest.config import PytestPluginManager
from _pytest.main import ExitCode
from _pytest.config.argparsing import Parser
from _pytest.config.exceptions import UsageError
from _pytest.config.findpaths import get_common_ancestor
from _pytest.config.findpaths import getcfg
from _pytest.outcomes import Exit
from _pytest.outcomes import Failed
from _pytest.outcomes import Skipped
from _pytest.outcomes import XFailed


@pytest.fixture(autouse=True)
def _no_plugin_autoload(monkeypatch):
    # third-party pytest11 plugins (e.g. typeguard) can break in-process configs
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")


def test_exitcode_values():
    assert [int(c) for c in ExitCode] == [0, 1, 2, 3, 4, 5]
    assert ExitCode.OK == 0
    assert ExitCode.NO_TESTS_COLLECTED == 5


class TestParser:
    def test_addoption_and_parse(self):
        p = Parser()
        p.addoption("--foo", action="store_true", default=False)
        p.addoption("--num", type=int, default=3)
        ns = p.parse(["--foo"])
        assert ns.foo is True
        assert ns.num == 3

    def test_groups_are_reused(self):
        p = Parser()
        g = p.getgroup("mygroup", "desc")
        assert p.getgroup("mygroup") is g
        g.addoption("--x", dest="x", default="a")
        assert p.parse([]).x == "a"

    def test_unknown_option_is_usage_error(self):
        p = Parser()
        with pytest.raises(UsageError):
            p.parse(["--nonexistent"])

    def test_positional_args_collected(self):
        p = Parser()
        ns = p.parse(["a", "b"])
        assert ns.file_or_dir == ["a", "b"]

    def test_parse_known_args(self):
        p = Parser()
        p.addoption("--foo", action="store_true")
        ns, rest = p.parse_known_and_unknown_args(["--foo", "--bar"])
        assert ns.foo and rest == ["--bar"]

    def test_duplicate_option_raises(self):
        p = Parser()
        p.addoption("--foo")
        with pytest.raises(ValueError):
            p.addoption("--foo")

    def test_addini_and_getini_defaults(self, testdir, monkeypatch):
        config = testdir.parseconfig()
        config._parser.addini("lst", "a list", type="args", default="a b")
        config._parser.addini("flag", "a flag", type="bool")
        config._parser.addini("plain", "plain")
        assert config.getini("lst") == "a b"
        assert config.getini("flag") == []
        assert config.getini("plain") == ""

    def test_addini_bad_type(self):
        with pytest.raises(AssertionError):
            Parser().addini("x", "help", type="bogus")


class TestConfig:
    def test_get_config_defaults(self):
        config = get_config()
        assert config.option.verbose == 0
        assert config.getoption("nonexistent", default="d") == "d"
        with pytest.raises(ValueError):
            config.getoption("nonexistent")

    def test_prepareconfig_parses_options(self):
        config = _prepareconfig(["-v", "-x", "--maxfail=3"])
        assert config.option.verbose == 1
        assert config.getoption("maxfail") == 3

    def test_ini_file_values(self, testdir):
        testdir.makeini("[pytest]\nminversion = 3.0\naddopts = -v\nxfail_strict = true\n")
        config = testdir.parseconfig()
        assert config.option.verbose == 1
        assert config.getini("xfail_strict") is True
        assert config.inifile.basename == "tox.ini"
        assert config.rootdir == testdir.tmpdir

    def test_unknown_ini_key_raises(self, testdir):
        config = testdir.parseconfig()
        with pytest.raises(ValueError):
            config.getini("does_not_exist")

    def test_minversion_too_high(self, testdir):
        testdir.makeini("[pytest]\nminversion = 99.0\n")
        with pytest.raises(pytest.UsageError):
            testdir.parseconfig()

    def test_invalid_option_exits_with_usage_error(self, testdir):
        result = testdir.runpytest("--no-such-option")
        assert result.ret == ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(["*unrecognized arguments*"])

    def test_linelist_ini_via_conftest(self, testdir):
        testdir.makeconftest(
            "def pytest_addoption(parser):\n"
            "    parser.addini('myopt', 'h', type='linelist')\n"
        )
        testdir.makeini("[pytest]\nmyopt =\n  a\n  b\n")
        assert testdir.parseconfig().getini("myopt") == ["a", "b"]


class TestPluginManager:
    def test_register_and_get_plugin(self):
        pm = PytestPluginManager()
        plug = object()
        pm.register(plug, name="myplug")
        assert pm.get_plugin("myplug") is plug
        assert pm.is_registered(plug)
        pm.unregister(plug)
        assert pm.get_plugin("myplug") is None

    def test_double_register_raises(self):
        pm = PytestPluginManager()
        plug = object()
        pm.register(plug, name="p")
        with pytest.raises(ValueError):
            pm.register(plug, name="p")

    def test_consider_preparse_dash_p(self):
        pm = PytestPluginManager()
        pm.consider_preparse(["-p", "no:cacheprovider"])
        assert pm.get_plugin("cacheprovider") is None
        assert pm.is_blocked("cacheprovider")

    def test_import_plugin_unknown_module(self):
        pm = PytestPluginManager()
        with pytest.raises(ImportError):
            pm.import_plugin("no_such_plugin_module_xyz")


class TestFindPaths:
    def test_getcfg_tox_ini(self, tmpdir):
        f = tmpdir.join("tox.ini")
        f.write("[pytest]\naddopts = -q\n")
        root, inifile, ini = getcfg([tmpdir])
        assert (root, inifile) == (tmpdir, f)
        assert ini["addopts"] == "-q"

    def test_getcfg_setup_cfg_without_section(self, tmpdir):
        tmpdir.join("setup.cfg").write("[metadata]\nname=x\n")
        assert getcfg([tmpdir]) == (None, None, None)

    def test_getcfg_pytest_ini_wins_even_if_empty(self, tmpdir):
        tmpdir.join("pytest.ini").write("")
        rootdir, inifile, ini = getcfg([tmpdir])
        assert inifile.basename == "pytest.ini" and ini == {}

    def test_common_ancestor(self, tmpdir):
        a = tmpdir.ensure("a", dir=1)
        b = tmpdir.ensure("b", dir=1)
        assert get_common_ancestor([a, b]) == tmpdir
        assert get_common_ancestor([a]) == a
        f = a.ensure("f.py")
        assert get_common_ancestor([f]) == a


class TestOutcomes:
    def test_exceptions_hierarchy(self):
        assert issubclass(Skipped, BaseException)
        assert not issubclass(Skipped, Exception)
        assert not issubclass(Failed, Exception)
        assert issubclass(XFailed, Failed)
        assert issubclass(Exit, BaseException)

    def test_fail_skip_exit_xfail(self):
        with pytest.raises(Failed) as ei:
            pytest.fail("boom")
        assert ei.value.msg == "boom"
        assert ei.value.pytrace is True
        with pytest.raises(Failed) as ei:
            pytest.fail("boom", pytrace=False)
        assert ei.value.pytrace is False
        with pytest.raises(Skipped) as ei:
            pytest.skip("why")
        assert ei.value.allow_module_level is False
        with pytest.raises(Exit) as ei:
            pytest.exit("bye", returncode=7)
        assert ei.value.returncode == 7
        with pytest.raises(XFailed):
            pytest.xfail("x")

    def test_importorskip(self):
        assert pytest.importorskip("os") is os
        with pytest.raises(Skipped):
            pytest.importorskip("no_such_module_xyz")
        with pytest.raises(Skipped):
            pytest.importorskip("os", minversion="999")

    def test_failed_str_is_msg(self):
        assert str(Failed("m")) == "m"


class TestMonkeyPatch:
    def test_setattr_undo(self):
        from _pytest.monkeypatch import MonkeyPatch

        class A:
            x = 1

        mp = MonkeyPatch()
        mp.setattr(A, "x", 2)
        assert A.x == 2
        mp.undo()
        assert A.x == 1

    def test_setattr_missing_raises_unless_not_raising(self, monkeypatch):
        class A:
            pass

        with pytest.raises(AttributeError):
            monkeypatch.setattr(A, "nope", 1)
        monkeypatch.setattr(A, "nope", 1, raising=False)
        assert A.nope == 1

    def test_dotted_name_setattr(self, monkeypatch):
        monkeypatch.setattr("os.sep", "!")
        assert os.sep == "!"

    def test_setenv_delenv(self, monkeypatch):
        with pytest.warns(pytest.PytestWarning, match="converted to str"):
            monkeypatch.setenv("CHAR_X", 5)
        assert os.environ["CHAR_X"] == "5"
        monkeypatch.delenv("CHAR_X")
        assert "CHAR_X" not in os.environ
        with pytest.raises(KeyError):
            monkeypatch.delenv("CHAR_X")
        monkeypatch.delenv("CHAR_X", raising=False)

    def test_setitem_delitem(self, monkeypatch):
        d = {"a": 1}
        monkeypatch.setitem(d, "a", 2)
        monkeypatch.setitem(d, "b", 3)
        monkeypatch.delitem(d, "a")
        monkeypatch.undo()
        assert d == {"a": 1}

    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    def test_syspath_prepend(self, monkeypatch, tmpdir):
        monkeypatch.syspath_prepend(str(tmpdir))
        assert sys.path[0] == str(tmpdir)

    def test_context(self):
        from _pytest.monkeypatch import MonkeyPatch

        with MonkeyPatch().context() as m:
            m.setattr(os, "sep", "?")
        assert os.sep != "?"


class TestRecwarn:
    def test_warns_match_and_fail(self):
        with pytest.warns(UserWarning, match="hel+o"):
            warnings.warn("hello", UserWarning)
        with pytest.raises(Failed):
            with pytest.warns(UserWarning):
                pass

    def test_recwarn_records(self, recwarn):
        warnings.warn("w1", DeprecationWarning)
        assert len(recwarn) == 1
        w = recwarn.pop(DeprecationWarning)
        assert str(w.message) == "w1"
        assert len(recwarn) == 0

    def test_deprecated_call(self):
        with pytest.deprecated_call():
            warnings.warn("old", PendingDeprecationWarning)
        with pytest.raises(Failed):
            with pytest.deprecated_call():
                pass


class TestCompatAndPathlib:
    def test_getfuncargnames(self):
        from _pytest.compat import getfuncargnames

        def f(a, b, c=1):
            pass

        class K:
            def m(self, x, y=2):
                pass

        assert getfuncargnames(f) == ("a", "b")
        assert getfuncargnames(K.m, cls=K) == ("x",)

    def test_safe_getattr_and_isclass(self):
        from _pytest.compat import safe_getattr, safe_isclass

        class Bad:
            def __getattr__(self, n):
                raise RuntimeError

        assert safe_getattr(Bad(), "x", "dflt") == "dflt"
        assert safe_isclass(int) and not safe_isclass(1)

    def test_pathlib_helpers(self, tmp_path):
        from _pytest.pathlib import ensure_reset_dir, make_numbered_dir, parts

        d = make_numbered_dir(root=tmp_path, prefix="pre")
        assert d.name == "pre0"
        assert make_numbered_dir(root=tmp_path, prefix="pre").name == "pre1"
        (d / "f").write_text("x")
        ensure_reset_dir(d)
        assert list(d.iterdir()) == []
        assert parts("/a/b") == {"/", "/a", "/a/b"}
