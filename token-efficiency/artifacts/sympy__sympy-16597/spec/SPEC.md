# SymPy (1.5.dev) spec: `assumptions`, `core`, `printing`, `tensor`

All paths are under `sympy/`. Layering: `core` is the base and imports nothing from the other three at module level, except lazily. `assumptions` builds on core `Boolean`/`Basic`. `printing` and `tensor` build on core. Nearly every other package (`functions`, `matrices`, `sets`, `solvers`, `simplify`, `logic`, `physics`, `utilities`) imports `core`. `sympy/__init__.py` re-exports the public names.

## core/

**Object model**
- `core/basic.py`: `Basic` is the root of all expressions. Its metaclass is `ManagedProperties`. It has `args`, `func`, `free_symbols`, `atoms`, `subs`, `xreplace`, `replace`, `has`, `rewrite`, `doit` and `preorder_traversal`. `Atom` is the leaf base class.
- `core/expr.py`: `Expr` (arithmetic, ordering, `expand`, `coeff`, `as_coeff_*`, `series` and similar), `AtomicExpr`, and `UnevaluatedExpr`.
- `core/core.py`: `BasicMeta` and the class registry `C`.
- `core/singleton.py`: `Singleton` metaclass and `S`, the registry of singletons (`S.One`, `S.Zero`, `S.true`, `S.Half` and so on).
- `core/operations.py`: `AssocOp` (flattening, `evaluate` kwarg) and `LatticeOp`.
- `core/add.py` (`Add`), `core/mul.py` (`Mul`), `core/power.py` (`Pow`), `core/mod.py` (`Mod`).
- `core/numbers.py`: `Number`, `Float`, `Rational`, `Integer`, `Zero`, `One`, `NaN`, `oo`, `zoo`, `pi`, `E`, `I`, `igcd`, `ilcm`, `mod_inverse`.
- `core/symbol.py`: `Symbol`, `Dummy` (unique per instance), `Wild`, `symbols()`, `var()`.
- `core/function.py`: `Function`, `Application`, `Lambda`, `Derivative`, `Subs`, `diff`, `expand` and its hints.
- `core/relational.py`: `Eq`, `Ne`, `Lt`, `Le`, `Gt`, `Ge`, `Equality`, `Unequality`.
- `core/containers.py`: `Tuple`, `Dict`, `OrderedSet`.
- `core/evalf.py`: `N` and `evalf`.
- `core/exprtools.py`: `gcd_terms`, `factor_terms`, `Factors`, `Term`.
- `core/multidimensional.py`: `vectorize`.
- `core/trace.py`: `Tr`.

**Assumptions machinery**
- `core/facts.py`: `FactRules`, `FactKB` and `InconsistentAssumptions`. A `FactKB` is a dict of `fact -> True/False`, and setting a fact deduces its consequences.
- `core/assumptions.py`: defines `_assume_rules` (the implication rules, such as `integer -> rational -> real`), `StdFactKB`, and `ManagedProperties`. For every fact, `ManagedProperties` creates an `is_<fact>` property, and each property is backed by `_eval_is_<fact>` methods. `_ask` caches results in `obj._assumptions`. The result is `True`, `False` or `None` (unknown). It never returns "maybe" strings.
- `core/logic.py`: `And`, `Or`, `Not`, `fuzzy_and`, `fuzzy_or`, `fuzzy_not`, `fuzzy_bool`. `core/rules.py`: `Transform`.

**Infrastructure**
- `core/sympify.py`: `sympify(a, locals, convert_xor=True, strict=False, rational=False, evaluate=None)` and `_sympify`, which is `strict=True`. It tries, in order: the `_sympy_` hook, the `converter` registry, string parsing through `sympy.parsing`, and iterables. It raises `SympifyError` (a `ValueError`) on failure. `CantSympify` opts a class out. `kernS` handles string kern edge cases.
- `core/cache.py`: `cacheit` is an LRU cache decorator. The `SYMPY_USE_CACHE` env var turns it on or off (`no` or `debug`). `clear_cache()`. Cached functions need hashable arguments.
- `core/evaluate.py`: the `evaluate(x)` context manager (global evaluation switch) and `distribute`.
- `core/compatibility.py`: Python 2/3 shims (`range`, `with_metaclass`, `string_types`, `ordered`, `iterable`, `as_int`). `core/decorators.py`: `call_highest_priority`, `deprecated`, `_sympifyit`. `core/coreerrors.py`: `BaseCoreError`. `core/backend.py`: `Backend` option.

**Invariants.** Expressions are immutable and hashable, and `Basic.__eq__` is structural. `Add`, `Mul` and the other `AssocOp`s canonicalise args (flatten, and sort when commutative), so `Add(a, b)` and `Add(b, a)` are equal. Operators sympify their operands, and unsympifiable operands return `NotImplemented` or raise `SympifyError`. `expr.func(*expr.args) == expr` is expected to hold for all classes (`core/tests/test_args.py` checks this). `Number` arithmetic is exact, and `Float` carries a precision.

## assumptions/

There are two systems. The old one is the `is_*` properties above. The new one is `ask`.

- `assumptions/ask.py`: `Q` (an `AssumptionKeys` instance with predicates such as `Q.real`, `Q.positive`, `Q.integer`, `Q.prime`, `Q.symmetric`), `ask(proposition, assumptions=True, context=global_assumptions)`, `register_handler`, `remove_handler`, `compute_known_facts`, `get_known_facts`, and `_extract_facts`.
  - `ask` returns `True`, `False` or `None`. It raises `ValueError` if the assumptions are inconsistent, and `TypeError` for non-Boolean input.
  - It first looks up the facts about the symbol. Then it calls the handlers registered for that predicate. Then it uses the known-facts implication tables to infer a result.
- `assumptions/ask_generated.py`: GENERATED tables (`get_known_facts_cnf`, `get_known_facts_dict`). Regenerate them with `bin/ask_update.py` after editing `get_known_facts` in `ask.py`. Do not edit them by hand.
- `assumptions/assume.py`: `Predicate` (callable, producing an `AppliedPredicate`, with its own handler list), `AppliedPredicate`, `AssumptionsContext` (a set), `global_assumptions` (the module-level instance), and `assuming(*assumptions)` (a context manager that temporarily adds to `global_assumptions`).
- `assumptions/handlers/`: `AskHandler` subclasses (in `__init__.py`) that dispatch on the class name of the expression via `Ask<Pred>Handler.<ClassName>` static methods. The modules are `calculus.py` (bounded, finite, infinity), `ntheory.py` (integer, prime, even, odd and so on), `order.py` (positive, negative, zero), `sets.py` (real, rational, algebraic), `matrices.py`, and `common.py` (`CommonHandler`, `TautologicalHandler`). A handler returns `True`, `False` or `None`. Returning `None` means "unknown", and the next handler is tried.
- `assumptions/refine.py`: `refine(expr, assumptions=True)` simplifies using the assumptions. It dispatches on the `_eval_refine` method of the expression or on the `handlers_dict` (`Abs`, `Pow`, `atan2`, `Relational`, among others). It returns the expression unchanged if nothing applies.
- `assumptions/satask.py` and `assumptions/sathandlers.py`: `satask` is a SAT-based alternative to `ask`. It uses `get_relevant_facts` and `class_fact_registry`, and it returns `True`, `False` or `None`. It depends on `sympy.logic.inference.satisfiable`.

External callers: `Expr.refine`, `functions` (`_eval_refine`), `solvers`, `simplify`, `sets`, `matrices`, `integrals` and `logic`.

## printing/

- `printing/printer.py`: `Printer` is the base class.
  - `_default_settings` is a dict, and an unknown setting raises `TypeError("Unknown setting ...")`.
  - `set_global_settings` sets class-wide defaults. `doprint(expr)` returns a string.
  - `_print` dispatches in this order: the object's `printmethod` (such as `_latex`), then `_print_<ClassName>` over the MRO, then `emptyPrinter`.
  - `printer_context` is a context manager.
- Front ends, each a function wrapping a Printer class:
  - `str.py`: `StrPrinter` and `sstr`, which back `str()`. `sstrrepr` is the repr variant.
  - `repr.py`: `ReprPrinter` and `srepr`.
  - `latex.py`: `LatexPrinter`, `latex`, `print_latex`. The `mode`, `itex` and `mat_str` settings are all handled in `latex()`.
  - `pretty/`: `PrettyPrinter`, `pretty`, `pretty_print` and `pprint` (`pretty.py`), plus `stringpict.py` (`stringPict`, `prettyForm`) and `pretty_symbology.py` (`pretty_use_unicode`, Unicode tables).
  - `mathml.py`: `mathml`, `print_mathml`, with content and presentation printers.
  - `dot.py`: `dotprint`.
  - `tree.py`: `print_tree`.
  - `python.py` (`python`), `mathematica.py` (`mathematica_code`), `lambdarepr.py` (`lambdarepr`, used by `lambdify`), `tableform.py`, `preview.py` (`preview`, which needs an external LaTeX), `gtk.py`.
- Code generators: `codeprinter.py` (`CodePrinter`, which extends `StrPrinter`, plus `AssignmentError`). The language printers extend it: `ccode.py`, `cxxcode.py`, `fcode.py`, `jscode.py`, `julia.py`, `octave.py`, `rcode.py`, `rust.py`, `glsl.py`, `pycode.py` (`pycode`, `PythonCodePrinter`, `MpmathPrinter`, `NumPyPrinter`, `SciPyPrinter`), `tensorflow.py`, `theanocode.py`, `llvmjitcode.py`. `ccode` and `fcode` raise `NotImplementedError` on unsupported constructs unless `error_on_reserved` or `allow_unknown_functions` is set, and `Piecewise` needs a final `(expr, True)` branch.
- `precedence.py`: `precedence(item)` and the `PRECEDENCE` tables. `conventions.py`: `split_super_sub` and `requires_partial`. `defaults.py`: `Printable`.
- `printing/__init__.py`: `init_printing` is in `interactive/printing.py` and is only re-exported from there.

Callers: `Basic.__str__` and `__repr__` use `sstr` and `srepr`, `lambdify` and `autowrap` use code printers, `sympy.interactive`, `utilities.codegen`, and `physics`. A class customises its own output by defining `_sympystr`, `_latex`, `_pretty`, `_ccode` and similar methods, or by adding a `_print_<Class>` method to a printer. Unknown objects fall back to `str()`.

## tensor/

- `tensor/indexed.py`: `Idx` (an integer index with optional bounds, which must be integer-valued, otherwise `TypeError`), `IndexedBase` (with a shape and optional strides), and `Indexed`, which is `A[i, j]`. `Indexed.free_symbols`, `.ranges` and `.indices` are available. `IndexException` is raised on a bad index or shape. Repeated indices are not summed here.
- `tensor/index_methods.py`: `get_indices(expr)` returns `(free_indices, symmetry_dict)`, and raises `IndexConformanceException` if the indices of a sum or product are inconsistent. `get_contraction_structure(expr)` returns a dict keyed by contraction indices.
- `tensor/functions.py`: `TensorProduct`.
- `tensor/array/`:
  - `ndim_array.py`: `NDimArray` and `ImmutableNDimArray` (a `Basic`).
  - Dense: `dense_ndim_array.py`, with `ImmutableDenseNDimArray` and `MutableDenseNDimArray`. Sparse: `sparse_ndim_array.py`, with `ImmutableSparseNDimArray` and `MutableSparseNDimArray`.
  - `mutable_ndim_array.py` is the base for the mutable classes. Aliases `Array` (immutable dense) and `MutableDenseNDimArray` are exported.
  - `arrayop.py`: `tensorproduct`, `tensorcontraction`, `derive_by_array`, `permutedims`.
  - Arrays are indexed by tuples of ints or slices, and a flat index is also accepted. Out of range raises `ValueError` or `IndexError`. Mutable arrays are unhashable.
- `tensor/tensor.py`: the abstract-index tensor algebra (canonicalisation with `canon_bp`, via `combinatorics`): `TensorIndexType`, `TensorIndex`, `TensorSymmetry`, `tensorsymmetry`, `TensorType`, `TensorHead`, `TensExpr`, `TensAdd`, `Tensor`, `TensMul`, `TensorElement`, `tensor_indices`, `tensor_heads`. `_TensorManager` and `_TensorDataLazyEvaluator` hold global state (component data, metrics). Contracted dummy indices must appear once covariant and once contravariant, otherwise `ValueError`.
- `tensor/toperators.py`: `PartialDerivative`.

Callers: `sympy.matrices` (`NDimArray` conversion and the `tolist` and `reshape` methods), `printing` (`_print_Indexed`, `_print_Tensor`, `_print_NDimArray`), `codegen`, `physics`, `diffgeom`.

## Tests

Tests live in `tests/` next to each package (`assumptions/tests`, `core/tests`, `printing/tests`, `printing/pretty/tests`, `tensor/tests`, `tensor/array/tests`). Use the runner built into the repo, as pytest may not be installed:

- `python bin/test sympy/core/tests/test_facts.py` runs one file. Add `-k name` to select tests.
- `python bin/test sympy/core sympy/assumptions sympy/printing sympy/tensor` runs everything for these packages.
- `python bin/doctest sympy/core` runs doctests. Doctests are part of CI and must pass.
- `python -c "import sympy; sympy.test('core')"` also works.
- In this environment, wrap each of these as `./t python bin/test ...`.
- With pytest (when available) use `pytest sympy/core/tests/test_basic.py`.
- The test files are `test_<module>.py`, and the `core/tests/test_args.py` suite is slow. After editing `ask.py` known facts, rerun `bin/ask_update.py`. The test `assumptions/tests/test_query.py` checks that the generated tables are up to date.
