"""Characterization tests for sympy.stats (record current behaviour)."""
import warnings
from functools import wraps

from sympy import Eq, Rational, S, Symbol, simplify, sqrt, exp, pi
from sympy.stats import (
    Normal, Die, Coin, Bernoulli, Binomial, Poisson, Exponential, Uniform,
    Geometric, E, P, variance, std, covariance, correlation, skewness,
    density, cdf, where, given, moment, sample, sample_iter, pspace,
    random_symbols)
from sympy.stats.rv import RandomSymbol
from sympy.stats.crv_types import NormalDistribution


def _quiet(f):
    # the core still raises DeprecationWarning (collections ABCs), which the
    # sympy test runner turns into errors
    @wraps(f)
    def wrapper():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            f()
    return wrapper


@_quiet
def test_normal_basics():
    X = Normal('X', 0, 1)
    assert isinstance(X, RandomSymbol)
    assert E(X) == 0
    assert variance(X) == 1
    assert std(X) == 1
    assert skewness(X) == 0
    assert covariance(X, X) == 1
    assert correlation(X, 2*X) == 1
    assert P(X > 0) == S.Half
    assert cdf(X)(0) == S.Half
    assert simplify(density(X)(1) - sqrt(2)*exp(-S.Half)/(2*sqrt(pi))) == 0
    assert isinstance(pspace(X).distribution, NormalDistribution)


@_quiet
def test_normal_moments_and_conditions():
    X = Normal('X', 0, 1)
    assert moment(X, 2) == 1
    assert E(X**2) == 1
    assert E(X, X > 0) == sqrt(2)/sqrt(pi)
    assert P(X < 0, X < 0) == 1
    assert P(X > 0, X > 1) == 1


@_quiet
def test_density_of_function_of_rv():
    X = Normal('X', 0, 1)
    x = Symbol('x', positive=True)
    assert density(X**2)(x) == sqrt(2)*exp(-x/2)/(2*sqrt(pi)*sqrt(x))


@_quiet
def test_die():
    D = Die('D', 6)
    assert E(D) == Rational(7, 2)
    assert variance(D) == Rational(35, 12)
    assert P(D > 3) == S.Half
    assert P(Eq(D, 3)) == Rational(1, 6)
    assert density(D).dict == {i: Rational(1, 6) for i in range(1, 7)}
    assert E(D**2) == Rational(91, 6)
    assert P((D > 1) & (D < 4)) == Rational(1, 3)
    assert P(Eq(D, 1) | Eq(D, 2)) == Rational(1, 3)


@_quiet
def test_die_cdf_where_given():
    D = Die('D', 6)
    assert cdf(D) == {1: Rational(1, 6), 2: Rational(1, 3), 3: S.Half,
                      4: Rational(2, 3), 5: Rational(5, 6), 6: 1}
    assert where(D > 4).set == {5, 6}
    assert E(given(D, D > 4)) == Rational(11, 2)


@_quiet
def test_sum_of_dice():
    D = Die('D', 6)
    assert E(D + D) == 7
    assert variance(D + D) == Rational(35, 3)
    assert P(D + D > 11) == Rational(1, 6)
    d, e = Die('d', 2), Die('e', 2)
    assert density(d + e).dict == {2: Rational(1, 4), 3: S.Half,
                                   4: Rational(1, 4)}


@_quiet
def test_coin_and_bernoulli():
    C = Coin('C')
    assert str(density(C)) == 'BernoulliDistribution(1/2, H, T)'
    B = Bernoulli('B', Rational(1, 3))
    assert E(B) == Rational(1, 3)
    assert P(Eq(B, 1)) == Rational(1, 3)


@_quiet
def test_discrete_distributions():
    assert E(Binomial('b', 3, S.Half)) == Rational(3, 2)
    Pn = Poisson('P', 3)
    assert E(Pn) == 3
    assert variance(Pn) == 3
    assert E(Geometric('g', S.Half)) == 2


@_quiet
def test_continuous_distributions():
    Y = Exponential('Y', 2)
    x = Symbol('x')
    assert E(Y) == S.Half
    assert variance(Y) == Rational(1, 4)
    assert P(Y > 1) == exp(-2)
    assert density(Y)(x) == 2*exp(-2*x)
    U = Uniform('U', 0, 2)
    assert variance(U) == Rational(1, 3)
    assert density(U)(1) == S.Half
    assert simplify(cdf(U)(1)) == S.Half


@_quiet
def test_symbolic_parameters():
    mu = Symbol('mu')
    s = Symbol('s', positive=True)
    assert simplify(E(Normal('m', mu, s))) == mu
    assert simplify(variance(Normal('m', mu, s))) == s**2


@_quiet
def test_random_symbols_and_sampling():
    X = Normal('X', 0, 1)
    D = Die('D', 6)
    assert set(random_symbols(X + D)) == {D, X}
    assert random_symbols(S(3)) == []
    assert sample(D) in range(1, 7)
    assert len(list(sample_iter(D, numsamples=2))) == 2
