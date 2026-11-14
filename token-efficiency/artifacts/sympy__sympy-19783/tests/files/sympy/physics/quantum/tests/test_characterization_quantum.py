"""Characterization tests for sympy.physics.quantum (current behaviour)."""
from sympy import I, Matrix, Rational, sqrt, symbols, Symbol, Interval, oo, simplify
from sympy.physics.quantum import (
    Dagger, Operator, HermitianOperator, UnitaryOperator, IdentityOperator,
    Commutator, AntiCommutator, TensorProduct, Ket, Bra, OuterProduct,
    InnerProduct, qapply, represent, tensor_product_simp, Wavefunction)
from sympy.physics.quantum.qubit import (
    Qubit, QubitBra, measure_all, matrix_to_qubit, qubit_to_matrix)
from sympy.physics.quantum.gate import (
    H, X, Y, Z, S, T, CNOT, CGate, SWAP, gate_simp)
from sympy.physics.quantum.pauli import SigmaX, SigmaY, SigmaZ
from sympy.physics.quantum.spin import (
    JzKet, JzBra, Jz, Jx, J2, JzOp, J2Op)
from sympy.physics.quantum.boson import BosonOp
from sympy.physics.quantum.fermion import FermionOp
from sympy.physics.quantum.density import Density
from sympy.physics.quantum.hilbert import (
    ComplexSpace, L2, FockSpace, HilbertSpace)
from sympy.physics.quantum.operatorset import (
    operators_to_state, state_to_operators)
from sympy.physics.quantum.cg import CG, Wigner3j
from sympy.physics.quantum.qft import QFT
from sympy.physics.quantum.grover import superposition_basis
from sympy.physics.quantum.circuitutils import kmp_table
from sympy.physics.quantum.constants import hbar
from sympy.physics.quantum.cartesian import XKet
from sympy.physics.quantum.sho1d import RaisingOp, LoweringOp, NumberOp, SHOKet
from sympy.physics.quantum.operatorordering import normal_ordered_form
from sympy.physics.quantum.qasm import Qasm

A, B, C = symbols('A B C', commutative=False)
x = symbols('x')


def test_dagger_basics():
    U, V = Operator('U'), Operator('V')
    assert Dagger(I) == -I
    assert Dagger(Matrix([[1, I], [2, 3]])) == Matrix([[1, 2], [-I, 3]])
    assert Dagger(Dagger(U)) == U
    assert Dagger(Ket('a')) == Bra('a')
    assert Dagger(Bra('a')) == Ket('a')
    assert Dagger(2*I*U) == -2*I*Dagger(U)
    assert Dagger(U*V) == Dagger(V)*Dagger(U)


def test_operator_properties():
    U = Operator('U')
    assert U.is_commutative is False
    assert U.args == (Symbol('U'),)
    assert U*IdentityOperator() == U
    assert Dagger(HermitianOperator('H')) == HermitianOperator('H')
    V = UnitaryOperator('V')
    assert Dagger(V)*V == 1
    assert V*Dagger(V) == 1
    assert U.hilbert_space == HilbertSpace()


def test_commutator():
    assert Commutator(A, A).doit() == 0
    assert Commutator(A, B).doit() == A*B - B*A
    assert Commutator(B, A) == -Commutator(A, B)
    assert Commutator(2*A, B).doit() == 2*(A*B - B*A)
    assert Commutator(A, B + C).expand(commutator=True) == \
        Commutator(A, B) + Commutator(A, C)


def test_anticommutator():
    assert AntiCommutator(A, B).doit() == A*B + B*A
    assert AntiCommutator(A, B) == AntiCommutator(B, A)
    assert AntiCommutator(A, A).doit() == 2*A**2
    f = FermionOp('a')
    assert AntiCommutator(f, Dagger(f)).doit() == 1


def test_tensor_product():
    a, b, c, d = [Operator(n) for n in 'abcd']
    t = TensorProduct(a, b)
    assert t.args == (a, b)
    assert TensorProduct(2*a, b) == 2*TensorProduct(a, b)
    assert Dagger(t) == TensorProduct(Dagger(a), Dagger(b))
    assert tensor_product_simp(TensorProduct(a, b)*TensorProduct(c, d)) == \
        TensorProduct(a*c, b*d)
    m = TensorProduct(Matrix([[1, 0], [0, 1]]), Matrix([[0, 1], [1, 0]]))
    assert m.shape == (4, 4)
    assert TensorProduct(Matrix([[1, 2]]), Matrix([[3]])) == Matrix([[3, 6]])
    assert TensorProduct(a + b, c).expand(tensorproduct=True) == \
        TensorProduct(a, c) + TensorProduct(b, c)


def test_ket_bra_inner_outer():
    k, b = Ket('psi'), Bra('psi')
    assert k.label == (Symbol('psi'),)
    assert k.dual_class() is Bra
    assert b.dual_class() is Ket
    assert b.dual == k
    assert isinstance(b*k, InnerProduct)
    assert isinstance(k*b, OuterProduct)
    assert Dagger(OuterProduct(k, Bra('phi'))) == OuterProduct(Ket('phi'), b)
    assert Dagger(InnerProduct(b, Ket('p'))) == InnerProduct(Bra('p'), k)


def test_wavefunction():
    f = Wavefunction(x**2, x)
    assert f(2) == 4
    assert f.variables == (x,)
    g = Wavefunction(sqrt(2)*x, (x, 0, 1))
    assert g.is_normalized is False
    assert g.norm == sqrt(6)/3
    assert g.prob() == Wavefunction(2*x*x.conjugate(), x)


def test_qubit_basics():
    q = Qubit('01')
    assert q.nqubits == 2
    assert q.dimension == 2
    assert q.qubit_values == (0, 1)
    assert Qubit(0, 1) == q
    assert Dagger(q) == QubitBra('01')
    assert qubit_to_matrix(Qubit('10')) == Matrix([[0], [0], [1], [0]])
    assert matrix_to_qubit(Matrix([0, 0, 0, 1])) == Qubit('11')
    assert InnerProduct(QubitBra('01'), q).doit() == 1
    assert InnerProduct(QubitBra('00'), q).doit() == 0
    assert measure_all(Qubit('10')) == [(Qubit('10'), 1)]


def test_gates_apply():
    assert qapply(X(0)*Qubit('0')) == Qubit('1')
    assert qapply(H(0)*Qubit('0')) == \
        sqrt(2)/2*Qubit('0') + sqrt(2)/2*Qubit('1')
    assert qapply(Z(0)*Qubit('1')) == -Qubit('1')
    assert qapply(Y(0)*Qubit('0')) == I*Qubit('1')
    assert qapply(CNOT(1, 0)*Qubit('10')) == Qubit('11')
    assert qapply(CNOT(1, 0)*Qubit('00')) == Qubit('00')
    assert qapply(SWAP(0, 1)*Qubit('01')) == Qubit('10')
    assert qapply(T(0)*Qubit('1')) == T(0).get_target_matrix()[1, 1]*Qubit('1')


def test_gate_properties():
    assert H(0).targets == (0,)
    assert CNOT(1, 0).controls == (1,)
    assert CNOT(1, 0).targets == (0,)
    assert CNOT(1, 0).min_qubits == 2
    assert Dagger(H(0)) == H(0)
    assert Dagger(S(0))*S(0) == 1
    assert Dagger(T(0)) == T(0)**(-1)
    assert H(0)*H(0) == 1
    assert gate_simp(H(0)*H(0)) == 1
    assert CGate((1,), X(0)).gate == X(0)
    assert represent(X(0), nqubits=1) == Matrix([[0, 1], [1, 0]])
    assert represent(CNOT(1, 0), nqubits=2) == Matrix(
        [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]])


def test_pauli():
    assert SigmaX()*SigmaX() == 1
    assert SigmaZ()*SigmaZ() == 1
    # products of distinct Pauli operators stay unevaluated
    assert str(SigmaX()*SigmaY()) == 'SigmaX()*SigmaY()'
    assert Dagger(SigmaX()) == SigmaX()
    assert represent(SigmaZ()) == Matrix([[1, 0], [0, -1]])
    assert represent(SigmaY()) == Matrix([[0, -I], [I, 0]])
    assert represent(SigmaX()*SigmaY()) == Matrix([[I, 0], [0, -I]])


def test_spin():
    assert qapply(Jz*JzKet(1, 1)) == hbar*JzKet(1, 1)
    assert qapply(Jz*JzKet(1, 0)) == 0
    assert qapply(J2*JzKet(1, 1)) == 2*hbar**2*JzKet(1, 1)
    assert JzKet(1, 1).j == 1
    assert JzKet(1, 1).m == 1
    assert represent(JzKet(1, 1)) == Matrix([[1], [0], [0]])
    assert represent(Jz, j=1) == Matrix(
        [[hbar, 0, 0], [0, 0, 0], [0, 0, -hbar]])
    assert Dagger(JzKet(1, 0)) == JzBra(1, 0)
    assert represent(Jx, j=Rational(1, 2)) == Matrix([[0, hbar/2], [hbar/2, 0]])


def test_boson_fermion():
    b = BosonOp('b')
    assert Commutator(b, Dagger(b)).doit() == 1
    assert b.is_annihilation is True
    assert Dagger(b).is_annihilation is False
    f = FermionOp('f')
    assert normal_ordered_form(f*Dagger(f)) == 1 - Dagger(f)*f
    assert normal_ordered_form(b*Dagger(b)) == 1 + Dagger(b)*b


def test_sho():
    ad, a, N = RaisingOp('a'), LoweringOp('a'), NumberOp('N')
    assert qapply(a*SHOKet(2)) == sqrt(2)*SHOKet(1)
    assert qapply(ad*SHOKet(2)) == sqrt(3)*SHOKet(3)
    assert qapply(N*SHOKet(3)) == 3*SHOKet(3)
    assert qapply(a*SHOKet(0)) == 0


def test_hilbert():
    c2 = ComplexSpace(2)
    assert c2.dimension == 2
    assert (c2*c2).dimension == 4
    assert (c2**3).dimension == 8
    assert L2(Interval(0, 1)).dimension == oo
    assert FockSpace().dimension == oo
    try:
        L2(x)
    except TypeError:
        pass
    else:
        raise AssertionError("L2 should reject non-Interval")


def test_operatorset():
    assert operators_to_state(Jz) is None
    assert operators_to_state(JzOp('J')) is None
    assert len(state_to_operators(JzKet(1, 0))) == 2
    assert len(state_to_operators(JzKet)) == 2


def test_cg_and_wigner():
    half = Rational(1, 2)
    assert CG(half, half, half, -half, 0, 0).doit() == sqrt(2)/2
    assert CG(1, 0, 1, 0, 0, 0).doit() == -sqrt(3)/3
    assert Wigner3j(1, 0, 1, 0, 0, 0).doit() == -sqrt(3)/3
    assert CG(1, 1, 1, 1, 0, 0).doit() == 0


def test_qft_and_grover():
    assert str(QFT(0, 2).decompose()) == 'SWAP(0,1)*H(0)*C((0),S(1))*H(1)'
    assert represent(QFT(0, 2), nqubits=2) == Matrix(
        [[1, 1, 1, 1], [1, I, -1, -I], [1, -1, 1, -1], [1, -I, -1, I]])/2
    assert str(superposition_basis(2)) == '|0>/2 + |1>/2 + |2>/2 + |3>/2'


def test_circuit_utils_and_density():
    assert kmp_table([1, 2, 1, 2]) == [-1, 0, 0, 1]
    assert kmp_table([1, 2, 1, 2, 3]) == [-1, 0, 0, 1, 2]
    d = Density((Ket('a'), Rational(1, 2)), (Ket('b'), Rational(1, 2)))
    assert d.args == ((Ket('a'), Rational(1, 2)), (Ket('b'), Rational(1, 2)))


def test_represent_misc():
    assert represent(Qubit('1')) == Matrix([[0], [1]])
    m = represent(H(0), nqubits=1)
    assert (m*sqrt(2)).applyfunc(simplify) == Matrix([[1, 1], [1, -1]])


def test_constants_cartesian_qasm():
    assert hbar.is_commutative
    assert str(hbar) == 'hbar'
    assert XKet().dual_class().__name__ == 'XBra'
    assert Qasm('qubit q0', 'h q0').circuit is not None
