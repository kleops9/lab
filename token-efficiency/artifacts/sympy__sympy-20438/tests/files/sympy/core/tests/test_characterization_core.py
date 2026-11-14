from sympy import (Symbol, symbols, Integer, Rational, Float, S, oo, nan, zoo, I,
                   pi, E, sin, cos, exp, sqrt, Add, Mul, Pow, Function, Lambda,
                   Eq, Derivative, Subs, sympify, Basic, Tuple, Dict, Wild,
                   expand, factorial, Piecewise)
from sympy.core.numbers import igcd, ilcm, mod_inverse
from sympy.core.sympify import SympifyError
from sympy.core.cache import cacheit
from sympy.testing.pytest import raises

x, y, z = symbols('x y z')


def test_sympify_basic():
    assert sympify('1+2') == 3
    assert sympify('x**2') == x**2
    assert sympify(2) == S(2)
    assert isinstance(sympify(2), Integer)
    assert isinstance(sympify(1.5), Float)
    assert sympify('1/3') == Rational(1, 3)
    assert sympify([1, 'x']) == [1, x]
    assert sympify(None) is None
    raises(SympifyError, lambda: sympify('x +'))
    raises(SympifyError, lambda: sympify(object(), strict=True))


def test_sympify_string_edge():
    assert sympify('2*x') == Mul(2, x)
    assert sympify('Symbol("a")') == Symbol('a')
    assert sympify('x', locals={'x': 5}) == 5
    assert sympify('[1,2]') == [1, 2]


def test_add_flatten_and_ordering():
    assert x + x == 2*x
    assert x + 0 == x
    assert (x + y) + z == Add(x, y, z)
    assert Add(y, x).args == (x, y)
    assert Add() == 0
    assert oo + 1 == oo
    assert oo - oo is nan
    assert (x + 1).as_coeff_Add() == (1, x)
    assert Add(2, 3, x).args == (5, x)


def test_mul_flatten():
    assert x*x == x**2
    assert x*1 == x
    assert x*0 == 0
    assert Mul() == 1
    assert 2*x*3 == 6*x
    assert (2*x).as_coeff_Mul() == (2, x)
    assert S.Zero*oo is nan
    assert (x*y).as_two_terms() == (x, y)
    assert Mul(2, 3, evaluate=False).args == (2, 3)


def test_pow():
    assert x**0 == 1
    assert x**1 == x
    assert Pow(2, 3) == 8
    assert Pow(4, S.Half) == 2
    assert Pow(2, -1) == Rational(1, 2)
    assert (-1)**S.Half == I
    assert Pow(0, -1) is zoo
    assert (x**2)**3 == x**6
    assert sqrt(x) == Pow(x, S.Half)
    assert sqrt(8) == 2*sqrt(2)
    assert Pow(x, 2).as_base_exp() == (x, 2)
    assert (1/x).as_base_exp() == (x, -1)


def test_numbers():
    assert Rational(2, 4) == Rational(1, 2)
    assert Rational(1, 2).p == 1 and Rational(1, 2).q == 2
    assert Integer(5) + Rational(1, 2) == Rational(11, 2)
    assert Float('1.5') + 1 == Float(2.5)
    assert Integer(7) // 2 == 3
    assert Integer(7) % 3 == 1
    assert Rational(1, 3) < Rational(1, 2)
    assert igcd(12, 18) == 6
    assert ilcm(4, 6) == 12
    assert mod_inverse(3, 7) == 5
    assert Integer(10).is_even and Integer(7).is_odd
    assert S.Half.is_rational and pi.is_irrational
    assert S(0).is_zero and S(3).is_prime
    assert Rational(1, 0) is zoo


def test_symbol_assumptions():
    p = Symbol('p', positive=True)
    assert p.is_positive and p.is_real and p.is_nonzero
    assert p.is_negative is False
    assert x.is_positive is None
    assert Symbol('n', integer=True).is_real
    assert Symbol('e', even=True).is_integer
    assert (p + 1).is_positive
    assert (p*x).is_positive is None
    assert Symbol('a') != Symbol('a', real=True)
    assert Symbol('a') == Symbol('a')
    assert p.assumptions0['positive'] is True
    raises(TypeError, lambda: Symbol(1))


def test_subs_and_free_symbols():
    e = x**2 + y
    assert e.subs(x, 2) == y + 4
    assert e.subs({x: y, y: x}, simultaneous=True) == y**2 + x
    assert e.free_symbols == {x, y}
    assert e.xreplace({x: z}) == z**2 + y
    assert e.subs(y, x).subs(x, 1) == 2
    assert sin(x).subs(x, pi) == 0
    assert (x + y + z).subs(x + y, 5) == z + 5


def test_basic_api():
    e = sin(x + 1)
    assert e.func is sin
    assert e.args == (x + 1,)
    assert e.func(*e.args) == e
    assert e.has(x) and not e.has(y)
    assert e.atoms(Symbol) == {x}
    assert x.is_Symbol and Integer(1).is_Integer
    assert Basic(x, y).args == (x, y)
    assert sin(x).rewrite(exp) == (exp(I*x) - exp(-I*x))/(2*I)


def test_function_and_lambda():
    f = Function('f')
    assert f(x).func == f
    assert f(x).diff(x) == Derivative(f(x), x)
    assert f(1, 2).args == (1, 2)
    l = Lambda(x, x**2)
    assert l(3) == 9
    assert l.nargs == frozenset([1])
    assert Lambda((x, y), x + y)(1, 2) == 3
    raises(TypeError, lambda: l(1, 2))
    assert factorial(5) == 120
    assert sin(0) == 0 and cos(0) == 1 and exp(0) == 1


def test_diff_and_expand():
    assert (x**3).diff(x) == 3*x**2
    assert (x**3).diff(x, 2) == 6*x
    assert sin(x).diff(x) == cos(x)
    assert (x*y).diff(y) == x
    assert expand((x + 1)**2) == x**2 + 2*x + 1
    assert expand((x + y)**3).coeff(x**2*y) == 3
    assert Derivative(x**2, x).doit() == 2*x
    assert Subs(x + y, x, 2).doit() == y + 2


def test_relational_and_equality():
    assert Eq(x, x) is S.true
    assert Eq(1, 2) is S.false
    assert (x < y).func.__name__ == 'StrictLessThan'
    assert (x < y).reversed == (y > x)
    assert (Integer(1) < 2) is S.true
    raises(TypeError, lambda: bool(x < y))
    assert (x == y) is False
    assert Eq(x, y).lhs == x
    assert Eq(x, y).rhs == y


def test_containers_and_wild():
    t = Tuple(1, x)
    assert t[1] == x and len(t) == 2
    assert t + Tuple(2) == Tuple(1, x, 2)
    d = Dict({1: 2})
    assert d[1] == 2
    w = Wild('w')
    assert (x**2).match(w**2) == {w: x}
    assert (x + 1).match(w + 1) == {w: x}
    assert x.match(y) is None


def test_singletons_and_constants():
    assert S.Zero is Integer(0)
    assert S.One is Integer(1)
    assert S.NegativeOne == -1
    assert oo > 10**100
    assert -oo < 0
    assert S.Infinity.is_infinite and not S.Zero.is_infinite
    assert (pi > 3) is S.true
    assert str(E.evalf(5)) == '2.7183'


def test_cacheit():
    calls = []

    @cacheit
    def f(a):
        calls.append(a)
        return a*2
    assert f(2) == 4 and f(2) == 4
    # with caching disabled (SYMPY_USE_CACHE=no) f runs on every call
    assert calls in ([2], [2, 2])


def test_piecewise_core_use():
    p = Piecewise((1, x > 0), (2, True))
    assert p.subs(x, 1) == 1
    assert p.subs(x, -1) == 2
