# Spec: `sympy/simplify/`

Expression-rewriting routines. Everything here takes a SymPy expression (sympified where noted) and returns an equivalent, usually "simpler", expression. Nothing mutates its input (expressions are immutable). Public names are re-exported from `sympy/simplify/__init__.py` and from top-level `sympy`.

## Modules

| File | Purpose / main API |
|---|---|
| `simplify.py` | Heuristic driver `simplify`, plus misc helpers: `separatevars`, `posify`, `hypersimp`, `hypersimilar`, `signsimp`, `logcombine`, `inversecombine`, `besselsimp`, `kroneckersimp`, `nthroot`, `nsimplify`, `clear_coefficients`, `nc_simplify`, `bottom_up`, `walk`, `sum_simplify`, `product_simplify`, `factor_sum`, `sum_combine`, `sum_add`, `product_mul`. |
| `trigsimp.py` | `trigsimp` (dispatches on `method=`: `'matching'` default, `'groebner'`, `'combined'`, `'fu'`, `'old'`), `trigsimp_groebner`, `trigsimp_old`, `futrig`, `exptrigsimp`. |
| `fu.py` | Fu et al. trig simplification: `fu`, `FU` (dict of the TR* transforms `TR0`…`TR22`, `TRmorrie`, `TRpower`, …), `L` (op-count measure), `hyper_as_trig`, `sincos_to_sum`, `trig_split`. |
| `powsimp.py` | `powsimp` (combine powers with same base/exponent), `powdenest` (denest `(x**a)**b`). |
| `radsimp.py` | `radsimp` (rationalize denominators), `collect`, `rcollect`, `collect_sqrt`, `collect_const`, `fraction`, `numer`, `denom`, `rad_rationalize`, `split_surds`, `fraction_expand` etc. |
| `sqrtdenest.py` | `sqrtdenest` (denest nested square roots), `is_sqrt`, `sqrt_depth`, `is_algebraic`, `sqrt_biquadratic_denest`; internal `SqrtdenestStopIteration`. |
| `ratsimp.py` | `ratsimp` (common denominator + cancel via polynomial gcd), `ratsimpmodprime` (modulo prime ideal using Groebner basis). |
| `combsimp.py`, `gammasimp.py` | `combsimp` (factorial/binomial/rf/ff simplification; implemented by rewriting to gamma, calling `gammasimp`, rewriting back), `gammasimp` (gamma simplification; helper class `_rf`). |
| `hyperexpand.py` | `hyperexpand` (closed forms for `hyper`/`meijerg`), formula tables (`add_formulae`, `FormulaCollection`, `MeijerFormulaCollection`), operator classes (`ShiftA`, `UnShiftB`, `ReduceOrder`, …), `devise_plan`, `try_polynomial`, `try_lerchphi`. `hyperexpand_doc.py` only supports docs. |
| `cse_main.py`, `cse_opts.py` | `cse` (common subexpression elimination), with helpers `tree_cse`, `opt_cse`, `FuncArgTracker`, `match_common_args`, `reps_toposort`, `cse_separate`, `preprocess_for_cse`, `postprocess_for_cse`. `cse_opts.py`: `sub_pre`/`sub_post` (the `'basic'` optimization pair: rewrite `a - b` style subtractions to `a + (-1)*b` and back). |
| `epathtools.py` | `EPath` / `epath`: XPath-like selectors for subexpressions (`epath(path, expr, func)` selects/applies a function to matched nodes). |
| `traversaltools.py` | `use(expr, func, level=0, args=(), kwargs={})`: apply `func` at a given tree depth. |

## How they fit together

`simplify()` (in `simplify.py`) imports and orchestrates most others. Its pipeline, in order:

1. `sympify`; return `0` if `expr.is_zero`; if the object has `_eval_simplify`, delegate to it (matrices, relationals, Piecewise, etc. define this and receive `ratio, measure, rational, inverse, doit`).
2. `signsimp`; optional `inversecombine` (if `inverse=True`); non Add/Mul/Pow/exp args are simplified recursively; non-commutative goes through `nc_simplify`.
3. `bottom_up(... .normal())`, `powsimp`, `cancel`, `together`, `factor_terms`, picking the `shorter` (by `measure`) result at several steps.
4. `hyperexpand`, `piecewise_fold`, then conditionally `kroneckersimp`, `besselsimp`, `trigsimp(deep=True)`, `expand_log`/`logcombine`, `combsimp`, `sum_simplify`, `product_simplify`, units `quantity_simplify`.
5. Final `powsimp`/`cancel`/`factor_terms`/`exptrigsimp` choices, `radsimp` of denominators, sign normalization.
6. If `measure(result) > ratio * measure(original)` the original is returned.

Other dependencies: `trigsimp` uses `fu` (method `'fu'`, `futrig`) and Groebner machinery from `sympy.polys`; `combsimp` -> `gammasimp`; `radsimp` -> `sqrtdenest`; `simplify` uses `cse_opts`.

Importers from outside (roughly by count): `core`, `solvers`, `functions`, `integrals`, `matrices`, `series`, `polys`, `geometry`, `printing`, `concrete`, `calculus`, `codegen`, `utilities` (e.g. `utilities/codegen.py` and `codegen/ast.py` use `cse`; `core` uses `fraction`, `collect`, `powsimp` via lazy imports; matrices call `simplify` in `_eval_simplify`). Functions in `sympy.functions` call `hyperexpand`, `powdenest`, `unpolarify` partners lazily to avoid import cycles, so keep imports inside simplify modules of `sympy.functions` at function level where already so.

## Behaviour callers rely on

- `simplify(expr, ratio=1.7, measure=count_ops, rational=False, inverse=False, doit=True, **kwargs)`: never returns something with `measure > ratio*measure(input)`; `ratio=oo` skips that guard. `rational=True` converts Floats to Rationals first (`rational=None` converts then converts back with `nfloat`). Non-Basic atoms/leaves are returned as-is. Result is mathematically equal to the input but not canonical; the strategy may change.
- `trigsimp(expr, **opts)`: `method` option; unknown method raises `KeyError`. `deep=True` recurses into function args. `old=True` selects the old routine.
- `powsimp(expr, deep=False, combine='all', force=False, measure=count_ops)`: `combine` in `'all'|'exp'|'base'`, anything else raises `ValueError`. Without `force=True` base combination only occurs when it is valid for the assumptions (nonnegative bases / integer exponents). `powdenest(eq, force=False, polar=False)` similarly respects assumptions unless `force`.
- `radsimp(expr, symbolic=True, max_terms=4)`: rationalizes denominators with at most `max_terms` radical terms; `symbolic=False` leaves symbolic radicals alone.
- `fraction(expr, exact=False)` returns `(numer, denom)`; with `exact=True` negative exponents are not moved (only `x**-n` terms are split when exact is False). `numer`/`denom` are the components.
- `collect(expr, syms, func=None, evaluate=None, exact=False, distribute_order_term=True)`: returns an expression, or a dict `{power-key: coeff}` when `evaluate=False`; key `S.One` holds the remainder.
- `sqrtdenest(expr, max_iter=3)`: returns the input unchanged if it cannot denest; `sqrtdenest` expressions are checked with `sqrt_depth`.
- `ratsimp(expr)` returns `together`-style `p/q` with gcd cancelled; `ratsimpmodprime(expr, G, *gens, **args)` takes a Groebner basis list `G` and gens.
- `cse(exprs, symbols=None, optimizations=None, postprocess=None, order='canonical', ignore=())` returns `(replacements, reduced_exprs)`; `replacements` is a list of `(Symbol, expr)` in dependency order; if `exprs` is a single expression, `reduced_exprs` is still a list; matrices/MatrixSymbol inputs and `order='none'` are supported; `symbols` must be an infinite iterator (default `numbered_symbols('x')`, skipping names already used); `optimizations='basic'` uses `cse_opts`; `ignore` symbols are never extracted. Unknown `order` raises `ValueError`.
- `separatevars(expr, symbols=[], dict=False, force=False)` returns a product of single-variable factors; with `dict=True` a dict keyed by symbol plus `'coeff'`, or `None` if not separable.
- `posify(eq)` returns `(eq_with_positive_dummies, reverse_dict)`; `reverse_dict` maps dummies back, so `eq.subs(rev)` restores. Accepts iterables/dicts too.
- `nsimplify(expr, constants=(), tolerance=None, full=False, rational=None, rational_conversion='base10')`: Float -> Rational/closed form using mpmath `identify`; returns input if nothing found.
- `nthroot(expr, n, max_len=4, prec=15)` returns a shorter nth root expression or `None`.
- `hyperexpand(f, allow_hyper=False, rewrite='default', place=None)`: replaces `hyper`/`meijerg` with elementary/special functions when a formula is found; otherwise leaves them (unless `allow_hyper=False` turns up unevaluable `hyper`, which is also left intact).
- `combsimp(expr)` / `gammasimp(expr)`: only touch gamma/factorial/binomial/rf/ff-type subexpressions; leave other expressions untouched.
- `use(expr, func, level=0, ...)`: applies at that depth; `level` must be an int >= 0.
- `signsimp(expr, evaluate=None)` normalizes signs in Add/Mul/Relational args; honors `global_evaluate` when `evaluate is None`.
- Invariants: results are SymPy objects, equal to the input under valid assumptions; assumption-dependent transforms (powers, logs, roots) are gated on symbol assumptions unless `force=True`; none of these functions should raise on valid expressions they cannot improve — they return the input.

## Tests

Tests live in `sympy/simplify/tests/` (`test_simplify.py`, `test_trigsimp.py`, `test_fu.py`, `test_powsimp.py`, `test_radsimp.py`, `test_cse.py`, `test_hyperexpand.py`, `test_gammasimp.py`, `test_combsimp.py`, `test_ratsimp.py`, `test_epathtools.py`, `test_traversaltools.py`, `test_function.py`, `test_rewrite.py`). Run:

```
./t python -m pytest sympy/simplify/tests/test_cse.py -q
./t python -m pytest sympy/simplify -q          # whole package (slow)
./t python bin/test sympy/simplify              # SymPy's own runner (-k to filter)
./t python bin/doctest sympy/simplify           # docstring examples are tested too
```

Some tests are marked `@slow` (skipped by default in `bin/test`; use `--slow`) and `XFAIL` tests mark known gaps. Docstring examples are doctests, so keep them valid when changing behaviour.
