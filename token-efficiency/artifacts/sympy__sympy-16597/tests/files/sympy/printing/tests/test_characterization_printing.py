from sympy import Rational, pretty, latex, srepr, sstr, ccode
from sympy.abc import x, y


def test_str():
    assert str(x**2 + 1/y) == 'x**2 + 1/y'
    assert sstr(Rational(1, 2)) == '1/2'


def test_latex():
    assert latex(x**2/y) == r'\frac{x^{2}}{y}'


def test_pretty():
    assert pretty(x/y, use_unicode=False) == 'x\n-\ny'


def test_srepr():
    assert srepr(x + 1) == "Add(Symbol('x'), Integer(1))"


def test_ccode():
    assert ccode(x**2) == 'pow(x, 2)'
