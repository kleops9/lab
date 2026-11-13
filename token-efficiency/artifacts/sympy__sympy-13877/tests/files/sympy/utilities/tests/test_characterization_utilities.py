"""Characterization tests for sympy.utilities (current behaviour)."""
from sympy import symbols
from sympy.utilities.iterables import (multiset_permutations, subsets,
    flatten, partitions, cartes, group, uniq, ordered, sift, variations,
    rotate_left, ibin, numbered_symbols)
from sympy.utilities.lambdify import lambdify
from sympy.utilities.misc import filldedent

x = symbols('x')


def test_iterables():
    assert list(multiset_permutations([1, 1, 2])) == \
        [[1, 1, 2], [1, 2, 1], [2, 1, 1]]
    assert list(subsets([1, 2, 3], 2)) == [(1, 2), (1, 3), (2, 3)]
    assert flatten([1, [2, [3]]]) == [1, 2, 3]
    assert flatten([1, [2, [3]]], levels=1) == [1, 2, [3]]
    assert list(cartes([1, 2], [3])) == [(1, 3), (2, 3)]
    assert group([1, 1, 2]) == [[1, 1], [2]]
    assert list(uniq([1, 1, 2, 1])) == [1, 2]
    assert list(ordered([3, 1, 2])) == [1, 2, 3]
    assert list(variations([1, 2], 2)) == [(1, 2), (2, 1)]
    assert rotate_left([1, 2, 3], 1) == [2, 3, 1]
    assert ibin(3) == [1, 1]
    assert ibin(3, 4) == [0, 0, 1, 1]


def test_partitions_reuses_dict():
    # the same dict object is yielded each time, so copy to keep results
    assert sorted(len(p) for p in [q.copy() for q in partitions(4)]) == \
        [1, 1, 1, 2, 2]


def test_sift_and_symbols():
    s = sift([1, 2, 3], lambda i: i % 2)
    assert dict(s) == {1: [1, 3], 0: [2]}
    gen = numbered_symbols('a')
    assert [str(next(gen)) for _ in range(2)] == ['a0', 'a1']


def test_lambdify_and_misc():
    assert lambdify(x, x**2 + 1)(3) == 10
    assert lambdify((x,), x*2, 'math')(4) == 8
    assert isinstance(filldedent('  a\n  b'), str)
