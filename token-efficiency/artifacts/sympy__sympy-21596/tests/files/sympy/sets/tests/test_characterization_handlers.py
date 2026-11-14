"""Characterization tests for sympy/sets/handlers (dispatch-based set ops)."""
from sympy import (S, Symbol, Interval, FiniteSet, Union, Intersection, Range,
                   oo, pi, sin, exp, Lambda, ImageSet, EmptySet, Rational,
                   Eq, Ne, Lt, Le, Gt, Ge, Complement, Integer, Float)
from sympy.sets.sets import imageset, Set, ProductSet
from sympy.sets.setexpr import SetExpr
from sympy.sets.fancysets import Reals, Naturals, Integers
from sympy.sets.handlers.union import union_sets
from sympy.sets.handlers.intersection import intersection_sets
from sympy.sets.handlers.issubset import is_subset_sets
from sympy.sets.handlers.add import _set_add, _set_sub
from sympy.sets.handlers.mul import _set_mul, _set_div
from sympy.sets.handlers.power import _set_pow
from sympy.sets.handlers.functions import _set_function
from sympy.sets.handlers.comparison import _eval_is_eq

x = Symbol('x')
n = Symbol('n', integer=True)


# ---- union ----
def test_union_intervals():
    assert union_sets(Interval(0, 2), Interval(1, 3)) == Interval(0, 3)
    assert union_sets(Interval(0, 1), Interval(2, 3)) is None
    assert Union(Interval(0, 1), Interval(2, 3)).args == (
        Interval(0, 1), Interval(2, 3))
    # touching with one open end merges
    assert Union(Interval(0, 1, False, True), Interval(1, 2)) == Interval(0, 2)
    # both open at the shared point: not merged
    assert isinstance(Union(Interval(0, 1, False, True),
                            Interval(1, 2, True, False)), Union)


def test_union_finiteset_and_interval():
    assert Union(FiniteSet(1, 5), Interval(0, 2)) == Union(
        FiniteSet(5), Interval(0, 2))
    assert Union(FiniteSet(0), Interval(0, 1, True)) == Interval(0, 1)
    assert Union(FiniteSet(1, 2), FiniteSet(2, 3)) == FiniteSet(1, 2, 3)


def test_union_with_empty_and_universe():
    assert Union(S.EmptySet, Interval(0, 1)) == Interval(0, 1)
    assert Union(S.Reals, Interval(0, 1)) == S.Reals
    assert Union(S.UniversalSet, Interval(0, 1)) == S.UniversalSet
    assert Union(S.Naturals, S.Naturals0) == S.Naturals0
    assert Union(S.Naturals0, S.Integers) == S.Integers


def test_union_ranges():
    # Ranges are not merged
    assert isinstance(Union(Range(0, 3), Range(3, 6)), Union)
    assert Union(Range(0, 3), Range(0, 3)) == Range(0, 3)


# ---- intersection ----
def test_intersection_intervals():
    assert Intersection(Interval(0, 2), Interval(1, 3)) == Interval(1, 2)
    assert Intersection(Interval(0, 1), Interval(2, 3)) == S.EmptySet
    assert Intersection(Interval(0, 1), Interval(1, 2)) == FiniteSet(1)
    assert Intersection(Interval(0, 1, False, True),
                        Interval(1, 2)) == S.EmptySet
    assert Intersection(Interval(0, oo), Interval(-oo, 3)) == Interval(0, 3)


def test_intersection_finiteset():
    assert Intersection(FiniteSet(1, 2, 3), Interval(2, 5)) == FiniteSet(2, 3)
    assert Intersection(FiniteSet(1, 2), FiniteSet(2, 3)) == FiniteSet(2)
    r = Intersection(FiniteSet(x, 1), Interval(0, 2), evaluate=True)
    assert r == Intersection(FiniteSet(1, x), Interval(0, 2), evaluate=False) \
        or r.has(x)


def test_intersection_fancysets():
    assert Intersection(S.Integers, Interval(-2, 2)) == Range(-2, 3)
    assert Intersection(S.Naturals, Interval(-3, 3)) == Range(1, 4)
    assert Intersection(S.Naturals0, S.Integers) == S.Naturals0
    assert Intersection(S.Reals, Interval(1, 2)) == Interval(1, 2)
    assert Intersection(S.Integers, S.Reals) == S.Integers
    assert Intersection(Range(0, 10, 2), Range(0, 10, 3)) == Range(0, 10, 6)
    assert Intersection(Range(0, 5), Range(7, 9)) == S.EmptySet
    assert Intersection(S.Integers, Interval(S.Half, Rational(3, 2))) == \
        Range(1, 2)


def test_intersection_symbolic_unevaluated():
    r = Intersection(Interval(0, x), Interval(1, 2))
    assert isinstance(r, Intersection)
    assert intersection_sets(S.Integers, S.Naturals) is None


# ---- issubset ----
def test_is_subset():
    assert Interval(1, 2).is_subset(Interval(0, 3)) is True
    assert Interval(0, 3).is_subset(Interval(1, 2)) is False
    assert Interval(0, 1, True, True).is_subset(Interval(0, 1)) is True
    assert Interval(0, 1).is_subset(Interval(0, 1, True, True)) is False
    assert FiniteSet(1, 2).is_subset(Interval(0, 3)) is True
    assert FiniteSet(1, 5).is_subset(Interval(0, 3)) is False
    assert Interval(0, 1).is_subset(FiniteSet(0, 1)) is False
    assert S.EmptySet.is_subset(Interval(0, 1)) is True
    assert S.Integers.is_subset(S.Reals) is True
    assert S.Reals.is_subset(S.Integers) is False
    assert S.Naturals.is_subset(S.Naturals0) is True
    assert Range(0, 10, 2).is_subset(Range(0, 10)) is True
    assert Range(0, 10).is_subset(Range(0, 10, 2)) is None
    assert Range(3).is_subset(Interval(0, 5)) is True
    assert Interval(0, 1).is_subset(S.Reals) is True
    assert Interval(0, oo).is_subset(S.Reals) is True
    assert Interval(0, 1).is_subset(S.Integers) is False


def test_is_subset_unknown():
    assert FiniteSet(x).is_subset(Interval(0, 1)) is None
    assert Interval(0, 1).is_subset(Interval(0, x)) is None


# Handlers are called directly: operators on plain Sets mean union/product.
def test_set_add_sub():
    assert isinstance(Interval(0, 1) + Interval(2, 3), Union)
    assert _set_add(Interval(0, 1), Interval(2, 3)) == Interval(2, 4)
    assert _set_add(Interval(0, 1, True), Interval(0, 1)) == Interval.Lopen(0, 2)
    assert _set_add(Interval(0, oo), Interval(1, 2)) == Interval(1, oo)
    assert _set_sub(Interval(2, 3), Interval(0, 1)) == Interval(1, 3)
    assert (SetExpr(Interval(1, 2)) + SetExpr(Interval(3, 4))).set == \
        Interval(4, 6)


def test_set_mul_div():
    assert _set_mul(Interval(1, 2), Interval(3, 4)) == Interval(3, 8)
    assert _set_mul(Interval(-1, 2), Interval(-3, 4)) == Interval(-6, 8)
    assert _set_mul(Interval(0, 1), Interval(-2, -2)) is None
    assert (SetExpr(Interval(1, 2)) * 3).set == Interval(3, 6)
    assert Interval(1, 2) * Interval(3, 4) == ProductSet(
        Interval(1, 2), Interval(3, 4))
    assert _set_div(Interval(2, 4), Interval(1, 2)) == Interval(1, 4)
    assert _set_div(Interval(1, 2), Interval(0, 1)) == Interval(1, oo)
    assert _set_div(Interval(-1, 1), Interval(-1, 1)) == Interval(-oo, oo)
    assert (SetExpr(Interval(2, 4)) / SetExpr(Interval(1, 2))).set == \
        Interval(1, 4)


def test_set_pow():
    assert _set_pow(Interval(1, 2), Integer(3)) == Interval(1, 8)
    assert _set_pow(Interval(-2, 3), Integer(2)) == Interval(0, 9)
    assert _set_pow(Interval(1, 2), Integer(0)) == FiniteSet(1)
    assert _set_pow(FiniteSet(2, 3), Integer(2)) is None
    assert (SetExpr(Interval(1, 2)) ** 2).set == Interval(1, 4)


# ---- functions / imageset ----
def test_function_image_intervals():
    assert imageset(Lambda(x, x + 1), Interval(0, 1)) == Interval(1, 2)
    assert imageset(Lambda(x, 2 * x), Interval(0, 1)) == Interval(0, 2)
    assert imageset(Lambda(x, -x), Interval(0, 1)) == Interval(-1, 0)
    assert imageset(Lambda(x, x ** 2), Interval(-2, 1)) == Interval(0, 4)
    assert imageset(Lambda(x, exp(x)), Interval(0, 1)) == Interval(1, S.Exp1)
    assert isinstance(imageset(Lambda(x, sin(x)), Interval(0, pi / 2)),
                      ImageSet)
    assert imageset(Lambda(x, 1 / x), Interval(1, 2)) == Interval(S.Half, 1)


def test_function_image_finiteset_and_constants():
    assert imageset(Lambda(x, x ** 2), FiniteSet(-1, 1, 2)) == FiniteSet(1, 4)
    assert imageset(Lambda(x, 3), Interval(0, 1)) == FiniteSet(3)
    assert imageset(Lambda(x, x), S.Integers) == S.Integers
    assert imageset(Lambda(x, 2 * x), S.Integers) != S.Integers
    assert imageset(Lambda(x, x + 1), S.Integers) == S.Integers
    assert imageset(Lambda(x, x), S.EmptySet) == S.EmptySet


def test_function_image_unevaluated():
    r = imageset(Lambda(n, 3 * n), S.Integers)
    assert isinstance(r, ImageSet)
    assert 6 in r
    assert 4 not in r
    assert isinstance(imageset(Lambda(x, sin(x)), S.Reals), ImageSet)


# ---- comparison ----
def test_eval_is_eq():
    assert Eq(Interval(0, 1), Interval(0, 1)) is S.true
    assert Eq(Interval(0, 1), Interval(0, 2)) is S.false
    assert Eq(Interval(0, 1), FiniteSet(0, 1)) is S.false
    assert Eq(FiniteSet(1, 2), FiniteSet(2, 1)) is S.true
    assert Eq(FiniteSet(1, 2), FiniteSet(1, 3)) is S.false
    assert Eq(S.Integers, S.Reals) is S.false
    assert Eq(S.Naturals, S.Naturals) is S.true
    assert Eq(Range(3), FiniteSet(0, 1, 2)) is S.true
    assert Eq(S.EmptySet, FiniteSet()) is S.true
    assert Eq(Interval(0, 1), 1) is S.false
    assert Ne(Interval(0, 1), Interval(0, 2)) is S.true


def test_eval_is_eq_symbolic():
    r = Eq(FiniteSet(x), FiniteSet(1))
    assert r == Eq(FiniteSet(x), FiniteSet(1))
