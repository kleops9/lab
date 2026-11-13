from sympy import Poly, gcd, factor, groebner, div, resultant
from sympy.abc import x, y


def test_poly_basics():
    p = Poly(x**2 + 2*x + 1)
    assert p.degree() == 2
    assert p.factor_list() == (1, [(Poly(x + 1, x, domain='ZZ'), 2)])
    assert p.eval(1) == 4
    assert Poly(x**2 + y, x).degree() == 2
    assert Poly(x**2 + y, x).gens == (x,)


def test_gcd_div_factor():
    assert gcd(x**2 - 1, x - 1) == x - 1
    assert div(x**2 - 1, x - 1) == (x + 1, 0)
    assert factor(x**2 - 1) == (x - 1)*(x + 1)
    assert resultant(x**2 - 1, x - 1) == 0


def test_groebner():
    G = groebner([x**2 - y, x*y - 1], x, y, order='lex')
    assert list(G.exprs) == [x - y**2, y**3 - 1]
