from sympy import (S, Interval, FiniteSet, Union, Intersection, Range, Symbol,
                   oo, Lambda, imageset, Rational, ImageSet, pi, sin,
                   Complement, ProductSet)

from sympy.sets.handlers.add import _set_add, _set_sub
from sympy.sets.handlers.mul import _set_mul
from sympy.sets.handlers.power import _set_pow

x = Symbol('x')


def test_union_handlers():
    assert Union(Interval(0, 1), Interval(1, 2)) == Interval(0, 2)
    assert Union(Interval(0, 1), Interval(2, 3)).args == (Interval(0, 1), Interval(2, 3))
    assert Union(Interval.open(0, 1), FiniteSet(0)) == Interval.Ropen(0, 1)
    assert Union(FiniteSet(1, 2), FiniteSet(2, 3)) == FiniteSet(1, 2, 3)
    assert Union(Range(0, 3), Range(3, 6)).is_Union
    assert Union(Interval(0, 1), S.EmptySet) == Interval(0, 1)
    assert Union(S.Naturals, S.Naturals0) == S.Naturals0
    assert Union(S.Integers, S.Reals) == S.Reals


def test_intersection_handlers():
    assert Intersection(Interval(0, 2), Interval(1, 3)) == Interval(1, 2)
    assert Intersection(Interval(0, 1), Interval(2, 3)) is S.EmptySet
    assert Intersection(Interval(0, 1), Interval(1, 2)) == FiniteSet(1)
    assert Intersection(Interval(0, 5), FiniteSet(1, 6)) == FiniteSet(1)
    assert Intersection(FiniteSet(1, 2), FiniteSet(2, 3)) == FiniteSet(2)
    assert Intersection(Range(0, 10), Range(5, 15)) == Range(5, 10)
    assert Intersection(Range(0, 10, 2), Range(0, 10, 3)) == Range(0, 12, 6)
    assert Intersection(S.Integers, Interval(0, 3)) == Range(0, 4)
    assert Intersection(S.Naturals, Interval(-2, 2)) == Range(1, 3)
    assert Intersection(S.Reals, Interval(0, oo)) == Interval(0, oo)
    assert Intersection(S.Integers, S.Reals) == S.Integers


def test_issubset_handlers():
    assert Interval(1, 2).is_subset(Interval(0, 3)) is True
    assert Interval(0, 3).is_subset(Interval(1, 2)) is False
    assert FiniteSet(1, 2).is_subset(Interval(0, 3)) is True
    assert FiniteSet(1, 5).is_subset(Interval(0, 3)) is False
    assert Range(3).is_subset(S.Integers) is True
    assert S.Naturals.is_subset(S.Integers) is True
    assert S.Integers.is_subset(S.Naturals) is False
    assert S.Integers.is_subset(S.Reals) is True
    assert S.Reals.is_subset(S.Complexes) is True
    assert Interval(0, 1).is_subset(S.Integers) is False
    assert S.EmptySet.is_subset(Interval(0, 1)) is True
    assert FiniteSet(x).is_subset(Interval(0, 1)) is None


def test_arithmetic_handlers():
    # operators on sets mean union/product/complement, not arithmetic
    assert Interval(1, 2) + Interval(3, 4) == Union(Interval(1, 2), Interval(3, 4))
    assert Interval(1, 2) * Interval(3, 4) == ProductSet(Interval(1, 2), Interval(3, 4))
    assert Interval(1, 2) - Interval(0, 1) == Interval.Lopen(1, 2)
    assert FiniteSet(1, 2) + FiniteSet(10) == FiniteSet(1, 2, 10)
    # the dispatched arithmetic handlers
    assert _set_add(Interval(1, 2), Interval(3, 4)) == Interval(4, 6)
    assert _set_sub(Interval(1, 2), Interval(0, 1)) == Interval(0, 2)
    assert _set_mul(Interval(1, 2), Interval(3, 4)) == Interval(3, 8)
    assert _set_pow(Interval(-1, 2), S(2)) == Interval(0, 4)
    assert _set_add(Interval(1, 2), oo) == FiniteSet(FiniteSet(oo))
    assert _set_add(Interval.open(0, 1), Interval(1, 1)) is None


def test_functions_handlers():
    assert imageset(Lambda(x, x + 1), Interval(0, 1)) == Interval(1, 2)
    assert imageset(Lambda(x, 2*x), Interval(0, 1)) == Interval(0, 2)
    assert imageset(Lambda(x, -x), Interval(0, 1)) == Interval(-1, 0)
    assert imageset(Lambda(x, x**2), Interval(-1, 2)) == Interval(0, 4)
    assert imageset(Lambda(x, x**2), FiniteSet(-1, 1, 2)) == FiniteSet(1, 4)
    assert imageset(Lambda(x, x + 1), S.Integers) == S.Integers
    assert imageset(Lambda(x, 2*x), Range(3)) == ImageSet(Lambda(x, 2*x), Range(3))
    assert imageset(Lambda(x, sin(x)), Interval(0, pi/2)) != Interval(0, 1)
    assert imageset(Lambda(x, 5), Interval(0, 1)) == FiniteSet(5)
    assert isinstance(imageset(Lambda(x, 2*x), S.Integers), ImageSet)


def test_contains():
    assert (3 in Interval(0, 5)) is True
    assert (Rational(1, 2) in S.Integers) is False
    assert (2 in Range(0, 10, 2)) is True
    assert (3 in Range(0, 10, 2)) is False
    assert S.Reals.contains(x) == ((-oo < x) & (x < oo))


def test_complement_and_misc():
    assert Complement(Interval(0, 3), Interval(1, 2)) == Union(
        Interval.Ropen(0, 1), Interval.Lopen(2, 3))
    assert Complement(FiniteSet(1, 2, 3), FiniteSet(2)) == FiniteSet(1, 3)
    assert Interval(0, 1).is_disjoint(Interval(2, 3)) is True
    assert len(ProductSet(FiniteSet(1, 2), FiniteSet(3))) == 2
    assert Range(0, 10, 3).size == 4
