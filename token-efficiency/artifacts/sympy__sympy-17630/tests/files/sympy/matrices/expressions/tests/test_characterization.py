from sympy import (symbols, Identity, ZeroMatrix, MatrixSymbol, Matrix, Trace,
                   Determinant, Inverse, Transpose, Adjoint, MatAdd, MatMul,
                   MatPow, HadamardProduct, KroneckerProduct, BlockMatrix,
                   BlockDiagMatrix, block_collapse, ShapeError, eye, I, S,
                   Lambda, FunctionMatrix, DiagonalMatrix, OneMatrix,
                   MatrixExpr, trace, det, ImmutableMatrix)
from sympy.matrices.expressions import (hadamard_product, matrix_symbols,
                                        MatrixSlice)
from sympy.matrices.expressions.matexpr import MatrixElement
from sympy.matrices.expressions.dotproduct import DotProduct
from sympy.matrices.expressions.applyfunc import ElementwiseApplyFunction
from sympy.matrices.expressions.kronecker import kronecker_product
from sympy.utilities.pytest import raises

n, m, k = symbols('n m k', integer=True)
A = MatrixSymbol('A', n, n)
B = MatrixSymbol('B', n, n)
C = MatrixSymbol('C', n, m)
X = MatrixSymbol('X', 2, 2)
Y = MatrixSymbol('Y', 2, 2)


def test_matrixsymbol_basics():
    assert A.shape == (n, n)
    assert A.name == 'A'
    assert C.T.shape == (m, n)
    assert A.is_square and not C.is_square
    assert A.T.T == A
    assert A.free_symbols == {A, n} or A in A.free_symbols
    assert X[0, 1] == MatrixElement(X, 0, 1)
    assert str(X[0, 1]) == 'X[0, 1]'
    assert X.as_explicit() == Matrix(2, 2, lambda i, j: X[i, j])


def test_identity_zero():
    assert Identity(3).shape == (3, 3)
    assert Identity(3).as_explicit() == eye(3)
    assert Identity(n).inverse() == Identity(n)
    assert Identity(3)[1, 1] == 1 and Identity(3)[0, 1] == 0
    assert ZeroMatrix(2, 3).shape == (2, 3)
    assert ZeroMatrix(2, 3).T == ZeroMatrix(3, 2)
    assert ZeroMatrix(2, 2)[0, 0] == 0
    raises(ShapeError, lambda: Identity(2) + ZeroMatrix(3, 3))
    raises(ShapeError, lambda: ZeroMatrix(2, 3).inverse())
    assert A * Identity(n) == A
    assert A * ZeroMatrix(n, n) == ZeroMatrix(n, n)
    assert A + ZeroMatrix(n, n) == A
    assert OneMatrix(2, 2).as_explicit() == Matrix([[1, 1], [1, 1]]) \

def test_matadd():
    assert isinstance(A + B, MatAdd)
    assert A + B == B + A
    assert A + A == 2 * A
    assert (A + B).shape == (n, n)
    assert A - A == ZeroMatrix(n, n)
    raises(ShapeError, lambda: A + C)
    assert (A + B).args == (A, B)
    assert (A + B).T == A.T + B.T
    assert MatAdd(A, A).doit() == 2 * A


def test_matmul():
    assert isinstance(A * B, MatMul)
    assert (A * B).shape == (n, n)
    assert (A * C).shape == (n, m)
    raises(ShapeError, lambda: C * A)
    assert (A * B).T == B.T * A.T
    assert 2 * A * 3 == 6 * A
    assert (2 * A).args == (2, A)
    assert (2 * A).as_coeff_mmul() == (2, MatMul(A))
    assert A * A.I == Identity(n)
    assert A * B != B * A
    assert MatMul(2, X, Y).doit() == 2 * X * Y


def test_matpow():
    assert isinstance(A ** 2, MatPow)
    assert A ** 1 == A
    assert A ** 0 == Identity(n)
    assert (A ** 2).shape == (n, n)
    assert A ** -1 == Inverse(A)
    assert (A ** 2).T == A.T ** 2
    assert (A ** 2).args == (A, 2)
    raises(ShapeError, lambda: C ** 2)
    assert (Identity(2) ** 5) == Identity(2)
    assert (X ** 2).as_explicit() == X.as_explicit() ** 2


def test_inverse():
    assert isinstance(A.I, Inverse)
    assert A.I.I == A
    assert Inverse(A).arg == A
    assert (A * B).I == B.I * A.I
    assert A.I.shape == (n, n)
    raises(ShapeError, lambda: Inverse(C))
    assert Inverse(Matrix([[1, 2], [3, 4]])).doit() == Matrix([[1, 2], [3, 4]]).inv()


def test_transpose_adjoint():
    assert isinstance(A.T, Transpose)
    assert Transpose(A + B).doit() == A.T + B.T
    assert Transpose(ZeroMatrix(2, 3)).doit() == ZeroMatrix(3, 2)
    assert Adjoint(A).shape == (n, n)
    assert Adjoint(Adjoint(A)).doit() == A
    assert Adjoint(Matrix([[I, 1], [2, 3]])).doit() == Matrix([[-I, 2], [1, 3]])
    assert Transpose(Matrix([[1, 2], [3, 4]])).doit() == Matrix([[1, 3], [2, 4]])


def test_trace():
    assert Trace(A).arg == A
    assert trace(A) == Trace(A)
    assert Trace(Identity(3)).doit() == 3
    assert Trace(A + B).doit() == Trace(A) + Trace(B)
    assert Trace(2 * A).doit() == 2 * Trace(A)
    assert Trace(Matrix([[1, 2], [3, 4]])).doit() == 5
    raises(ShapeError, lambda: Trace(C))


def test_determinant():
    assert Determinant(A).arg == A
    assert det(A) == Determinant(A)
    assert Determinant(Identity(3)).doit() == 1
    assert Determinant(ZeroMatrix(2, 2)).doit() == 0
    assert Determinant(Matrix([[1, 2], [3, 4]])).doit() == -2
    assert Determinant(A * B).doit() == Determinant(A) * Determinant(B)
    assert Determinant(A.I).doit() == 1 / Determinant(A)
    assert Determinant(A.T).doit() == Determinant(A)
    raises(ShapeError, lambda: Determinant(C))


def test_hadamard():
    H = HadamardProduct(A, B)
    assert H.shape == (n, n)
    assert H == hadamard_product(A, B)
    assert H.doit() == H
    assert H[0, 1] == A[0, 1] * B[0, 1]
    assert H.T == HadamardProduct(A.T, B.T)
    raises(ShapeError, lambda: HadamardProduct(A, C))
    assert hadamard_product(A) == A
    assert hadamard_product(X, Y).as_explicit() == \
        X.as_explicit().multiply_elementwise(Y.as_explicit())


def test_kronecker():
    K = KroneckerProduct(X, Y)
    assert K.shape == (4, 4)
    assert kronecker_product(X) == X
    assert KroneckerProduct(A, C).shape == (n * n, n * m)
    M1, M2 = Matrix([[1, 2], [3, 4]]), Matrix([[0, 1], [1, 0]])
    assert kronecker_product(M1, M2).shape == (4, 4)
    assert kronecker_product(M1, M2)[0:2, 2:4] == 2 * M2
    assert K.T == KroneckerProduct(X.T, Y.T)
    assert K.doit() == K


def test_blockmatrix():
    D = MatrixSymbol('D', n, m)
    E = MatrixSymbol('E', m, n)
    F = MatrixSymbol('F', m, m)
    Bm = BlockMatrix([[A, D], [E, F]])
    assert Bm.shape == (n + m, n + m)
    assert Bm.blockshape == (2, 2)
    assert Bm.rowblocksizes == [n, m]
    assert Bm.colblocksizes == [n, m]
    assert Bm.blocks[0, 1] == D
    assert Bm.transpose().blocks[0, 1] == E.T
    assert block_collapse(Bm * Bm.T).blocks[0, 0] == A * A.T + D * D.T
    assert block_collapse(Bm + Bm).blocks[1, 1] == 2 * F


def test_blockdiag():
    Bd = BlockDiagMatrix(X, Y)
    assert Bd.shape == (4, 4)
    assert Bd.blockshape == (2, 2)
    assert Bd.diag == (X, Y)
    assert Bd.blocks[0, 1] == ZeroMatrix(2, 2)
    assert block_collapse(Bd * Bd) == BlockDiagMatrix(X * X, Y * Y)
    assert block_collapse(Bd.I) == BlockDiagMatrix(X.I, Y.I)
    assert block_collapse(Bd.T) == BlockDiagMatrix(X.T, Y.T)


def test_funcmatrix_and_slice_and_diag():
    F = FunctionMatrix(2, 2, Lambda((symbols('i'), symbols('j')),
                                    symbols('i') + symbols('j')))
    assert F.shape == (2, 2)
    assert F.as_explicit() == Matrix([[0, 1], [1, 2]])
    assert F[1, 1] == 2
    S_ = MatrixSlice(A, (0, 2), (1, 3))
    assert S_.shape == (2, 2)
    assert A[0:2, 1:3] == S_
    assert A[1, :].shape == (1, n)
    assert Matrix(X).shape == (2, 2)


def test_misc_utilities():
    assert set(matrix_symbols(A * B + A.T)) == {A, B}
    assert isinstance(A, MatrixExpr)
    assert ImmutableMatrix(X.as_explicit()).shape == (2, 2)
