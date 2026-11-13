from sympy import ZZ, QQ, GF, Rational
from sympy.abc import x


def test_ring_ops():
    assert ZZ.quo(ZZ(5), ZZ(2)) == 2
    assert ZZ.gcd(ZZ(12), ZZ(18)) == 6
    assert QQ(1, 2) + QQ(1, 3) == QQ(5, 6)
    assert QQ.to_sympy(QQ(1, 2)) == Rational(1, 2)


def test_finite_field():
    F = GF(5)
    assert F(7) == F(2)
    assert str(F(7)) == '2 mod 5'


def test_poly_ring_and_conversion():
    assert ZZ[x].one == 1
    assert str(ZZ[x]) == 'ZZ[x]'
    assert ZZ.unify(QQ) == QQ
    assert ZZ.from_sympy(Rational(3)) == 3
    assert QQ.is_Field and not ZZ.is_Field
