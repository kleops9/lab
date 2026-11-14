# Specification: `sympy/stats/`

Probability and random-variable (RV) support for SymPy. Users build RVs
(`Die`, `Normal`, `Poisson`, ...) and ask questions with `P`, `E`, `density`,
`variance`, etc. All objects are SymPy `Basic` subclasses (immutable, with `args`).

## Module map

| File | Purpose |
|---|---|
| `__init__.py` | Public API. Imports and re-exports the `__all__` of `rv_interface`, `frv_types`, `crv_types`, `drv_types`, `symbolic_probability`. Anything not in a module's `__all__` is not public. |
| `rv.py` | Core abstractions and generic query functions (below). |
| `rv_interface.py` | User-facing wrappers: `P`/`E` (aliases of `probability`/`expectation`, defined in the module body), `moment`, `variance`, `standard_deviation` (exported as `std`), `covariance`, `correlation`, `cmoment`, `smoment`, `skewness`. Re-exports `density`, `given`, `where`, `sample`, `cdf`, etc. from `rv.py`. All are built on `expectation`. |
| `frv.py`, `frv_types.py` | Finite discrete RVs. `frv.py`: `FiniteDomain`, `SingleFiniteDomain`, `ProductFiniteDomain`, `ConditionalFiniteDomain`, `FiniteDensity` (a dict), `SingleFiniteDistribution`, `FinitePSpace`, `SingleFinitePSpace`, `ProductFinitePSpace`. `frv_types.py`: `FiniteRV`, `DiscreteUniform`, `Die`, `Bernoulli`, `Coin`, `Binomial`, `Hypergeometric`, `Rademacher`, each with a `*Distribution` class. Computation enumerates the domain. |
| `crv.py`, `crv_types.py` | Continuous RVs. `crv.py`: `ContinuousDomain` and Single/Product/Conditional variants, `ContinuousDistribution`, `SingleContinuousDistribution`, `ContinuousDistributionHandmade`, `ContinuousPSpace`, `SingleContinuousPSpace`, `ProductContinuousPSpace`. `crv_types.py`: `ContinuousRV(symbol, density, set=Interval(-oo, oo))` plus about 40 named constructors (`Normal`, `Uniform`, `Exponential`, `Beta`, `Gamma`, `StudentT`, ... `WignerSemicircle`), each with a `*Distribution` class. Computation uses integration and `solveset`. |
| `drv.py`, `drv_types.py` | Infinite discrete RVs: `SingleDiscreteDistribution`, `SingleDiscreteDomain`, `SingleDiscretePSpace`; `Poisson(name, lamda)`, `Geometric(name, p)`. Computation uses `summation`. Support is the minimum (single variable only, no product/conditional spaces). |
| `symbolic_probability.py` | Unevaluated `Probability`, `Expectation`, `Variance`, `Covariance` (`Expr` subclasses). They support `rewrite(Integral)`, `rewrite(Probability)`, `evaluate_integral()`, and `doit()` (linearity expansion). `Expectation(expr)` returns `expr` unchanged if it has no `RandomSymbol`. |
| `error_prop.py` | `variance_prop(expr, consts=(), include_covar=False)`: first-order variance propagation for ordinary symbolic expressions. It returns an expression in `Variance(sym)`, plus `Covariance` terms if requested. It is not exported from the package. |

## Core design (`rv.py`)

- `RandomDomain`: a set of symbols plus a set of values. Variants are `SingleDomain`, `ProductDomain`, `ConditionalDomain` (a domain restricted by a condition).
- `PSpace`: a probability space of a domain plus a distribution. Variants are `SinglePSpace` and `ProductPSpace` (independent spaces combined). Subclasses are specialised per kind (flags `is_Finite`, `is_Continuous`; there is no discrete flag) and implement `probability`, `integrate`, `compute_density`, `compute_cdf`, `conditional_space`, `sample`, `where`.
- `RandomSymbol(Expr)`: the user-visible variable. It has `.symbol`, `.pspace`, `.is_real`. Arithmetic on it yields ordinary SymPy expressions that contain it.
- `random_symbols(expr)` returns a list of `RandomSymbol` atoms, or `[]` if `expr` has no `atoms` method.
- `pspace(expr)` returns the single pspace if all RVs share one, otherwise a `ProductPSpace` of them. It raises `ValueError` if `expr` has no RVs.
- `NamedArgsMixin`: exposes `args` by name through `_argnames`; an unknown attribute raises `AttributeError`.
- `_value_check(cond, msg)` raises `ValueError(msg)` only when `cond == False`. An undecided symbolic condition passes.

Dispatch pattern: each generic function in `rv.py` finds `pspace(expr)` and delegates to the space. A new distribution family therefore needs a distribution class, a pspace, and a domain. `ProductPSpace` raises `ValueError("Overlapping Random Variables")` if the spaces share symbols. It picks `ProductFinitePSpace` or `ProductContinuousPSpace` only when all spaces are finite or all continuous; mixed or discrete-infinite products are not properly supported (it falls back to the base class).

## Generic functions and their behaviour

- `expectation(expr, condition=None, numsamples=None, evaluate=True, **kw)` (`E`):
  - Returns `expr` unchanged if it has no RVs.
  - With `numsamples`, it delegates to `sampling_E`.
  - With a `condition`, it computes `E(given(expr, condition))`.
  - It splits `Add` by linearity, otherwise calls `pspace.integrate(expr)`.
  - With `evaluate=False`, it returns an unevaluated `Integral`/`Sum` for continuous and discrete spaces.
- `probability(condition, given_condition=None, numsamples=None, evaluate=True, **kw)` (`P`):
  - Both arguments are sympified.
  - A non-relational, non-boolean `condition` or `given_condition` raises `ValueError`.
  - A condition of `true`/`false`, or a given condition of `False`, gives `1`/`0`.
  - With `numsamples`, it goes through `sampling_P`.
- `given(expr, condition)`:
  - Returns `expr` unchanged if the condition has no RVs or is pspace-independent of `expr`.
  - A bare RV as the condition means `Eq(rv, rv.symbol)`, so the RV is held fixed.
  - A single-RV equality is solved with `solveset` and substituted into `expr`.
  - Otherwise it builds a conditional pspace via `conditional_space` and swaps the symbols (`rs_swap`).
- `density(expr, condition=None, evaluate=True, numsamples=None)` returns:
  - a `FiniteDensity` (dict-like, with `.dict`) for finite spaces;
  - a `Lambda` for continuous and discrete spaces;
  - an unevaluated `Density` if `evaluate=False`.
- `cdf`, `characteristic_function`, `where` (the domain satisfying a condition), `dependent` and `independent` (via `pspace_independent` and shared symbols).
- `sample(expr, condition=None)` is `next(sample_iter(...))`. `sample_iter` tries `sample_iter_lambdify` and falls back to `sample_iter_subs` on `TypeError`. Both use rejection sampling for conditions and raise `ValueError` if a condition has free symbols. `numsamples` defaults to infinity.
- `sampling_P`, `sampling_E`, `sampling_density` are Monte-Carlo estimates. They use Python `random`, so results are not reproducible unless `random` is seeded.
- Continuous sampling inverts the CDF symbolically (`_inverse_cdf_expression`). It raises `NotImplementedError("Could not invert CDF")` if the inverse is not unique.

## Distribution constructors

- Signature is `Name(name, *params)`: `name` is a string or `Symbol`, and the result is a `RandomSymbol`. Each constructor goes through the module-local `rv(...)` helper.
- Parameters are sympified and validated by the distribution's `check` (static method) using `_value_check`. Bad values raise `ValueError` (for example non-positive `sigma`). Symbolic parameters are allowed.
- Distribution class attributes: `_argnames`, `set` (support), `pdf(x)`, and optional `_cdf` and `_characteristic_function` shortcuts. If those return `None`, the CDF or characteristic function is computed by integrating the pdf (`compute_cdf` returns a `Piecewise` that is zero below the left bound).
- `Die(name, sides=6)`, `Coin(name, p=1/2)`, `Bernoulli(name, p, succ=1, fail=0)`, `Binomial(name, n, p, succ=1, fail=0)`. `FiniteRV(name, density_dict)` does not validate that probabilities sum to 1. `Hypergeometric(name, N, m, n)`.

## Moment helpers (`rv_interface.py`)

- `moment(X, n, c=0, condition)` is `E((X-c)**n)`.
- `variance(X, condition)` is `cmoment(X, 2)`. A non-random `X` gives `0`.
- `covariance(X, Y)` is `E((X-E(X))*(Y-E(Y)))`. It raises `ValueError` unless both are random expressions.
- `correlation` is `covariance` divided by the product of `std`.
- `smoment(X, n)` is the standardised moment.
- `skewness` is `smoment(X, 3)`.

## Callers

- Inside: `symbolic_probability.py` imports `variance` and `covariance` from `sympy.stats` and `probability` and `expectation` from `rv.py`. `error_prop.py` uses `Variance` and `Covariance`. The `*_types.py` files only construct pspaces.
- Outside: the pretty, LaTeX and str printers have `Probability`, `Expectation`, `Variance` and `Covariance` printing and tests (`sympy/printing/**/tests`). `sympy/core/tests/test_args.py` constructs every class in this package and checks it round-trips through `args`, so any new `Basic` subclass needs an entry there. `setup.py` lists `sympy.stats` and `sympy.stats.tests`. The docs are in `doc/src/modules/stats.rst`. `sympy.stats.rv` imports `solveset`, `sympy.sets`, and `sympy.abc.x`.

## Invariants and gotchas

- Everything is symbolic, so results are exact SymPy values (`P(Die > 3)` gives `1/2`). Continuous results may contain `erf`, `Piecewise` and similar, so call `simplify`.
- `**kwargs` flow down to `doit` and `integrate`. Passing `evaluate=False` is the way to get an unevaluated integral.
- Domain, pspace and distribution objects are cached or hashed by `args`. Do not mutate them.
- `pspace_independent` checks whether symbol sets of two expressions overlap. Independent RVs are modelled only through `ProductPSpace`.
- `__init__.py` lists exports explicitly, so adding a distribution requires updating `__all__` in its `*_types.py` and the import list in `__init__.py`.

## Tests

Tests are in `sympy/stats/tests/`: `test_rv.py`, `test_finite_rv.py`, `test_discrete_rv.py`, `test_mix.py`, `test_symbolic_probability.py`, `test_error_prop.py`. There is no `test_continuous_rv.py` in this checkout. Doctests are in the docstrings.

```
./t python bin/test sympy/stats                       # all tests (pytest is not installed)
./t python bin/test sympy/stats/tests/test_rv.py
./t python bin/doctest sympy/stats
```

Current state in this environment (an old SymPy running on a newer Python): `bin/test sympy/stats` gives 37 passed, 1 expected failure and 10 exceptions. `bin/doctest sympy/stats` gives 36 passed and 39 failed. Establish a baseline before changing code, then compare.
