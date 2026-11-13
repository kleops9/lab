"""Characterization tests for pylint.lint (current behaviour, not a spec)."""

# pylint: disable=missing-function-docstring,protected-access
from __future__ import annotations

import os
import pickle
import re
import sys
from pathlib import Path

import pytest

from pylint.lint import PyLinter, Run, caching, fix_import_path
from pylint.lint.expand_modules import (
    _is_in_ignore_list_re,
    expand_modules,
    get_python_path,
)
from pylint.lint.utils import get_fatal_error_message, prepare_crash_report
from pylint.reporters import BaseReporter
from pylint.utils import LinterStats


@pytest.fixture(name="pkg")
def pkg_fixture(tmp_path: Path) -> Path:
    pkg = tmp_path / "mypkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "a.py").write_text("x = 1\n")
    (pkg / "skipme.py").write_text("y = 2\n")
    return pkg


# ---- caching ----


def test_pdata_path_sanitises_parts(tmp_path: Path) -> None:
    path = caching._get_pdata_path(Path("a/b c"), 3, tmp_path)
    assert path == tmp_path / "a_b c_3.stats"
    path = caching._get_pdata_path(Path("/x/y"), 1, tmp_path)
    assert path.parent == tmp_path
    assert path.name.endswith("x_y_1.stats")


def test_load_results_missing_returns_none(tmp_path: Path) -> None:
    assert caching.load_results("nothing", tmp_path) is None


def test_load_results_roundtrip(tmp_path: Path) -> None:
    stats = LinterStats()
    stats.statement = 7
    data_file = caching._get_pdata_path(Path("base"), 1, tmp_path)
    data_file.write_bytes(pickle.dumps(stats))
    loaded = caching.load_results("base", tmp_path)
    assert isinstance(loaded, LinterStats)
    assert loaded.statement == 7


def test_load_results_corrupt_or_wrong_type(tmp_path: Path) -> None:
    data_file = caching._get_pdata_path(Path("base"), 1, tmp_path)
    data_file.write_bytes(b"not a pickle")
    assert caching.load_results("base", tmp_path) is None
    data_file.write_bytes(pickle.dumps({"old": "cache"}))
    with pytest.warns(UserWarning, match="old pylint cache"):
        assert caching.load_results("base", tmp_path) is None


def test_save_results_writes_into_default_home_not_given_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Quirk: the data file path ignores the ``pylint_home`` argument.
    default_home = tmp_path / "default"
    default_home.mkdir()
    monkeypatch.setattr(
        caching,
        "_get_pdata_path",
        lambda base, recurs, pylint_home=default_home: default_home / "f.stats",
    )
    given = tmp_path / "given"
    caching.save_results(LinterStats(), "base", given)
    assert given.is_dir()
    assert list(given.iterdir()) == []
    assert (default_home / "f.stats").exists()


# ---- expand_modules ----


def test_is_in_ignore_list_re() -> None:
    pats = [re.compile("foo"), re.compile("b.r")]
    assert _is_in_ignore_list_re("foobaz", pats)
    assert _is_in_ignore_list_re("bar", pats)
    assert not _is_in_ignore_list_re("xfoo", pats)  # match, not search
    assert not _is_in_ignore_list_re("x", [])


def test_get_python_path(pkg: Path, tmp_path: Path) -> None:
    assert get_python_path(str(pkg / "a.py")) == str(tmp_path)
    assert get_python_path(str(pkg)) == str(tmp_path)
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "m.py").write_text("")
    assert get_python_path(str(plain / "m.py")) == str(plain)


def test_expand_package_directory(pkg: Path) -> None:
    result, errors = expand_modules([str(pkg)], [], [], [])
    assert not errors
    by_name = {r["name"]: r for r in result}
    assert set(by_name) == {"mypkg", "mypkg.a", "mypkg.skipme"}
    assert by_name["mypkg"]["isarg"] is True
    assert by_name["mypkg"]["path"] == str(pkg / "__init__.py")
    assert by_name["mypkg.a"]["isarg"] is False
    assert by_name["mypkg.a"]["basename"] == "mypkg"


def test_expand_single_file(pkg: Path) -> None:
    result, errors = expand_modules([str(pkg / "a.py")], [], [], [])
    assert not errors
    assert result == [
        {
            "path": str(pkg / "a.py"),
            "name": "mypkg.a",
            "isarg": True,
            "basepath": str(pkg / "a.py"),
            "basename": "mypkg.a",
        }
    ]


def test_expand_ignore_variants(pkg: Path) -> None:
    def names(res) -> set:  # type: ignore[no-untyped-def]
        return {r["name"] for r in res[0]}

    expected = {"mypkg", "mypkg.a"}
    assert names(expand_modules([str(pkg)], ["skipme.py"], [], [])) == expected
    assert names(expand_modules([str(pkg)], [], [re.compile("skip")], [])) == expected
    assert (
        names(expand_modules([str(pkg)], [], [], [re.compile(".*skipme")]))
        == expected
    )
    assert expand_modules([str(pkg)], ["mypkg"], [], []) == ([], [])


def test_expand_unknown_module_is_fatal_error() -> None:
    result, errors = expand_modules(["no_such_module_xyz"], [], [], [])
    assert result == []
    assert len(errors) == 1
    assert errors[0]["key"] == "fatal"
    assert errors[0]["mod"] == "no_such_module_xyz"
    assert isinstance(errors[0]["ex"], ImportError)


def test_expand_dotted_module_name(pkg: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(pkg.parent))
    result, errors = expand_modules(["mypkg.a"], [], [], [])
    assert not errors
    assert [r["name"] for r in result] == ["mypkg.a"]


# ---- utils ----


def test_fix_import_path_restores_sys_path(pkg: Path) -> None:
    before = list(sys.path)
    with fix_import_path([str(pkg / "a.py"), str(pkg)]):
        assert sys.path[0] == str(pkg.parent)
        assert sys.path[1:] == before  # duplicates are skipped
    assert sys.path == before


def test_fix_import_path_restores_on_error(pkg: Path) -> None:
    before = list(sys.path)
    with pytest.raises(RuntimeError):
        with fix_import_path([str(pkg)]):
            raise RuntimeError
    assert sys.path == before


def test_get_fatal_error_message() -> None:
    msg = get_fatal_error_message("f.py", Path("/tmp/t.txt"))
    assert msg.startswith("Fatal error while checking 'f.py'.")
    assert "'/tmp/t.txt'" in msg


def test_prepare_crash_report(tmp_path: Path) -> None:
    src = tmp_path / "crash.py"
    src.write_text("a = 1\n")
    out = tmp_path / "report.txt"
    try:
        raise ValueError("boom")
    except ValueError as ex:
        path = prepare_crash_report(ex, str(src), str(out))
    assert path == out
    text = out.read_text(encoding="utf8")
    assert "boom" in text
    assert "a = 1" in text
    assert "ValueError" in text


# ---- PyLinter / Run ----


class _Collect(BaseReporter):
    def _display(self, layout) -> None:  # type: ignore[no-untyped-def]
        pass


def test_linter_check_reports_messages(tmp_path: Path) -> None:
    f = tmp_path / "bad.py"
    f.write_text("import os\n")
    linter = PyLinter()
    linter.reporter = _Collect()
    linter.load_default_plugins()
    linter.disable("all")
    linter.enable("unused-import")
    linter.check([str(f)])
    assert [m.msg_id for m in linter.reporter.messages] == ["W0611"]
    assert linter.msg_status == 4
    assert linter.stats.by_msg == {"unused-import": 1}


def test_linter_clean_file_status_zero(tmp_path: Path) -> None:
    f = tmp_path / "ok.py"
    f.write_text('"""Doc."""\n')
    linter = PyLinter()
    linter.reporter = _Collect()
    linter.load_default_plugins()
    linter.check([str(f)])
    assert linter.msg_status == 0
    assert linter.reporter.messages == []


def test_linter_is_message_enabled_after_disable() -> None:
    linter = PyLinter()
    linter.load_default_plugins()
    assert linter.is_message_enabled("unused-import")
    linter.disable("unused-import")
    assert not linter.is_message_enabled("unused-import")
    linter.enable("unused-import")
    assert linter.is_message_enabled("W0611")


def test_run_exit_codes(tmp_path: Path) -> None:
    f = tmp_path / "bad.py"
    f.write_text("import os\n")
    with pytest.raises(SystemExit) as exc:
        Run(["--disable=all", "--enable=unused-import", str(f)], exit=True)
    assert exc.value.code == 4
    run = Run(["--disable=all", str(f)], exit=False)
    assert run.linter.msg_status == 0


def test_run_no_args_exits_32(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        Run([])
    assert exc.value.code == 32
    assert "usage: pylint" in capsys.readouterr().out


def test_run_version_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        Run(["--version"])
    assert exc.value.code == 0
    assert "pylint" in capsys.readouterr().out


def test_expand_relative_path(pkg: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(pkg.parent)
    result, _ = expand_modules(["mypkg"], [], [], [])
    assert result[0]["name"] == "mypkg"
    assert os.path.normpath(result[0]["path"]) == os.path.join("mypkg", "__init__.py")
