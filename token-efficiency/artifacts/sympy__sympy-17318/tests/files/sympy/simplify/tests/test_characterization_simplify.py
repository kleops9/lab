"""Characterization tests for sympy.simplify: record current behaviour."""
from sympy import (
    symbols, sin, cos, sqrt, exp, log, Rational, Eq, gamma, factorial,
    binomial, besselj, cosh, hyper, Symbol, simplify, trigsimp, radsimp,
    powsimp, nsimplify, apart, fu, cse, logcombine, hypersimp, ratsimp,
    sqrtdenest, besselsimp, combsimp, posify, signsimp, separatevars,
    gammasimp, hyperexpand, denom, fraction, collect, exptrigsimp, count_ops)
from sympy.simplify.radsimp import rad_rationalize

x, y, z = symbols('x y z')


def test_simplify_basic():
    assert simplify(sin(x)**2 + cos(x)**2) == 1
    assert simplify(x/x) == 1
    assert simplify((x**2 - 1)/(x - 1)) == x + 1
    assert simplify(exp(x)*exp(y)) == exp(x + y)
    assert simplify(1/(x + 1) + 1/(x - 1)) == 2*x/(x**2 - 1)


def test_simplify_not_over_eager():
    # sqrt(x**2) is not |x| for a generic complex symbol
    assert simplify(sqrt(x**2)) == sqrt(x**2)
    p = Symbol('p', positive=True)
    assert simplify(sqrt(p**2)) == p


def test_simplify_containers_and_relationals():
    assert simplify([x/x, y]) == [1, y]
    assert simplify(Eq(x + x, 2)) == Eq(x, 1)


def test_trigsimp_and_fu():
    assert trigsimp(sin(x)**2 + cos(x)**2) == 1
    assert trigsimp(sin(x)*cos(y) + cos(x)*sin(y)) == sin(x + y)
    assert fu(sin(x)**2 + cos(x)**2) == 1
    assert exptrigsimp(exp(x) + exp(-x)) == 2*cosh(x)


def test_radsimp_and_friends():
    assert radsimp(1/(1 + sqrt(2))) == -1 + sqrt(2)
    assert rad_rationalize(1, 1 + sqrt(2)) == (-1 + sqrt(2), 1)
    assert sqrtdenest(sqrt(5 + 2*sqrt(6))) == sqrt(2) + sqrt(3)
    assert fraction(x/y) == (x, y)
    assert denom(1/x) == x


def test_powsimp_logcombine():
    assert powsimp(x**2*x**3) == x**5
    assert logcombine(log(x) + log(y), force=True) == log(x*y)
    # without force, generic symbols are left alone
    assert logcombine(log(x) + log(y)) == log(x) + log(y)


def test_rational_manipulation():
    assert ratsimp(1/x + 1/y) == (x + y)/(x*y)
    assert apart(1/(x*(x + 1))) == -1/(x + 1) + 1/x
    assert collect(x*y + x, x) == x*(y + 1)
    assert separatevars(x*y + x) == x*(y + 1)
    assert signsimp(-(x - y)) == -x + y


def test_nsimplify():
    assert nsimplify(0.5) == Rational(1, 2)
    assert nsimplify(sqrt(2) + 0.0) == sqrt(2)
    assert nsimplify(3.14159) == Rational(314159, 100000)


def test_gamma_comb_bessel_hyper():
    assert gammasimp(gamma(x + 1)/gamma(x)) == x
    assert combsimp(binomial(x + 1, 2)/binomial(x, 2)) == (x + 1)/(x - 1)
    assert hypersimp(factorial(x + 1)/factorial(x), x) == (x + 2)/(x + 1)
    assert besselsimp(besselj(-1, x)) == -besselj(1, x)
    assert hyperexpand(hyper([], [], x)) == exp(x)


def test_posify():
    expr, rep = posify(x)
    assert expr.is_positive
    assert rep == {expr: x}
    assert expr != x


def test_count_ops():
    assert count_ops(x + y*2) == 2
    assert count_ops(x) == 0


def test_cse():
    x0 = Symbol('x0')
    assert cse([x + y, (x + y)**2]) == ([(x0, x + y)], [x0, x0**2])
    assert cse(x + y) == ([], [x + y])
    r, e = cse([x + y, x + y + z], optimizations='basic')
    assert r == [(x0, x + y)]
    assert e == [x0, x0 + z]


def test_cse_roundtrip():
    exprs = [sin(x + y)*cos(x + y) + x + y, (x + y)**2 + z]
    reps, out = cse(exprs)
    for sym, val in reversed(reps):
        out = [b.subs(sym, val) for b in out]
    assert out == exprs
