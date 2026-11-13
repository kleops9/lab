"""Characterization tests for pylint.config and pylint.utils."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest

from pylint.config import argument as arg
from pylint.config.config_file_parser import _RawConfParser
from pylint.config.utils import _parse_rich_type_value, _preprocess_options
from pylint.config.exceptions import ArgumentPreprocessingError
from pylint.utils import utils as u
from pylint.utils.linterstats import LinterStats, merge_stats
from pylint.utils.pragma_parser import (
    InvalidPragmaError,
    PragmaRepresenter,
    UnRecognizedOptionError,
    parse_pragma,
)


# ---- utils.utils ----
def test_splitstrip():
    assert u._splitstrip("a, b, c   ,  4,,") == ["a", "b", "c", "4"]
    assert u._splitstrip("a;b", sep=";") == ["a", "b"]
    assert u._splitstrip("") == []


def test_unquote():
    assert u._unquote("'abc'") == "abc"
    assert u._unquote('"abc') == "abc"
    assert u._unquote("abc") == "abc"
    assert u._unquote("") == ""


def test_check_csv():
    assert u._check_csv("a,b") == ["a", "b"]
    lst = ["x, y"]
    assert u._check_csv(lst) is lst
    assert u._check_csv(("a",)) == ("a",)


def test_comment_and_rst():
    assert u._comment("a\n  b") == "# a\n# b"
    assert u.get_rst_title("Title", "=") == "Title\n=====\n"


def test_diff_string_and_cmp():
    assert u.cmp(1, 2) == -1 and u.cmp(2, 2) == 0 and u.cmp(3, 2) == 1
    assert u.diff_string(1, 1) == "="
    assert u.diff_string(1, 3) == "+2.00"
    assert u.diff_string(3, 1) == "-2.00"


def test_format_option_value():
    f = u._format_option_value
    assert f({"type": "py_version"}, (3, 9)) == "3.9"
    assert f({}, ["a", "b"]) == "a,b"
    assert f({}, {"a": 1}) == "a:1"
    assert f({}, re.compile("x+")) == "x+"
    assert f({"type": "yn"}, True) == "yes"
    assert f({"type": "yn"}, False) == "no"
    assert f({}, "  ") == "'  '"
    assert f({}, 5) == "5"


def test_format_section_deprecated(capsys):
    import io

    out = io.StringIO()
    with pytest.warns(DeprecationWarning):
        u.format_section(out, "sec", [("opt", {"default": 1}, 2)], doc="doc")
    assert out.getvalue().startswith("# doc\n[sec]\n")


# ---- pragma parser ----
def test_parse_pragma_simple():
    assert list(parse_pragma("disable=a-b, C0114")) == [
        PragmaRepresenter("disable", ["a-b", "C0114"])
    ]
    assert list(parse_pragma("disable=aa enable=bb")) == [
        PragmaRepresenter("disable", ["aa"]),
        PragmaRepresenter("enable", ["bb"]),
    ]


def test_parse_pragma_atomic():
    assert list(parse_pragma("skip-file")) == [PragmaRepresenter("skip-file", [])]
    assert list(parse_pragma("disable-all")) == [PragmaRepresenter("disable-all", [])]


def test_parse_pragma_errors():
    with pytest.raises(UnRecognizedOptionError):
        list(parse_pragma("foo"))
    with pytest.raises(InvalidPragmaError, match="not followed"):
        list(parse_pragma("disable="))
    with pytest.raises(InvalidPragmaError, match="= sign is missing"):
        list(parse_pragma("disable foo"))
    with pytest.raises(InvalidPragmaError, match="Missing keyword"):
        list(parse_pragma("=foo"))
    with pytest.raises(UnRecognizedOptionError, match="doesn't support"):
        list(parse_pragma("skip-file=foo"))


# ---- LinterStats ----
def test_linterstats_defaults():
    s = LinterStats()
    assert s.by_module == {} and s.by_msg == {}
    assert s.bad_names["klass"] == 0
    assert s.code_type_count["total"] == 0
    assert s.global_note == 0
    assert s.get_global_message_count("error") == 0


def test_linterstats_bad_names():
    s = LinterStats()
    s.increase_bad_name("class", 2)
    s.increase_bad_name("function", 1)
    assert s.get_bad_names("class") == 2
    assert s.bad_names["klass"] == 2
    assert s.get_bad_names("function") == 1
    with pytest.raises(ValueError):
        s.increase_bad_name("nope", 1)
    s.reset_bad_names()
    assert s.get_bad_names("class") == 0


def test_linterstats_messages_and_modules():
    s = LinterStats()
    s.init_single_module("m")
    s.increase_single_message_count("error", 2)
    s.increase_single_module_message_count("m", "error", 3)
    assert s.error == 2
    assert s.by_module["m"]["error"] == 3
    # getattr on a dict: always the default
    assert s.get_module_message_count("m", "error") == 0
    assert s.get_module_message_count("m", "bogus") == 0
    s.reset_message_count()
    assert s.error == 0
    assert s.by_module["m"]["error"] == 3


def test_linterstats_undocumented_and_node_count():
    s = LinterStats(node_count={"function": 1, "klass": 2, "method": 3, "module": 4})
    assert s.get_node_count("class") == 2
    assert s.get_node_count("module") == 4
    assert s.get_undocumented("class") == 0
    s.reset_node_count()
    assert s.get_node_count("function") == 0


def test_merge_stats():
    a, b = LinterStats(), LinterStats()
    a.increase_bad_name("argument", 1)
    b.increase_bad_name("argument", 2)
    a.by_msg = {"x": 1}
    b.by_msg = {"x": 2, "y": 1}
    a.error, b.error = 1, 4
    a.init_single_module("m")
    m = merge_stats([a, b])
    assert m.bad_names["argument"] == 3
    assert m.by_msg == {"x": 3, "y": 1}
    assert m.error == 5
    assert "m" in m.by_module
    assert merge_stats([]).error == 0


# ---- argument transformers ----
def test_transformers():
    assert arg._csv_transformer("a, b") == ["a", "b"]
    assert arg._yn_transformer("YES") is True
    assert arg._yn_transformer("false") is False
    with pytest.raises(argparse.ArgumentTypeError):
        arg._yn_transformer("maybe")
    assert arg._non_empty_string_transformer("'x'") == "x"
    with pytest.raises(argparse.ArgumentTypeError):
        arg._non_empty_string_transformer("")
    assert arg._py_version_transformer("3.9") == (3, 9)
    assert arg._py_version_transformer("3,10") == (3, 10)
    with pytest.raises(argparse.ArgumentTypeError):
        arg._py_version_transformer("x.y")
    assert arg._regex_transformer("a+").pattern == "a+"
    with pytest.raises(argparse.ArgumentTypeError):
        arg._regex_transformer("(")
    assert [p.pattern for p in arg._regexp_csv_transfomer("a,b")] == ["a", "b"]
    assert arg._confidence_transformer("") == arg.interfaces.CONFIDENCE_LEVEL_NAMES
    with pytest.raises(argparse.ArgumentTypeError):
        arg._confidence_transformer("BOGUS")


def test_path_transformer(monkeypatch):
    monkeypatch.setenv("CHAR_VAR", "zz")
    assert arg._path_transformer("$CHAR_VAR/x") == "zz/x"


def test_glob_paths(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.py").write_text("")
    res = arg._glob_paths_csv_transformer(f"{tmp_path}/*.py")
    assert sorted(res) == [str(tmp_path / "a.py"), str(tmp_path / "b.py")]


# ---- config parsing ----
def test_parse_rich_type_value():
    assert _parse_rich_type_value(["a", ["b", 1]]) == "a,b,1"
    assert _parse_rich_type_value(re.compile("x")) == "x"
    assert _parse_rich_type_value({"a": 1}) == "a:1"
    assert _parse_rich_type_value(True) == "True"


def test_parse_toml(tmp_path: Path):
    f = tmp_path / "p.toml"
    f.write_text(
        '[tool.pylint.main]\njobs = 2\n[tool.pylint.messages_control]\n'
        'disable = ["a", "b"]\n'
    )
    content, opts = _RawConfParser.parse_toml_file(f)
    assert content == {"jobs": "2", "disable": "a,b"}
    assert opts == ["--jobs", "2", "--disable", "a,b"]


def test_parse_toml_without_pylint(tmp_path: Path):
    f = tmp_path / "p.toml"
    f.write_text("[tool.other]\nx = 1\n")
    assert _RawConfParser.parse_toml_file(f) == ({}, [])


def test_parse_ini(tmp_path: Path):
    f = tmp_path / "rc"
    f.write_text("[MAIN]\njobs = 2 # c\n")
    content, opts = _RawConfParser.parse_ini_file(f)
    assert content == {"jobs": "2"}
    assert opts == ["--jobs", "2"]


def test_parse_setup_cfg_only_pylint_sections(tmp_path: Path):
    d = tmp_path / "setup.cfg"
    d.write_text("[flake8]\nx = 1\n[pylint.main]\njobs = 3\n")
    content, _ = _RawConfParser.parse_ini_file(d)
    assert content == {"jobs": "3"}


def test_parse_config_file_none_and_missing(tmp_path, capsys):
    assert _RawConfParser.parse_config_file(None, verbose=True) == ({}, [])
    assert "No config file found" in capsys.readouterr().err
    with pytest.raises(OSError, match="doesn't exist"):
        _RawConfParser.parse_config_file(tmp_path / "nope.toml", verbose=False)


# ---- preprocess ----
class _FakeRun:
    verbose = False


def test_preprocess_options_passthrough_and_verbose():
    run = _FakeRun()
    assert _preprocess_options(run, ["a.py", "--disable=x"]) == ["a.py", "--disable=x"]
    run2 = type("R", (), {})()
    assert _preprocess_options(run2, ["--verbose", "f.py"]) == ["f.py"]
    assert run2._is_pylint_config is False if hasattr(run2, "_is_pylint_config") else True


def test_preprocess_options_errors():
    with pytest.raises(ArgumentPreprocessingError, match="expects a value"):
        _preprocess_options(_FakeRun(), ["--rcfile"])
    with pytest.raises(ArgumentPreprocessingError, match="doesn't expect"):
        _preprocess_options(_FakeRun(), ["--verbose=1"])
