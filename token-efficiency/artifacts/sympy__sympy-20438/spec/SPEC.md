# SPEC: `sympy/core/` and `sympy/sets/handlers/` (SymPy 1.8.dev)

## 1. Overview

`sympy/core/` is the foundation of SymPy: the expression-tree base classes, the number tower, the arithmetic operations, symbols, functions, relationals, the assumptions system, caching and `sympify`. `sympy/sets/handlers/` holds the multiple-dispatch rule tables that `sympy/sets/` uses for set algebra: union, intersection, subset, equality, image sets and arithmetic on sets. Core knows nothing about sets, with one exception: `numbers.py` and `relational.py` register `_eval_is_eq` rules. Handlers sit above both core and `sympy.sets`.

## 2. `sympy/core/` modules

**Tree and metaclasses**
- `core.py`: `Registry` and `BasicMeta`. `BasicMeta` supplies class ordering and comparison, and records classes in `all_classes`.
- `basic.py`:
  - `Basic` is the root of every SymPy object. It uses `__slots__` and stores `args` (a tuple of `Basic`), `_mhash` and `_assumptions`. Subclasses are built with `cls(*args)`, and `func(*args)` rebuilds a node.
  - Main methods: `subs`, `xreplace`, `replace`, `find`, `has`, `atoms`, `free_symbols`, `match`, `rewrite`, `doit`, `sort_key`, `compare`, `copy`, `is_comparable`.
  - `Atom` is the base for leaf nodes. `preorder_traversal` and `_aresame` are helpers.
  - `as_Basic` is a helper in the same file.
- `singleton.py`: `Singleton` metaclass and `S` (`SingletonRegistry`). Singleton classes have exactly one instance, so `S.Zero is Integer(0)` holds. `S` also lazily resolves `S("string")` through `sympify`.
- `_print_helpers.py`: `Printable` mixin that provides `__str__`, `__repr__` and `_repr_latex_`.

**Expressions and operations**
- `expr.py`: `Expr(Basic, EvalfMixin)` and `AtomicExpr`. `Expr` carries the arithmetic dunders, which use `@sympify_return` and `call_highest_priority`. It also has the comparison dunders, `expand`, `coeff`, `as_coeff_*`, `series`, `diff`, `is_constant`, `equals`, `as_real_imag`, `as_numer_denom`, `getO`/`removeO` and `could_extract_minus_sign`. `ExprBuilder` and `unchanged` are also defined here.
- `operations.py`:
  - `AssocOp(Basic)` is the base for `Add` and `Mul`. `__new__` calls `flatten` unless `evaluate=False`, and `_from_args` builds a node without evaluating it.
  - `LatticeOp` is the base for `Union`, `Intersection`, `Min` and `Max`. `ShortCircuit` is its helper exception.
  - `AssocOpDispatcher` backs the `add` and `mul` objects defined in `add.py` and `mul.py`. It dispatches pairwise on handler classes.
- `add.py` (`Add`) and `mul.py` (`Mul`) implement canonical flattening and collection of terms and factors. `power.py` has `Pow`, with `integer_nthroot` and `integer_log` helpers. `mod.py` has `Mod`.
- `numbers.py`:
  - `Number`, `Float`, `Rational`, `Integer`. `Integer` caches small values.
  - Singletons: `Zero`, `One`, `NegativeOne`, `Half`, `Infinity`, `NegativeInfinity`, `NaN`, `ComplexInfinity`, `Exp1`, `Pi`, `GoldenRatio`, `EulerGamma`, `Catalan`, `ImaginaryUnit`, `TribonacciConstant`.
  - Also `AlgebraicNumber`, `mpf_norm`, `igcd` and `ilcm`.
  - It registers `_eval_is_eq` for `(NaN, Expr)` and `(Tuple, Number)`.
- `symbol.py`: `Str`, `Symbol`, `Dummy`, `Wild`, plus `symbols()` (range and comma syntax, `cls=`, `seq=`) and `var()`.
- `function.py`:
  - `FunctionClass`, `Application`, `Function`, `AppliedUndef`, `UndefinedFunction`, `WildFunction`.
  - `Derivative`, `Lambda`, `Subs`.
  - The functions `diff`, `expand`, `count_ops`, `expand_mul`, `expand_log` and similar.
  - Exceptions: `ArgumentIndexError`, `PoleError`, `BadSignatureError`, `BadArgumentsError`.
- `relational.py`: `Relational`, `Equality` (`Eq`), `Unequality` (`Ne`), `GreaterThan`, `LessThan`, `StrictGreaterThan`, `StrictLessThan` (`Ge`, `Le`, `Gt`, `Lt`). It also has `is_eq`, `is_neq`, `is_gt`, `is_ge`, `is_lt` and `is_le`. The `_eval_is_eq` dispatcher is declared there with base rules for `(Expr, Expr)`, `(Basic, Basic)` and the `Tuple` cases.
- `containers.py`: `Tuple`, `Dict` and `OrderedSet`. `evalf.py` has `EvalfMixin`, `N`, `evalf` and `PrecisionExhausted`. `exprtools.py` has `gcd_terms`, `factor_terms`, `Factors`, `Term` and `factor_nc`. `multidimensional.py` has `vectorize`. `trace.py` has `Tr`.

**Infrastructure**
- `sympify.py`: `sympify`, `_sympify` (strict), `SympifyError`, `CantSympify`, `kernS`.
- `assumptions.py`: `ManagedProperties` metaclass, `StdFactKB`, `assumptions`, `check_assumptions`, `failing_assumptions`, `common_assumptions`. It generates `is_<fact>` properties that call `_eval_is_<fact>` and cache the result.
- `facts.py`: `FactRules`, `FactKB`, `Prover` and `InconsistentAssumptions`. `logic.py`: `fuzzy_and`, `fuzzy_or`, `fuzzy_not`, `fuzzy_bool`, `fuzzy_xor`, `fuzzy_nand`, `_fuzzy_group`. `rules.py`: `Transform`.
- `cache.py`: `cacheit`, `clear_cache`, `CACHE`. `SYMPY_USE_CACHE=yes|no|debug` is read at import. `cacheit` results must be hashable and must not depend on mutable state.
- `parameters.py`: `global_parameters` is thread-local and has `evaluate` and `distribute`. `evaluate(x)` and `distribute(x)` are context managers.
- `decorators.py`: `deprecated`, `_sympifyit`, `call_highest_priority`, `sympify_method_args`, `sympify_return`.
- `compatibility.py`: `iterable`, `is_sequence`, `as_int`, `ordered`, `default_sort_key`, `with_metaclass`. `coreerrors.py` has `BaseCoreError` and `NonCommutativeExpression`. `backend.py` and `alphabets.py` are small. `__init__.py` re-exports the public names and defines the `S` and operator aliases. `benchmarks/` holds asv benchmarks.

## 3. `sympy/sets/handlers/` modules

Each module defines one name through repeated `@dispatch(TypeA, TypeB)` registrations, using `sympy.multipledispatch`. Each registration is a function with the same name, hence the `# noqa:F811` comments. `handlers/__init__.py` is empty.

| File | Dispatched name | Contract |
|---|---|---|
| `union.py` | `union_sets(a, b)` | Returns a simplified set, a Python `set` of sets, or `None` if there is no rule. |
| `intersection.py` | `intersection_sets(a, b)` | Returns a set or `None`. It covers `ConditionSet`, `Naturals`, `Integers`, `Range`, `Interval`, `Rationals`, `Reals`, `Complexes`, `ComplexRegion`, `ImageSet` and `ProductSet`. A helper, `_intlike_interval`, is defined in the module. |
| `issubset.py` | `is_subset_sets(a, b)` | Returns `True`, `False` or `None` (unknown). |
| `comparison.py` | `_eval_is_eq(lhs, rhs)` | A tri-state result for set equality. It covers `Interval`, `FiniteSet`, `ProductSet`, `Set`/`Basic` mixes, and so on. |
| `functions.py` | `_set_function(f, set)` | The image of a set under `f`. Returns `None` if there is no rule. It covers `FiniteSet`, `Interval` (monotonic and piecewise via `solveset`, `Min`/`Max` and `limit`), `Range`, `Union`, `ImageSet` and `Integers`/`Naturals`/`Reals`. |
| `add.py`, `mul.py`, `power.py` | `_set_add`, `_set_sub`, `_set_mul`, `_set_div`, `_set_pow` | Interval arithmetic on `Interval`, `FiniteSet`, `Union` and infinities. `add.py` carries a comment that it is untested and partly broken. |

## 4. How the pieces connect

- **Registration.** Handlers register on import. `sympy/sets/__init__.py` imports `handlers.comparison._eval_is_eq`. `sets.py` imports the other handler modules lazily inside the functions that need them, and `sympy/geometry/entity.py` imports `union_sets` and `intersection_sets` to add geometry rules.
- **Union and intersection.** `Union.__new__` and `Intersection.__new__` call `simplify_union` and `simplify_intersection` in `sympy/sets/sets.py`. These merge or filter the `FiniteSet`, `EmptySet` and `UniversalSet` arguments. Then they repeatedly call `union_sets(s, t)` or `intersection_sets(s, t)` on pairs until no rule fires. A rule that returns `None` means "I don't know". The leftovers are built with `evaluate=False`.
- **Subset.** `Set.is_subset` tries the `_eval_is_subset` and `_eval_is_superset` methods, then `is_subset_sets`, then falls back to comparing `intersect(other) == self`.
- **Set arithmetic.** `set_add`, `set_sub`, `set_mul`, `set_div`, `set_pow` and `set_function` in `sets.py` wrap the handlers via `_apply_operation`. It tries `_handle_finite_sets` first, then `op(x, y)`, then `op(y, x)` if the operation is commutative. As a last resort it builds an unevaluated `ImageSet`. `SetExpr` (`setexpr.py`) and `imageset` are the public entry points.
- **Equality.** `core.relational.is_eq` calls `_eval_Eq` on each side, then `_eval_is_eq(lhs, rhs)`, then the reversed call if the two dispatch to different rules. Handlers in `comparison.py`, `numbers.py`, `matrices` and `polys` all feed this.
- **Callers of core.** Practically every other package imports from `sympy.core`. Core modules import each other lazily to avoid cycles; `expr.py` imports `function` at the bottom of the file. `sympy.core` also depends on `sympy.multipledispatch`, `mpmath`, and lazily on `sympy.simplify`, `sympy.functions` and `sympy.polys`.

## 5. Behaviour callers rely on

- **Immutability and hashing.** `Basic` objects are immutable and hashable. Equality is structural (`==` compares type and args). `==` on `Expr` does not mean mathematical equality, so use `Eq` or `.equals`.
- **Canonical form.** `Add` and `Mul` order their args canonically. `evaluate=False` skips flattening, and `global_parameters.evaluate = False` does the same globally. Rebuilding with `expr.func(*expr.args)` gives back an equal object.
- **`sympify`.**
  - It converts ints to `Integer`, floats to `Float`, Python `str` through the parser, and iterables to `Tuple` or `FiniteSet`. It also converts objects with `_sympy_` and numpy types.
  - `strict=True` and `_sympify` raise `SympifyError` (a `ValueError`) instead of falling back to a string.
  - `rational=True` makes decimals `Rational`. `convert_xor` defaults to `True`, so `^` becomes `**`.
  - Classes that derive from `CantSympify` are not converted.
- **Arithmetic edge cases.** `0*oo`, `oo - oo` and `0/0` give `nan`. `zoo` is `ComplexInfinity`. `Pow` follows the principal branch. `Integer` and `Rational` are always exact, while `Float` has a binary precision, `_prec`.
- **Assumptions.**
  - `is_*` properties are three-valued (`True`, `False`, `None`). `None` means unknown, so use `fuzzy_*` helpers instead of `not`.
  - Each `Symbol` takes its assumptions as keywords, e.g. `real=True`. Contradictory input raises `InconsistentAssumptions`. `Dummy` is unique per instance. `Symbol` objects are cached by name and assumptions.
  - Relational `bool()` raises `TypeError` if the truth value is undetermined. `Eq(a, b)` returns a `BooleanAtom` if it can decide.
- **`symbols` and `var`.** `symbols('a b')`, `symbols('a:3')` and `symbols('a,b')` return a tuple, and a single name returns a single `Symbol`. A trailing comma forces a tuple. `cls=Function` makes undefined functions.
- **Set handler rules.**
  - Return `None` when unsure. Never guess.
  - Never return a set that is not mathematically equal to the operation's result.
  - Dispatch is resolved by the most specific type pair, and ambiguity warnings come from `multipledispatch`. Commutative rules are usually registered once. Callers try the swapped order when a pair returns `None`.
  - `is_subset_sets` has to return `True`, `False` or `None`. `union_sets` may return a Python `set`, but `intersection_sets` should return one set.
  - `functions.py` uses `Lambda` and treats non-`Lambda` callables conservatively.

## 6. Running the tests

The tests live in `sympy/core/tests/` and `sympy/sets/tests/`, where `sympy/sets/tests/` also covers the handlers. `pytest` is not installed in this environment, so use SymPy's runner:

```
./t python bin/test sympy/core/tests/test_basic.py     # one file
./t python bin/test sympy/core sympy/sets              # whole directories
./t python bin/test -k <substring> sympy/core          # filter by name
./t python -c 'import sympy; sympy.test("sympy/core")'
./t python bin/doctest sympy/core sympy/sets           # doctests
```

Passing `sympy/sets/tests/test_sets.py` as a single file collects 0 tests with this runner, so use the `sympy/sets` directory instead. Run with `SYMPY_USE_CACHE=no` to check that the code doesn't depend on the cache. `test_args.py` checks that every `Basic` subclass can be rebuilt from its args, so run it after you add a class.
