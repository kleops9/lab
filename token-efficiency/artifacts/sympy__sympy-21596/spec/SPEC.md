# Spec: `sympy/sets/handlers/`

## Purpose

This package holds the pairwise, type-dispatched implementations behind the `sympy.sets` operations. Every module defines overloads of one function using `sympy.multipledispatch.dispatch`, keyed on the classes of the arguments. `sympy/sets/handlers/__init__.py` is empty. Handlers do not register themselves on import of the package, so each module must be imported for its overloads to exist. Callers import them lazily, or `sympy/sets/__init__.py` imports them (see Comparison).

Each module re-defines one name many times (hence `# noqa:F811`). The `@dispatch` decorator collects the overloads into one `Dispatcher` per function name. Dispatchers are per name and per module namespace. `_set_add` and `_set_sub` do not share dispatchers.

## Modules

| File | Dispatched function(s) | Signature types | Role |
|---|---|---|---|
| `union.py` | `union_sets(a, b)` | `Set` pairs | Pairwise union simplification |
| `intersection.py` | `intersection_sets(a, b)` | `Set` pairs | Pairwise intersection simplification |
| `issubset.py` | `is_subset_sets(a, b)` | `Set` pairs | Fuzzy subset test |
| `comparison.py` | `_eval_is_eq(lhs, rhs)` | `Set`/`Basic` | Equality of sets, used by `is_eq` and `Eq` |
| `functions.py` | `_set_function(f, x)` | `(FunctionClass or Lambda, Set)` | Image of a set under a function |
| `add.py` | `_set_add`, `_set_sub` | `Basic`/`Expr`/`Interval` | Set arithmetic |
| `mul.py` | `_set_mul`, `_set_div` | `Basic`/`Expr`/`Interval` | Set arithmetic |
| `power.py` | `_set_pow` | `Basic`/`Set`/`Expr`/`Interval` | Set arithmetic |

### union.py
Handlers cover:
- the infinite number sets (`Naturals0`+`Naturals`, `Rationals`+`Naturals`/`Naturals0`, `Reals`+`Naturals`/`Naturals0`/`Rationals`);
- `Integers` with a `Set`;
- `ComplexRegion` with a `Set`;
- `EmptySet` and `UniversalSet` with a `Set`;
- `ProductSet`;
- `Interval`+`Interval`, `Interval`+`UniversalSet`, `Interval`+`Set`;
- `FiniteSet`+`FiniteSet` and `FiniteSet`+`Set`;
- a `(Set, Set)` fallback that returns `None`.

### intersection.py
Handlers cover:
- `ConditionSet`;
- `Naturals`, `Integers`, `Rationals`, `Reals` and `Interval` combinations;
- `ComplexRegion`;
- `Range` with `Range`, `Interval`, `Naturals` or `Integers`. `Range`+`Range` is the largest, solving a linear Diophantine problem;
- `ImageSet`+`Set`, a large handler that solves with `solveset`, `diophantine` and `_solveset_multi`;
- `ProductSet`;
- `Interval`+`Interval`;
- `EmptySet`, `UniversalSet`, `FiniteSet`.

The module also has the helper `_intlike_interval(a, b)`. The `(Set, Set)` fallback returns `None`.

### issubset.py
- `_inf_sets` is a module-level list of the infinite number sets.
- Overloads cover `Interval`, `Range`, `FiniteSet`, `Union`, `Rationals`, `Complexes` and `ProductSet` combinations.
- The `(Set, Set)` fallback returns `None`.

### comparison.py
- `Interval` vs `FiniteSet` (either order) gives `False`.
- `Interval` vs `Interval` gives `And(Eq(left), Eq(right), open flags equal)`. This may be a symbolic relational.
- `FiniteSet` vs `FiniteSet` checks that every element of each side outside the other is contained, via `fuzzy_and`. The result is wrapped in `tfn[...]`, which maps `True`/`False`/`None` to the sympy booleans or `None`.
- `ProductSet` vs `ProductSet` gives `False` if the lengths differ. Otherwise it applies `fuzzy_and` over `is_eq` of the components.
- `(Set, Basic)` gives `False` (a set never equals a non-set).
- `(Set, Set)` is mutual `is_subset`.

### functions.py
`FunctionUnion = (FunctionClass, Lambda)`. Overloads:
- `FiniteSet` gives `FiniteSet(*map(f, x))`.
- `Lambda` on `Interval` is the large handler. It uses critical points from `solveset(diff)`, limits at the endpoints, and `Min`/`Max`. It special-cases periodic functions and `Float` bounds.
- `FunctionClass` on `Interval` handles `exp`, `log` and similar.
- `Union` maps over the arguments.
- `Intersection` is handled by its own overload (not read in detail; see source).
- `EmptySet` gives the empty set.
- `Range`, `Integers`, `Naturals` and `Reals` have special handling: integer-affine and monotone maps, and linear and quadratic forms.

The fallback for `(FunctionClass, Set)` returns `None`. `Reals` delegates to `Interval(-oo, oo)`.

### add.py, mul.py, power.py
Scalar interval arithmetic.
- `(Basic, Basic)` returns `None`, meaning "not handled".
- `(Expr, Expr)` returns plain `x+y`, `x-y`, `x*y`, `x/y` or `x**y`.
- `(Interval, Interval)` uses interval arithmetic. For example, add combines the starts and the ends, and `open` flags are OR-ed.
- `add.py` also has `(Interval, Infinity)` and `(Interval, NegativeInfinity)` overloads. In `_set_sub`, `(Interval, NegativeInfinity)` returns `FiniteSet(-oo)`, the same as `(Interval, Infinity)`. That looks suspicious but is current behaviour. The module header says these functions "are clearly not tested and are broken in a number of ways".
- `power.py` has `(Set, Set)` returning an `ImageSet`, `(Interval, Zero)` returning `{1}`, `(Interval, Integer)`, and `(Interval, Infinity)`/`(Interval, NegativeInfinity)`. The `NegativeInfinity` case calls `set_div(1, b)` and then the `oo` case.

## How the pieces fit

Callers (all in `sympy/sets/sets.py` unless noted):
- `simplify_union(args)` loops over pairs and calls `union_sets(s, t)`. Its result may be `None` (no rule), a single set, or a Python `set` of sets that replaces the pair. `simplify_intersection(args)` loops over pairs and calls `intersection_sets(s, t)`, whose result is `None` or one set. If nothing simplifies, both return an unevaluated `Union(..., evaluate=False)` or `Intersection(..., evaluate=False)`.
- `Set.is_subset` first applies cheap checks and `_eval_is_subset`/`_eval_is_superset`. It then calls `is_subset_sets(self, other)`. Finally it falls back to `self.intersect(other) == self`. A `None` handler result means "unknown".
- `set_add`, `set_sub`, `set_mul`, `set_div` and `set_pow` call `_apply_operation(op, x, y, commutative)`.
  - It first expands `FiniteSet` arguments elementwise.
  - It then tries `op(x, y)`, and `op(y, x)` if commutative.
  - If the result is still `None`, it builds an `ImageSet` over a `Lambda`.
  - `sympy/sets/setexpr.py` (`SetExpr` operators) is the public entry point for these.
- `set_function(f, x)` calls `_set_function`. It is used by `imageset` (`sets.py`, around line 2289) and `SetExpr._eval_func` in `setexpr.py` (line 84).
- `sympy/sets/__init__.py` imports `_eval_is_eq` from `comparison`. This registers the dispatcher overloads on the same `_eval_is_eq` dispatcher that `sympy/core/relational.py` defines. `is_eq` in core calls `_eval_is_eq(lhs, rhs)` and retries with swapped arguments. `Eq` and `Ne` use it.
- `sympy/geometry/entity.py` imports `union_sets` and `intersection_sets` from these modules and adds `GeometryEntity` overloads. Geometry therefore relies on the same dispatchers and extends them.
- Handlers call back into `sympy.sets` classes, `solveset`, `diophantine`, `limit`, `imageset` and `Eq`. They sit above `sets.py`, so imports from `sets.py` are lazy inside it to avoid cycles.

## Contracts and invariants

- **Return `None` for "don't know"** in `union_sets`, `intersection_sets`, `is_subset_sets` and `_set_function`. Callers treat `None` as "try something else". Do not raise for unsupported type pairs. The `(Set, Set)` fallback gives `None`.
- `is_subset_sets` returns `True`, `False` or `None`. Some branches fall off the end and return `None` implicitly (for example `Interval`/`Interval` when no check fires).
- `_eval_is_eq` returns `True`, `False`, `None` or a symbolic boolean such as an `And`. It never raises for sets.
- `union_sets` may return a Python `set` (for example `{new_a, b}` or `{FiniteSet(...), b}`) to mean "replace the pair by these". `intersection_sets` must return a single set or `None`.
- Dispatch is symmetric only when explicitly written. Many handlers are one-sided (for example `Interval`+`Naturals` and `Naturals`+`Interval` are separate overloads). When adding a handler, add both orders. Ambiguity warnings from multipledispatch indicate overlapping signatures.
- Handlers must be pure. They return new sets and do not mutate arguments. Sets are immutable.
- Set arithmetic with a non-set scalar goes through `ImageSet` of a `Lambda` with a `Dummy`. Two sets give an unevaluated `ImageSet` with two variables.
- Edge cases: `EmptySet` and `UniversalSet` have their own overloads in `union.py` and `intersection.py`. Infinite endpoints are handled explicitly in `add.py` and `power.py`. Symbolic endpoints give `None`/unevaluated results via `fuzzy_bool`.

## Tests

There are no tests inside `handlers/`. Coverage is in `sympy/sets/tests/` (`test_sets.py`, `test_setexpr.py`, `test_contains.py`, `test_conditionset.py`, `test_powerset.py`, `test_ordinals.py`). Related: `sympy/solvers/tests/test_solveset.py`, `sympy/core/tests/test_relational.py` and `sympy/geometry/tests`.

```
./t python -m pytest sympy/sets -q
./t python -m pytest sympy/sets/tests/test_sets.py -q -k "is_subset or union or intersect"
./t python -m pytest sympy/sets/tests/test_setexpr.py -q
```
The repo's own runner is `bin/test sympy/sets` or `python -c "import sympy; sympy.test('sets')"`. Doctests: `bin/doctest sympy/sets`.
