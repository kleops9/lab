from sympy.tensor.array import ImmutableDenseNDimArray, tensorproduct


def test_basic():
    a = ImmutableDenseNDimArray([1, 2, 3, 4], (2, 2))
    assert a.shape == (2, 2)
    assert a.rank() == 2
    assert a.tolist() == [[1, 2], [3, 4]]
    assert a[1, 0] == 3
    assert len(a) == 4


def test_tensorproduct_shape():
    a = ImmutableDenseNDimArray([1, 2, 3, 4], (2, 2))
    assert tensorproduct(a, a).shape == (2, 2, 2, 2)
