from sympy import (Symbol, Add, Mul, Pow, Rational, Integer, sqrt, S, oo, nan,
                   Basic, Dummy, Wild, sin, cos, Eq)
from sympy.abc import x, y


def test_add_mul_flatten():
    assert Add(x, x) == 2*x
    assert Mul(x, x) == x**2
    assert Add(x, -x) == 0
    assert set((x + y).args) == {x, y}
    assert Mul(2, 3) == 6


def test_rational_and_integer():
    assert Rational(3, 6) == Rational(1, 2)
    assert Rational(1, 2) + Rational(1, 3) == Rational(5, 6)
    assert isinstance(Integer(3), Integer)
    assert S(1)/0 == S.ComplexInfinity
    assert sqrt(8) == 2*sqrt(2)


def test_symbol_assumptions():
    a = Symbol('a', positive=True)
    assert a.is_real is True
    assert a.is_negative is False
    assert x.is_real is None
    assert Symbol('x') == x
    assert Dummy('x') != Dummy('x')


def test_subs_and_free_symbols():
    e = x**2 + y
    assert e.subs(x, 2) == y + 4
    assert e.subs({x: 1, y: 2}) == 3
    assert e.free_symbols == {x, y}


def test_infinity_nan():
    assert oo + 1 == oo
    assert oo - oo is nan
    assert S.Zero*oo is nan


def test_basic_tree_ops():
    e = sin(x) + cos(y)
    assert e.has(sin)
    assert e.atoms(Symbol) == {x, y}
    assert e.func == Add
    assert e.replace(sin, cos) == cos(x) + cos(y)
    assert Basic(x).args == (x,)


def test_wild_match():
    w = Wild('w')
    assert (x**2).match(w**2) == {w: x}


def test_eq_and_pow():
    assert Eq(x, x) is S.true
    assert Pow(x, 0) == 1
    assert sqrt(x**2) != x
