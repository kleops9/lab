from sympy import QQ
from sympy.abc import x, y


def test_free_module_and_ideal():
    R = QQ.old_poly_ring(x, y)
    F = R.free_module(2)
    assert str(F) == 'QQ[x,y]**2'
    I = R.ideal(x**2, y)
    assert I.contains(x**2*y)
    assert not I.contains(x)
