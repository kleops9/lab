# Spec: `sympy/ntheory/`

Number-theory package: primes, factorization, modular arithmetic, residues,
partitions, continued/Egyptian fractions. Pure Python (optional gmpy via
`sympy.core.compatibility`/`HAS_GMPY`). Public API is re-exported (and listed
in `__all__`) from `sympy/ntheory/__init__.py`; many names are also re-exported
from top-level `sympy`.

## Modules

### `generate.py` — prime generation
- `Sieve` (class) and the shared instance `sieve`: growing sieve of Eratosthenes
  storing `_list` (primes), `_tlist` (totients), `_mlist` (Möbius) as `array`s.
  Methods: `extend(n)`, `extend_to_no(i)`, `primerange(a, b)`, `search(n)`
  (returns `(lo, hi)` indices bracketing n; equal if n is prime),
  `totientrange`, `mobiusrange`, `_reset()`; supports `in`, indexing
  (1-based; index <1 raises `IndexError`) and slices. `extend(n)` raises
  `ValueError` if n < 2. The sieve only grows; it is global mutable state.
- `prime(nth)`: nth prime (1-based; `ValueError` if <1). `primepi(n)` is a
  `Function` (number of primes ≤ n; `ValueError` for non-real; 0 for n<2;
  oo-aware). `composite(nth)`, `compositepi(n)` likewise (`composite(1)==4`).
- `nextprime(n, ith=1)`, `prevprime(n)` (`ValueError("no preceding primes")` for
  n<3), `primerange(a, b)` (generator, half-open `[a, b)`, empty if a>=b),
  `randprime(a, b)` (`ValueError` if none), `primorial(n, nth=True)` (n>=1),
  `cycle_length(f, x0, nmax=None, values=False)` (Brent cycle finder; generator).
- Helpers `_azeros`, `_aset`, `_arange`.

### `primetest.py` — primality
- `isprime(n)`: bool. Non-integers (e.g. `13.0`) → False (not an error); n<2
  and negatives → False. Path: small-prime trial division → table lookup for
  n≤23001 → bisect in the existing sieve if big enough → deterministic
  Miller–Rabin bases for n < 2^64 (definitive) → strong BPSW above (probable
  only; no known counterexamples). Uses gmpy if available.
- `mr(n, bases)`, `is_square(n, prep=True)`, `is_euler_pseudoprime`,
  `is_lucas_prp`, `is_strong_lucas_prp`, `is_extra_strong_lucas_prp`; private
  `_lucas_sequence`, `_lucas_selfridge_params`, `_lucas_extrastrong_params`.

### `factor_.py` — factorization and arithmetic functions (largest file)
- `factorint(n, limit=None, use_trial=True, use_rho=True, use_pm1=True,
  verbose=False, visual=None, multiple=False)` → `{prime: exp}`. `factorint(1)`
  = `{}`, `factorint(0)` = `{0: 1}`, negative n adds `-1: 1`. With `limit`,
  factorization is partial (remaining cofactor may be composite and is stored
  as a key). `visual=True` returns a string/Mul; `multiple=True` returns a
  list with repeats. Pipeline: `_factorint_small` / `_trial` → perfect-power
  check → `pollard_rho` → `pollard_pm1`; `_check_termination` ends early
  (private `StopIteration` control flow).
- `factorrat(rat, ...)` (negative exponents for denominator), `primefactors`,
  `divisors`/`proper_divisors(n, generator=False)` (sorted lists; n=0 → `[]`),
  `divisor_count`, `proper_divisor_count`, `udivisors`, `udivisor_count`,
  `antidivisors`, `antidivisor_count`, `core`, `digits`, `smoothness`,
  `smoothness_p`, `trailing`, `multiplicity(p, n)` (`ValueError` if p<2 or
  n==0; accepts Rationals), `perfect_power(n, candidates=None, big=True,
  factor=True)` (returns `(base, exp)` or False; `ValueError` if n≤0),
  `pollard_rho` (`ValueError` n≤4), `pollard_pm1` (`ValueError` n≤3 or B≤2);
  both return a factor or None.
- `Function` subclasses with `eval` (evaluate on Integers, stay unevaluated
  for symbols; `ValueError` for non-positive ints): `totient`, `reduced_totient`,
  `divisor_sigma(n, k=1)`, `udivisor_sigma`, `primenu`, `primeomega`.
- Perfect numbers: `mersenne_prime_exponent(nth)` (1..51), `is_perfect`,
  `is_mersenne_prime`, `abundance`, `is_abundant`, `is_deficient`, `is_amicable`.
- Only some names are exported in `__init__`; `udivisors`, `antidivisors`,
  `core`, `digits`, `smoothness*` must be imported from `factor_`.

### `residue_ntheory.py` — modular residues
`n_order(a, n)` (`ValueError` unless coprime), `primitive_root(p)` (p>0;
None if none), `is_primitive_root(a, p)`, `sqrt_mod(a, p, all_roots=False)`
(None if no root), `sqrt_mod_iter`, `quadratic_residues(p)` (sorted list),
`is_quad_residue(a, p)` (p>0), `is_nthpow_residue(a, n, m)`,
`nthroot_mod(a, n, p, all_roots=False)` (`NotImplementedError` for composite
p in general), `legendre_symbol(a, p)` (`ValueError` unless odd prime),
`jacobi_symbol(m, n)` (n odd positive, else `ValueError`), `mobius` (Function;
`TypeError` for non-integers, `ValueError` n≤0 ints), `discrete_log(n, a, b,
order=None, prime_order=None)` (dispatches to trial-mul, baby-step/giant-step,
Pollard rho, Pohlig–Hellman by size/order; `ValueError` if log doesn't exist).

### `modular.py` — CRT (NOT re-exported in `__init__`)
`crt(m, v, symmetric=False, check=True)` → `(x, M)` or None; `crt1`, `crt2`,
`solve_congruence(*pairs, **hint)` (non-coprime moduli OK; None if
inconsistent; hints `check`, `symmetric`), `symmetric_residue(a, m)`. Depends
on `sympy.polys` (`gf_crt*`, `ZZ`) — beware circular imports.

### Others
- `partitions_.py`: `npartitions(n)` (Hardy–Ramanujan–Rademacher, cached,
  mpmath-based; n<0 → 0).
- `multinomial.py`: `binomial_coefficients(n)` (dict `{(k, n-k): C}`),
  `binomial_coefficients_list`, `multinomial_coefficients(m, n)` (dict),
  `multinomial_coefficients_iterator` (not exported in `__init__`).
- `continued_fraction.py`: `continued_fraction(a)` (dispatch: periodic if
  quadratic irrational else finite), `continued_fraction_periodic(p, q, d=0,
  s=1)`, `continued_fraction_reduce(cf)`, `continued_fraction_iterator(x)`
  (generator for a Rational), `continued_fraction_convergents(cf)`.
- `egyptian_fraction.py`: `egyptian_fraction(r, algorithm="Greedy")` → sorted
  list of unit-fraction Rationals summing to r (algorithms Greedy, Graham
  Jewett, Takenouchi, Golomb; handles r>1 via harmonic `egypt_harmonic`;
  `ValueError` for unknown algorithm, negative r).
- `bbp_pi.py`: `pi_hex_digits(n, prec=14)` — hex digits of π via BBP (not
  exported).

## Dependencies
Internal: `generate` ← `primetest` (sieve) ↔ lazily; `factor_` imports
`isprime`, `sieve`, `primerange`, `nextprime`; `residue_ntheory` uses
`factorint`, `isprime`, `sieve`, `primitive_root` etc.; `modular` uses
`isprime` and `sympy.polys`. Outward: depends on `sympy.core` (`Function`,
`as_int`, `igcd`, `integer_nthroot`, `S`).

Callers outside: `sympy/core` (`numbers.py` → `factorrat`, `perfect_power`,
`isprime`; `power.py` → `totient`, `multiplicity`; `mul.py` →
`multinomial_coefficients_iterator`, `multiplicity`), `sympy/polys`
(factortools, galoistools, numberfields, polyroots, …), `sympy/functions`
(combinatorial `factorials`/`numbers`, trigonometric, exponential),
`sympy/assumptions/handlers/ntheory.py` (`isprime`), `sympy/solvers`
(diophantine, solveset), `sympy/crypto`, `sympy/combinatorics`,
`sympy/simplify`, `sympy/discrete`, `sympy/integrals`, `sympy/physics/quantum/shor.py`.
Keep imports inside functions where cycles with `core`/`polys` exist.

## Conventions
- Integer arguments are normalized with `as_int` (non-integers raise
  `ValueError`, except `isprime`, which returns False). Results are Python
  ints (or sympy Integers from `Function` classes), not floats.
- Many routines return `None` for "no answer" rather than raising.
- Doctests in docstrings are part of the test suite.

## Tests
Tests live in `sympy/ntheory/tests/` (`test_generate.py`, `test_primetest.py`,
`test_factor_.py`, `test_modular.py`,
`test_multinomial.py`, `test_partitions.py`, `test_continued_fraction.py`,
`test_egyptian_fraction.py`, `test_bbp_pi.py`). There is no dedicated test file
for `residue_ntheory.py` here; its tests live elsewhere (e.g. under
`sympy/ntheory` doctests and other packages' tests) — verify before relying on it.
pytest is not installed in this environment; use SymPy's runner:
- All: `./t python bin/test sympy/ntheory` (≈56 pass, 1 skip).
- One file: `./t python bin/test sympy/ntheory/tests/test_primetest.py`
  (`-k name` filters).
- Doctests: `./t python bin/doctest sympy/ntheory`.
