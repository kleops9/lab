"""Characterization tests for pylint.config and pylint.lint."""
# pylint: disable=missing-function-docstring,protected-access
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

from pylint.config.find_default_config_files import (
    _cfg_has_config,
    _toml_has_config,
    find_default_config_files,
    find_pylintrc,
)
from pylint.lint import PyLinter, Run, fix_import_path
from pylint.lint.expand_modules import (
    _is_in_ignore_list_re,
    expand_modules,
    get_python_path,
)
from pylint.lint.utils import get_fatal_error_message, prepare_crash_report
from pylint.reporters import BaseReporter
from pylint.testutils import GenericTestReporter


@pytest.fixture(name="pkg")
def pkg_fixture(tmp_path: Path) -> Path:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "a.py").write_text("x = 1\n")
    (pkg / "skipme.py").write_text("")
    sub = pkg / "sub"
    sub.mkdir()
    (sub / "__init__.py").write_text("")
    (sub / "b.py").write_text("")
    return pkg


# ---- expand_modules ----------------------------------------------------


def test_get_python_path_stops_at_first_dir_without_init(pkg: Path) -> None:
    root = os.path.realpath(pkg.parent)
    assert get_python_path(str(pkg / "a.py")) == root
    assert get_python_path(str(pkg / "sub")) == root
    assert get_python_path(str(pkg.parent)) == root


def test_is_in_ignore_list_re_uses_match_not_search() -> None:
    assert _is_in_ignore_list_re("foo.py", [re.compile("fo")])
    assert not _is_in_ignore_list_re("foo.py", [re.compile("oo")])
    assert not _is_in_ignore_list_re("foo.py", [])


def test_expand_modules_package_includes_submodules(pkg: Path) -> None:
    result, errors = expand_modules([str(pkg)], [], [], [])
    assert not errors
    names = sorted(r["name"] for r in result)
    assert names == ["pkg", "pkg.a", "pkg.skipme", "pkg.sub.__init__", "pkg.sub.b"]
    top = result[0]
    assert top["name"] == "pkg"
    assert top["isarg"] is True
    assert top["path"].endswith("__init__.py")
    assert all(not r["isarg"] for r in result[1:])


def test_expand_modules_single_file(pkg: Path) -> None:
    result, errors = expand_modules([str(pkg / "a.py")], [], [], [])
    assert not errors
    assert len(result) == 1
    assert result[0]["name"] == "pkg.a"
    assert result[0]["isarg"] is True


def test_expand_modules_ignore_variants(pkg: Path) -> None:
    result, _ = expand_modules([str(pkg)], ["skipme.py"], [], [])
    assert "pkg.skipme" not in [r["name"] for r in result]
    result, _ = expand_modules([str(pkg)], [], [re.compile(r"b\.py")], [])
    assert "pkg.sub.b" not in [r["name"] for r in result]
    result, _ = expand_modules([str(pkg)], [], [], [re.compile(".*pkg.*")])
    assert result == []


def test_expand_modules_missing_file_reports_error() -> None:
    result, errors = expand_modules(["no_such_module_xyz"], [], [], [])
    assert result == []
    assert len(errors) == 1
    assert errors[0]["key"] == "fatal"
    assert errors[0]["mod"] == "no_such_module_xyz"


# ---- lint.utils --------------------------------------------------------


def test_fix_import_path_adds_and_restores_sys_path(pkg: Path) -> None:
    original = list(sys.path)
    with fix_import_path([str(pkg / "a.py")]):
        assert sys.path[0] == os.path.realpath(pkg.parent)
        assert sys.path[1:] == original
    assert sys.path == original


def test_prepare_crash_report_writes_file(tmp_path: Path) -> None:
    src = tmp_path / "mod.py"
    src.write_text("a = 1\n")
    crash = tmp_path / "crash.txt"
    try:
        raise ValueError("boom")
    except ValueError as ex:
        path = prepare_crash_report(ex, str(src), str(crash))
    assert path == crash
    text = crash.read_text(encoding="utf8")
    assert "ValueError: boom" in text
    assert "a = 1" in text
    assert "Traceback" in text


def test_get_fatal_error_message_mentions_template(tmp_path: Path) -> None:
    msg = get_fatal_error_message("f.py", tmp_path / "t.txt")
    assert "f.py" in msg
    assert str(tmp_path / "t.txt") in msg


# ---- find_default_config_files ----------------------------------------


def test_toml_and_cfg_has_config(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text("[tool.pylint.main]\njobs = 2\n")
    assert _toml_has_config(toml)
    toml.write_text("[tool.other]\n")
    assert not _toml_has_config(toml)
    cfg = tmp_path / "setup.cfg"
    cfg.write_text("[pylint.messages_control]\ndisable=C\n")
    assert _cfg_has_config(cfg)
    cfg.write_text("[flake8]\nx=1\n")
    assert not _cfg_has_config(cfg)


def test_find_default_config_files_in_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PYLINTRC", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    (tmp_path / "pylintrc").write_text("[MASTER]\n")
    (tmp_path / ".pylintrc").write_text("[MASTER]\n")
    found = [p.name for p in find_default_config_files()]
    assert {"pylintrc", ".pylintrc"} <= set(found)
    assert find_pylintrc() is not None


def test_find_default_config_files_env_var(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rc = tmp_path / "custom.rc"
    rc.write_text("")
    monkeypatch.setenv("PYLINTRC", str(rc))
    assert str(rc) in [str(p) for p in find_default_config_files()]


# ---- PyLinter ----------------------------------------------------------


def _linter() -> PyLinter:
    linter = PyLinter(reporter=GenericTestReporter())
    linter.disable("I")
    return linter


def test_pylinter_defaults() -> None:
    linter = _linter()
    assert linter.config.jobs == 1
    assert linter.config.persistent is True
    assert linter.current_name is None
    assert isinstance(linter.reporter, BaseReporter)


def test_pylinter_enable_disable_messages() -> None:
    linter = _linter()
    linter.load_default_plugins()
    assert linter.is_message_enabled("unused-import")
    linter.disable("unused-import")
    assert not linter.is_message_enabled("unused-import")
    linter.enable("unused-import")
    assert linter.is_message_enabled("unused-import")
    linter.disable("C")
    assert not linter.is_message_enabled("missing-function-docstring")


def test_pylinter_check_file_reports_messages(tmp_path: Path) -> None:
    f = tmp_path / "m.py"
    f.write_text("import os\n")
    linter = _linter()
    linter.load_default_plugins()
    linter.check([str(f)])
    ids = {m.msg_id for m in linter.reporter.messages}
    assert "W0611" in ids
    assert linter.stats.by_msg["unused-import"] == 1
    assert linter.msg_status & 4


def test_pylinter_missing_module_is_fatal() -> None:
    linter = _linter()
    linter.load_default_plugins()
    linter.check(["definitely_missing_mod"])
    assert [m.msg_id for m in linter.reporter.messages] == ["F0001"]
    assert linter.msg_status & 1


def test_pylinter_inline_disable(tmp_path: Path) -> None:
    f = tmp_path / "m.py"
    f.write_text("import os  # pylint: disable=unused-import\n")
    linter = _linter()
    linter.load_default_plugins()
    linter.check([str(f)])
    assert "W0611" not in {m.msg_id for m in linter.reporter.messages}


def test_pylinter_registers_checkers() -> None:
    linter = _linter()
    linter.load_default_plugins()
    names = linter.get_checker_names()
    assert "imports" in names
    assert linter.get_checkers()[0].name == "master"


# ---- Run ---------------------------------------------------------------


def test_run_exit_code_and_config(tmp_path: Path) -> None:
    f = tmp_path / "m.py"
    f.write_text("import os\n")
    run = Run(
        [str(f), "--disable=all", "--enable=unused-import", "--rcfile="],
        reporter=GenericTestReporter(),
        exit=False,
    )
    assert run.linter.msg_status == 4
    assert [m.msg_id for m in run.linter.reporter.messages] == ["W0611"]


def test_run_exits_with_status(tmp_path: Path) -> None:
    f = tmp_path / "m.py"
    f.write_text("import os\n")
    with pytest.raises(SystemExit) as exc:
        Run(
            [str(f), "--disable=all", "--enable=unused-import", "--rcfile="],
            reporter=GenericTestReporter(),
        )
    assert exc.value.code == 4


def test_run_no_args_prints_usage_and_exits_32(capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit) as exc:
        Run([], exit=True)
    assert exc.value.code == 32
    assert "usage: pylint" in capsys.readouterr().out


def test_run_rcfile_is_loaded(tmp_path: Path) -> None:
    rc = tmp_path / "rc"
    rc.write_text("[MESSAGES CONTROL]\ndisable=unused-import\n\n[FORMAT]\nmax-line-length=33\n")
    f = tmp_path / "m.py"
    f.write_text("import os\n")
    run = Run([str(f), f"--rcfile={rc}"], reporter=GenericTestReporter(), exit=False)
    assert run.linter.config.max_line_length == 33
    assert "W0611" not in {m.msg_id for m in run.linter.reporter.messages}
