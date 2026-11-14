"""Characterization tests for sympy.ntheory (record current behaviour)."""
from sympy.utilities.pytest import raises

from sympy import Rational, sieve
from sympy.ntheory import (
    factorint, primerange, isprime, nextprime, prevprime, totient, divisors,
    divisor_count, divisor_sigma, mobius, n_order, primitive_root,
    legendre_symbol, jacobi_symbol, sqrt_mod, is_quad_residue, perfect_power,
    multiplicity, primepi, prime, discrete_log, is_primitive_root,
    reduced_totient, npartitions, nthroot_mod, multinomial_coefficients,
    quadratic_residues, primorial, trailing, composite, compositepi,
    primefactors, is_nthpow_residue, egyptian_fraction, factorrat)
from sympy.ntheory.modular import crt, solve_congruence
from sympy.ntheory.continued_fraction import (
    continued_fraction_periodic, continued_fraction_reduce)
from sympy.ntheory.factor_ import (
    digits, core, smoothness, smoothness_p, antidivisors, udivisors)


def test_factorint_basic():
    assert factorint(360) == {2: 3, 3: 2, 5: 1}
    assert factorint(1) == {}
    assert factorint(0) == {0: 1}
    assert factorint(-12) == {2: 2, 3: 1, -1: 1}
    assert factorint(2**64 + 1) == {274177: 1, 67280421310721: 1}


def test_factorint_options():
    assert str(factorint(12, visual=True)) == '2**2*3**1'
    assert factorint(100, limit=3) == {2: 2, 5: 2}
    assert factorint(12, limit=-1) == {12: 1}
    assert factorrat(Rational(3, 4)) == {2: -2, 3: 1}


def test_factor_helpers():
    assert primefactors(60) == [2, 3, 5]
    assert multiplicity(2, 24) == 3
    assert perfect_power(27) == (3, 3)
    assert perfect_power(10) is False
    assert perfect_power(16, big=False) == (4, 2)
    assert core(24) == 6
    assert smoothness(60) == (5, 5)
    assert smoothness_p(60) == (
        -1, [(2, (2, 1, 1)), (3, (1, 2, 2)), (5, (1, 2, 4))])
    assert digits(123, 2) == [2, 1, 1, 1, 1, 0, 1, 1]
    assert trailing(8) == 3


def test_divisor_functions():
    assert divisors(12) == [1, 2, 3, 4, 6, 12]
    assert divisor_count(12) == 6
    assert divisor_sigma(12) == 28
    assert divisor_sigma(12, 2) == 210
    assert udivisors(12) == [1, 3, 4, 12]
    assert antidivisors(10) == [3, 4, 7]
    assert totient(36) == 12
    assert reduced_totient(15) == 4
    assert mobius(30) == -1
    assert mobius(12) == 0


def test_totient_error():
    raises(ValueError, lambda: totient(0))


def test_primality_and_generation():
    assert isprime(97) and isprime(2**61 - 1)
    assert not isprime(1) and not isprime(-3)
    assert nextprime(100) == 101
    assert nextprime(10, 2) == 13
    assert nextprime(-1) == 2
    assert prevprime(100) == 97
    assert list(primerange(10, 30)) == [11, 13, 17, 19, 23, 29]
    assert list(primerange(20, 10)) == []
    assert list(sieve.primerange(1, 20)) == [2, 3, 5, 7, 11, 13, 17, 19]
    assert prime(10) == 29
    assert primepi(100) == 25
    assert composite(4) == 9
    assert compositepi(10) == 5
    assert primorial(4) == 210


def test_prime_errors():
    raises(ValueError, lambda: prime(0))


def test_residues():
    assert legendre_symbol(2, 7) == 1
    assert legendre_symbol(0, 7) == 0
    raises(ValueError, lambda: legendre_symbol(2, 9))
    assert jacobi_symbol(3, 7) == -1
    assert is_quad_residue(2, 7) is True
    assert is_quad_residue(3, 7) is False
    assert quadratic_residues(7) == [0, 1, 2, 4]
    assert sqrt_mod(4, 7) == 2
    assert sqrt_mod(5, 7) is None
    assert sqrt_mod(2, 7, all_roots=True) == [3, 4]
    assert sqrt_mod(3, 7, all_roots=True) == []
    assert nthroot_mod(8, 3, 7, all_roots=True) == [1, 2, 4]
    assert is_nthpow_residue(2, 3, 7) is False


def test_orders_and_roots():
    assert n_order(3, 7) == 6
    assert primitive_root(7) == 3
    assert primitive_root(8) is None
    assert is_primitive_root(3, 7) is True
    assert discrete_log(7, 3, 5) == 5


def test_crt():
    assert crt([3, 5], [2, 3]) == (8, 15)
    assert solve_congruence((2, 3), (3, 5)) == (8, 15)


def test_partitions_and_multinomial():
    assert npartitions(10) == 42
    assert multinomial_coefficients(2, 3) == {
        (0, 3): 1, (3, 0): 1, (1, 2): 3, (2, 1): 3}


def test_continued_fractions():
    assert continued_fraction_periodic(3, 2, 5) == [2, [1]]
    assert continued_fraction_reduce([1, 2, 3]) == Rational(10, 7)


def test_egyptian_fraction():
    assert egyptian_fraction(Rational(5, 6)) == [2, 3]
