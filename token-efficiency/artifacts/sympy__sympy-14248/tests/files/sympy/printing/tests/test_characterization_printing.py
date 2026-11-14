# -*- coding: utf-8 -*-
"""Characterization tests for sympy.printing (current behaviour)."""
from sympy import (symbols, sqrt, Rational, Matrix, Integral, Piecewise, Float,
                   Eq, pi, sin, Symbol)
from sympy.core.sympify import SympifyError
from sympy.printing import print_ccode
from sympy.printing.pretty import pretty
from sympy.printing.precedence import precedence
from sympy.printing.mathml import mathml
from sympy.printing.tree import tree
from sympy.printing.dot import dotprint
from sympy.printing.lambdarepr import lambdarepr
from sympy.printing.pycode import pycode
from sympy.printing.python import python
from sympy.printing.repr import srepr
from sympy.printing.latex import latex
from sympy.printing.str import sstr
from sympy.printing.ccode import ccode
from sympy.printing.fcode import fcode
from sympy.printing.jscode import jscode
from sympy.printing.julia import julia_code
from sympy.printing.octave import octave_code
from sympy.printing.mathematica import mathematica_code
from sympy.printing.rust import rust_code
from sympy.printing.rcode import rcode
from sympy.printing.glsl import glsl_code
from sympy.utilities.pytest import raises

x, y = symbols("x y")
e = x**2/y + sqrt(x)


def test_str_and_sstr():
    assert str(e) == "sqrt(x) + x**2/y"
    assert sstr(e, order="none") == "sqrt(x) + x**2/y"
    assert str([x, {y: 1}]) == "[x, {y: 1}]"
    assert str(Float(1.5, 20)) == "1.5000000000000000000"
    assert sstr(Eq(x, y)) == "Eq(x, y)"
    assert sstr(Rational(1, 2)*x) == "x/2"


def test_srepr_and_python():
    assert srepr(e) == (
        "Add(Pow(Symbol('x'), Rational(1, 2)), "
        "Mul(Pow(Symbol('x'), Integer(2)), Pow(Symbol('y'), Integer(-1))))")
    assert python(e) == (
        "x = Symbol('x')\ny = Symbol('y')\ne = sqrt(x) + x**2/y")


def test_latex():
    assert latex(e) == r"\sqrt{x} + \frac{x^{2}}{y}"
    assert latex(e, mode="inline") == r"$\sqrt{x} + x^{2} / y$"
    assert latex(Rational(1, 2), mode="equation*") == \
        r"\begin{equation*}\frac{1}{2}\end{equation*}"
    assert latex(Matrix([[x, 1], [y, 2]])) == \
        r"\left[\begin{matrix}x & 1\\y & 2\end{matrix}\right]"
    assert latex(Symbol("alpha_1")) == r"\alpha_{1}"
    assert latex(x**2, long_frac_ratio=1) == "x^{2}"


def test_pretty_unicode():
    assert pretty(e) == "      2\n     x \n√x + ──\n     y "
    assert pretty(x**2 + 1/y) == " 2   1\nx  + ─\n     y"
    assert pretty(Rational(1, 2)) == "1/2"
    assert pretty(Symbol("alpha"), use_unicode=True) == "α"
    assert pretty(Integral(x, (x, 0, 1))) == \
        "1     \n⌠     \n⎮ x dx\n⌡     \n0     "


def test_pretty_ascii_matrix():
    assert pretty(Matrix([[x, 1], [y, 2]]), use_unicode=False) == \
        "[x  1]\n[    ]\n[y  2]"


def test_code_printers():
    assert ccode(e) == "sqrt(x) + pow(x, 2)/y"
    assert fcode(e) == "      sqrt(x) + x**2/y"
    assert fcode(e, source_format="free") == "sqrt(x) + x**2/y"
    assert jscode(e) == "Math.sqrt(x) + Math.pow(x, 2)/y"
    assert julia_code(e) == "sqrt(x) + x.^2./y"
    assert octave_code(e) == "sqrt(x) + x.^2./y"
    assert mathematica_code(e) == "x^(1/2) + x^2/y"
    assert rust_code(e) == "x.sqrt() + x.powi(2)/y"
    assert rcode(e) == "sqrt(x) + x^2/y"
    assert glsl_code(e) == "sqrt(x) + pow(x, 2.0)/y"
    assert pycode(e) == "sqrt(x) + x**2/y"
    assert lambdarepr(e) == "sqrt(x) + x**2/y"


def test_ccode_details():
    assert ccode(e, assign_to="r") == "r = sqrt(x) + pow(x, 2)/y;"
    assert ccode(sin(x) + pi) == "sin(x) + M_PI"
    assert ccode(x**Rational(1, 3)) == "cbrt(x)"
    assert ccode(Piecewise((x, x > 0), (y, True))) == \
        "((x > 0) ? (\n   x\n)\n: (\n   y\n))"
    assert callable(print_ccode)


def test_ccode_bad_assign_to():
    with raises(AttributeError):
        ccode([x, y], assign_to="a")


def test_fcode_standard():
    assert fcode(x**2 + y, standard=95) == "      x**2 + y"


def test_mathml():
    assert mathml(e) == (
        "<apply><plus/><apply><root/><ci>x</ci></apply><apply><divide/>"
        "<apply><power/><ci>x</ci><cn>2</cn></apply><ci>y</ci></apply></apply>")
    assert mathml(x + 1, printer="presentation") == \
        "<mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow>"


def test_precedence():
    assert precedence(x + y) == 40
    assert precedence(x*y) == 50
    assert precedence(x**y) == 60


def test_tree_and_dot():
    assert tree(x + y) == (
        "Add: x + y\n+-Symbol: x\n| commutative: True\n"
        "+-Symbol: y\n  commutative: True\n")
    d = dotprint(x + y)
    assert d.startswith("digraph{")
    assert "Add" in d and "Symbol" in d
