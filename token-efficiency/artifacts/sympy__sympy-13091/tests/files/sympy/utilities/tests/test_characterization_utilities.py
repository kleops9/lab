from sympy import symbols, Symbol
from sympy.utilities import flatten, subsets, lambdify, numbered_symbols
from sympy.utilities.iterables import multiset_permutations, partitions

x = Symbol('x')


def test_flatten_subsets():
    assert flatten([1, [2, [3]]]) == [1, 2, 3]
    assert flatten([1, [2, [3]]], levels=1) == [1, 2, [3]]
    assert list(subsets([1, 2])) == [(), (1,), (2,), (1, 2)]


def test_lambdify():
    y = Symbol('y')
    assert lambdify(x, x**2)(3) == 9
    assert lambdify((x, y), x + y)(1, 2) == 3


def test_iterables():
    assert list(multiset_permutations([1, 1, 2])) == [
        [1, 1, 2], [1, 2, 1], [2, 1, 1]]
    assert len(list(partitions(5))) == 7
    g = numbered_symbols('a')
    assert [next(g), next(g)] == list(symbols('a0 a1'))
