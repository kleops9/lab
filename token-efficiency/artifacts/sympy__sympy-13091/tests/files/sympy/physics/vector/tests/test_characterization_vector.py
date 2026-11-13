from sympy import symbols, cos
from sympy.physics.vector import ReferenceFrame, dynamicsymbols


def test_vector_algebra():
    N = ReferenceFrame('N')
    assert N.x.cross(N.y) == N.z
    assert (N.x + N.y).dot(N.x) == 1
    assert N.x.dot(N.y) == 0
    assert (2*N.x).magnitude() == 2
    assert N.x + N.x == 2*N.x


def test_orientation():
    N = ReferenceFrame('N')
    A = ReferenceFrame('A')
    q = symbols('q')
    A.orient(N, 'Axis', [q, N.z])
    assert A.x.express(N).dot(N.x).simplify() == cos(q)


def test_dynamicsymbols_diff():
    q = dynamicsymbols('q')
    assert q.diff(dynamicsymbols._t) == dynamicsymbols('q', 1)
