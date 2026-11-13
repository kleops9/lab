"""Characterization tests for astropy.io.ascii (record current behaviour)."""
import io

import numpy as np
import pytest

from astropy.io import ascii
from astropy.io.ascii import core
from astropy.table import Table


def make_table():
    return Table({"a": [1, 2], "b": [2.5, 3.5], "c": ["x", "yy"]})


def write_str(fmt, **kwargs):
    out = io.StringIO()
    ascii.write(make_table(), out, format=fmt, **kwargs)
    return out.getvalue()


EXPECTED = {
    "rst": "= === ==\na   b  c\n= === ==\n1 2.5  x\n2 3.5 yy\n= === ==\n",
    "csv": "a,b,c\n1,2.5,x\n2,3.5,yy\n",
    "basic": "a b c\n1 2.5 x\n2 3.5 yy\n",
    "tab": "a\tb\tc\n1\t2.5\tx\n2\t3.5\tyy\n",
    "no_header": "1 2.5 x\n2 3.5 yy\n",
    "commented_header": "# a b c\n1 2.5 x\n2 3.5 yy\n",
    "fixed_width": "| a |   b |  c |\n| 1 | 2.5 |  x |\n| 2 | 3.5 | yy |\n",
    "fixed_width_two_line": "a   b  c\n- --- --\n1 2.5  x\n2 3.5 yy\n",
}


@pytest.mark.parametrize("fmt", sorted(EXPECTED))
def test_write_formats(fmt):
    assert write_str(fmt) == EXPECTED[fmt]


def test_write_ecsv_header():
    text = write_str("ecsv")
    lines = text.splitlines()
    assert lines[0] == "# %ECSV 1.0"
    assert "# - {name: a, datatype: int64}" in lines
    assert lines[-3:] == ["a b c", "1 2.5 x", "2 3.5 yy"]


def test_write_latex_and_html():
    latex = write_str("latex")
    assert "\\begin{tabular}{ccc}" in latex
    assert "1 & 2.5 & x \\\\" in latex
    html = write_str("html")
    assert "<th>a</th>" in html and "<td>yy</td>" in html


def test_write_ipac():
    lines = write_str("ipac").splitlines()
    assert lines[0].split("|")[1:4] == ["   a", "     b", "   c"]
    assert lines[1].split("|")[1:4] == ["long", "double", "char"]


def test_fixed_width_header_rows():
    text = write_str("fixed_width", header_rows=["name", "dtype"])
    assert text.splitlines()[:2] == [
        "|     a |       b |   c |",
        "| int64 | float64 | <U2 |",
    ]


def test_fast_writers_and_rst_reject_header_rows():
    with pytest.raises(TypeError, match="header_rows"):
        write_str("csv", header_rows=["name", "dtype"])
    with pytest.raises(TypeError, match="header_rows"):
        write_str("rst", header_rows=["name", "dtype"])


def test_rst_class_direct():
    out = io.StringIO()
    ascii.write(make_table(), out, Writer=ascii.RST)
    assert out.getvalue() == EXPECTED["rst"]


def test_rst_read_unbounded_last_column():
    text = "==  ===\n a   b\n==  ===\n 1   x y\n==  ===\n"
    t = ascii.read(text, format="rst")
    assert t.colnames == ["a", "b"]
    assert t["b"][0] == "x y"
    assert t["a"][0] == 1


def test_rst_roundtrip():
    t = ascii.read(EXPECTED["rst"], format="rst")
    assert t.colnames == ["a", "b", "c"]
    assert list(t["c"]) == ["x", "yy"]
    assert t["b"].dtype == np.float64


def test_read_guess_basic():
    t = ascii.read("a b\n1 2\n3 4")
    assert t.colnames == ["a", "b"]
    assert t["a"].dtype == np.int64


def test_read_csv_types():
    t = ascii.read("a,b\n1,x", format="csv")
    assert t["a"].dtype == np.int64
    assert t["b"].dtype.kind == "U"


def test_read_comment_skipped():
    assert ascii.read("# c\na b\n1 2").colnames == ["a", "b"]


def test_read_list_of_lines():
    t = ascii.read(["a b", "1 2"])
    assert len(t) == 1


def test_read_names_and_include_names():
    t = ascii.read("a b\n1 2\n3 4", names=["x", "y"], include_names=["y"])
    assert t.colnames == ["y"]


def test_read_converters():
    t = ascii.read("a b\n1 2\n3 4", converters={"a": float})
    assert t["a"].dtype == np.float64
    assert t["b"].dtype == np.int64


def test_read_fill_values():
    t = ascii.read("a b\n1 --", fill_values=("--", "0"), format="basic")
    assert t["b"].dtype == np.int64
    assert t["b"].mask[0]


def test_read_delimiter():
    t = ascii.read("a|b\n1|2", delimiter="|", format="basic")
    assert t.colnames == ["a", "b"]


def test_read_inconsistent_raises():
    with pytest.raises(core.InconsistentTableError):
        ascii.read("a b\n1", format="basic")


def test_read_guess_failure_message():
    with pytest.raises(core.InconsistentTableError, match="Unable to guess"):
        ascii.read("a b\n1", guess=True)


def test_format_registry():
    names = set(core.FORMAT_CLASSES)
    assert {"basic", "csv", "rst", "ecsv", "fixed_width", "ipac", "latex"} <= names


def test_table_read_write_connect():
    t = Table.read("a,b\n1,2", format="ascii.csv")
    assert t.colnames == ["a", "b"]
    out = io.StringIO()
    t.write(out, format="ascii.rst")
    assert out.getvalue().splitlines()[0] == "= ="


def test_get_reader_writer_objects():
    reader = ascii.get_reader(Reader=ascii.Basic)
    t = reader.read("a b\n1 2")
    assert t.colnames == ["a", "b"]
    assert type(ascii.get_writer(Writer=ascii.Csv)).__name__ == "FastCsv"
