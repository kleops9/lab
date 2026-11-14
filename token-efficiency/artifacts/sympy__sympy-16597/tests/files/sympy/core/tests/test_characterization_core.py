from sympy import (Add, Mul, Pow, Integer, Rational, Symbol, S, oo, Eq,
                   sympify)
from sympy.abc import x, y


def test_flatten_and_args():
    assert Add(x, x) == 2*x
    assert Mul(x, x) == x**2
    assert Pow(x, 2).as_base_exp() == (x, 2)
    assert Add.make_args(x + y + 1) == (1, x, y)


def test_numbers():
    assert Integer(2)**-1 == Rational(1, 2)
    assert oo + 1 == oo
    assert Integer(6).is_even is True
    assert S(0).is_zero is True


def test_assumptions():
    assert Symbol('a', positive=True).is_real is True
    assert x.is_real is None


def test_subs_and_free_symbols():
    assert x.subs(x, y) == y
    assert (x + y).free_symbols == {x, y}


def test_sympify_and_eq():
    assert sympify('2*x') == 2*x
    assert Eq(x, x) is S.true
    assert (S.true & False) is S.false
