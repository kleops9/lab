"""Characterization tests for sympy.matrices (current behaviour)."""
from sympy import (Matrix, SparseMatrix, ImmutableMatrix, eye, zeros, ones,
                   diag, symbols, sqrt, Rational)
from sympy.matrices.common import NonSquareMatrixError
from sympy.matrices import ShapeError
from sympy.utilities.pytest import raises

x, y = symbols('x y')
M = Matrix([[1, 2], [3, 4]])


def test_constructors():
    assert eye(2) == Matrix([[1, 0], [0, 1]])
    assert zeros(2, 3).shape == (2, 3)
    assert ones(1, 2) == Matrix([[1, 1]])
    assert diag(1, 2) == Matrix([[1, 0], [0, 2]])
    assert Matrix([1, 2]).shape == (2, 1)
    assert SparseMatrix(2, 2, {(0, 0): 1}) == Matrix([[1, 0], [0, 0]])
    assert ImmutableMatrix([[1]]).is_square


def test_arithmetic_and_transpose():
    assert M.T == Matrix([[1, 3], [2, 4]])
    assert M * M == Matrix([[7, 10], [15, 22]])
    assert M + M == Matrix([[2, 4], [6, 8]])
    assert M.row_join(M) == Matrix([[1, 2, 1, 2], [3, 4, 3, 4]])
    assert M.col_join(M).shape == (4, 2)
    raises(ShapeError, lambda: M + Matrix([[1, 2, 3]]))


def test_det_and_inverse():
    assert M.det() == -2
    assert M.det(method='berkowitz') == -2
    assert M.det(method='lu') == -2
    assert Matrix([[x, 1], [1, y]]).det() == x*y - 1
    assert M.inv() == Matrix([[-2, 1], [Rational(3, 2), Rational(-1, 2)]])
    assert M.adjugate() == Matrix([[4, -2], [-3, 1]])
    assert M.cofactor(0, 1) == -3
    assert M.minor(0, 0) == 4


def test_errors():
    raises(ValueError, lambda: Matrix([[1, 2], [2, 4]]).inv())
    raises(NonSquareMatrixError, lambda: Matrix([[1, 2, 3]]).det())


def test_decompositions_and_spectra():
    assert M.rank() == 2
    assert M.rref() == (eye(2), (0, 1))
    assert M.LUdecomposition()[0] == Matrix([[1, 0], [3, 1]])
    assert M.eigenvals() == {Rational(5, 2) - sqrt(33)/2: 1,
                             Rational(5, 2) + sqrt(33)/2: 1}
    lam = symbols('lambda')
    assert M.charpoly().as_expr() == lam**2 - 5*lam - 2


def test_misc_properties():
    assert M.trace() == 5
    assert M.norm() == sqrt(30)
    assert not M.is_symmetric()
    assert M.solve(Matrix([1, 1])) == Matrix([-1, 1])
    assert Matrix([[1, 2], [2, 4]]).nullspace() == [Matrix([-2, 1])]
    assert M.nullspace() == []
