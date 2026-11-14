from sympy import Array
from sympy.tensor import IndexedBase, Idx


def test_indexed():
    i = Idx('i')
    A = IndexedBase('A')
    assert str(A[i]) == 'A[i]'
    assert A[i].indices == (i,)
    assert A.shape is None
    assert A[i, 2].rank == 2


def test_array():
    a = Array([[1, 2], [3, 4]])
    assert a.shape == (2, 2)
    assert a.rank() == 2
    assert Array([1, 2, 3]).rank() == 1
