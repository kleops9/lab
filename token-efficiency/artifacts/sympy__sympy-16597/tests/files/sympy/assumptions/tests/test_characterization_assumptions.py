from sympy import sqrt, Abs
from sympy.abc import x, y
from sympy.assumptions import Q, ask, refine, assuming
from sympy.assumptions.assume import global_assumptions


def test_ask_basic():
    assert ask(Q.positive(x + 1), Q.positive(x)) is True
    assert ask(Q.even(x), Q.odd(x)) is False
    assert ask(Q.real(x)) is None
    assert ask(Q.prime(7)) is True
    assert ask(Q.integer(2*x), Q.integer(x)) is True
    assert ask(Q.positive(x), Q.negative(x)) is False


def test_refine():
    assert refine(sqrt(x**2), Q.positive(x)) == x
    assert refine(Abs(x), Q.negative(x)) == -x
    assert refine(sqrt(x**2)) == sqrt(x**2)


def test_assuming_context():
    before = len(global_assumptions)
    with assuming(Q.positive(y)):
        assert ask(Q.positive(y + 1)) is True
    assert len(global_assumptions) == before
    assert ask(Q.positive(y + 1)) is None


def test_predicate_repr():
    assert str(Q.positive(x)) == 'Q.positive(x)'
