# Spec: `sympy/matrices/` and `sympy/utilities/` (SymPy 1.1.2.dev)

## 1. `sympy/matrices/`

Explicit (concrete) matrices, matrix expressions (symbolic, shape-only), and helpers. Public names are re-exported in `matrices/__init__.py` and then by `sympy/__init__.py` (`from sympy import Matrix, eye, zeros, ...`).

### 1.1 Class hierarchy of concrete matrices

Layered by mixins; later layers depend on earlier ones.

- `common.py` – low-level mixins, each requiring `rows`, `cols`, `_new`, `__getitem__` (`MatrixRequired`):
  `MatrixShaping` (row/col ops, `reshape`, `hstack`, `vstack`, `row_join`, `col_join`, `extract`, `tolist`), `MatrixSpecial` (classmethods `zeros`, `ones`, `eye`, `diag`), `MatrixProperties` (`is_square`, `is_symmetric`, `is_zero`, `free_symbols`, `atoms`, ...), `MatrixOperations` (`T`, `H`, `C`, `trace`, `applyfunc`, `subs`, `xreplace`, `simplify`, `evalf`, `diff`-like ops), `MatrixArithmetic` (`+ - * ** /`, `__array__`-free elementwise ops), combined as `MatrixCommon`.
  Also: exceptions `MatrixError` > `ShapeError(ValueError)` > `NonSquareMatrixError`; `classof(A, B)` (picks result class by `_class_priority`); `a2idx` (index normalisation, negative indices, `IndexError` if out of range); `_MinimalMatrix` / `_MatrixWrapper` (test scaffolding used by `tests/test_commonmatrix.py`).
- `matrices.py` – algorithmic layers: `MatrixDeterminant` (`det`, minors, cofactors, adjugate; methods `bareiss` default, `berkowitz`, `lu`), `MatrixReductions` (`rref`, `rank`, echelon forms), `MatrixSubspaces` (`nullspace`, `columnspace`, `rowspace`), `MatrixEigen` (`eigenvals`, `eigenvects`, `charpoly`, `is_diagonalizable`, `diagonalize`, `jordan_form`), `MatrixCalculus` (`diff`, `integrate`, `jacobian`, `limit`), `MatrixDeprecated`, and the full `MatrixBase` (constructor logic `_handle_creation_inputs`, `inv`, `solve`, `LUsolve`, `QRsolve`, `cholesky`, `LDLdecomposition`, `norm`, `dot`, `cross`, `pinv`, `exp`, printing hooks, ...). Also `DeferredVector`, `_find_reasonable_pivot*`, `_iszero` (returns `None` if unknown), and a second copy of `classof`/`a2idx`.
- `dense.py` – `DenseMatrix` (flat list `_mat`, `_class_priority = 4`), `MutableDenseMatrix` (alias `Matrix`, `MutableMatrix`), and constructors/functions: `eye`, `zeros`, `ones`, `diag`, `randMatrix`, `symarray`, `rot_axis1/2/3`, `jordan_cell`, `hessian`, `wronskian`, `casoratian`, `GramSchmidt`, `matrix_multiply_elementwise`, `list2numpy`, `matrix2numpy`.
- `sparse.py` – `SparseMatrix` (dict-of-keys `_smat` `{(i,j): v}`, zeros not stored), `MutableSparseMatrix` (alias `SparseMatrix` in the package namespace). `sparsetools.py`: `_doktocsr`, `_csrtodok`.
- `immutable.py` – `ImmutableDenseMatrix` (= `ImmutableMatrix`; hashable, a `Basic` and `MatrixExpr`, args sympified via `sympify_matrix`) and `ImmutableSparseMatrix`.
- Legacy dense polynomial-matrix helpers: `densearith.py`, `densetools.py`, `densesolve.py` (list-of-lists over a ring, used by `normalforms.py` and the matrix solvers). `normalforms.py`: `smith_normal_form`, `invariant_factors` (integer domain by default).
- `benchmarks/` – bench scripts only.

### 1.2 Matrix expressions (`matrices/expressions/`)
Symbolic matrices with known shape but unspecified entries.
- `matexpr.py`: `MatrixExpr` (base, `_class_priority = 11`), `MatrixSymbol(name, n, m)`, `Identity`, `ZeroMatrix`, `MatrixElement`, `matrix_symbols`. `.shape`, `.T`, `.I`, `.as_explicit()`, `__getitem__` (gives `MatrixElement`; slices give `MatrixSlice`).
- Operations: `matadd.MatAdd`, `matmul.MatMul` (with `newmul`, `any_zeros`, `factor_in_front`), `matpow.MatPow`, `inverse.Inverse`, `transpose.Transpose`, `adjoint.Adjoint`, `trace.Trace`/`trace`, `determinant.Determinant`/`det`, `hadamard.HadamardProduct`/`hadamard_product`, `dotproduct.DotProduct`, `diagonal.DiagonalMatrix/DiagonalOf`, `funcmatrix.FunctionMatrix`, `slice.MatrixSlice`, `blockmatrix.BlockMatrix/BlockDiagMatrix/block_collapse/blockcut`, `factorizations` (LU/QR/SVD placeholders), `fourier` (DFT/IDFT).
- Constructors canonicalise via `rules`/`strategies` (`rm_id`, `unpack`, `flatten`, `condition`), and raise `ShapeError` on mismatched shapes and `NonSquareMatrixError` for non-square inverse/det/trace/power.

### 1.3 Behaviour callers rely on
- **Construction** (`Matrix(...)`): `Matrix(r, c, list)`, `Matrix(r, c, func(i,j))`, nested lists (ragged rows → `ValueError "Got rows of variable lengths"`), flat list → column vector (`Matrix([1,2]).shape == (2,1)`), another matrix, numpy array, or `Matrix()`→ shape `(0, 0)`. Entries are sympified. `zeros(n)` is square; `zeros(r, c)`. `eye(n)`.
- **Indexing**: 0-based; negative indices allowed; single int indexes the flat row-major list; slices return a new matrix. Out-of-range → `IndexError`. Only mutable matrices support `__setitem__`; `Immutable*` raise `TypeError`.
- **Result class** of binary ops is chosen by `_class_priority` (`classof`): Immutable + Mutable → Immutable; Sparse + Dense → Dense (`Matrix`); matrix + `MatrixExpr` → `MatrixExpr` result.
- **Errors**: shape mismatch in `+`, `*`, `row_join`, etc. → `ShapeError` (a `ValueError`); `det`/`inv`/`**` on non-square → `NonSquareMatrixError`; singular `inv()` → `ValueError("Matrix det == 0; not invertible.")`; `solve` with non-unique solutions → `ValueError`/`NotImplementedError`.
- `inv(method=None)` accepts `GE` (default for dense), `LU`, `ADJ`; `solve(rhs, method='GE')`; `det(method='bareiss')`.
- `simplify=False` default in `rank`, `rref`, `nullspace`; `iszerofunc` defaults to `_iszero` (3-valued: `True/False/None`). `rref` returns `(matrix, pivot_columns)` unless `pivots=False`.
- Mutable matrices are unhashable; Immutable ones hash and can be used inside expressions. Operations return new matrices; in-place variants are `simplify`, `row_op`, `col_op`, `row_swap`, `col_swap`, `copyin_*`, `__setitem__`, `zip_row_op`.
- `Matrix` has `_op_priority`/`__array_priority__` so numpy arrays defer to it.

### 1.4 Callers
Inside: `matrices` imports `sympy.core`, `sympy.simplify`, `sympy.polys`, `sympy.functions`, `sympy.utilities.iterables.flatten`/`numbered_symbols`. Outside: `solvers` (linear solving, `solve_linear_system`), `printing` (every printer has matrix/matrix-expression methods), `physics` (quantum, mechanics, matrices), `tensor`, `vector`, `geometry`, `polys` (matrix domains, `Matrix` ↔ `DomainMatrix`-style helpers), `simplify`, `integrals`, `holonomic`, `combinatorics`, `utilities.lambdify` (translates matrices to numpy/`ImmutableMatrix`), `utilities.codegen` (matrix arguments → arrays).

## 2. `sympy/utilities/`

General helpers; `__init__.py` re-exports `flatten, group, take, subsets, variations, numbered_symbols, cartes, capture, dict_merge, postorder_traversal, interactive_traversal, prefixes, postfixes, sift, topological_sort, unflatten, has_dups, has_variety, reshape, default_sort_key, ordered, filldedent, lambdify, source, threaded, xthreaded, public, memoize_property, test, doctest, timed`. Most of the package is imported lazily by others; `utilities` must not import heavy top-level SymPy at import time beyond `sympy.core` (circularity), and `tests/test_module_imports.py`/`test_code_quality.py` enforce import hygiene and style (no tabs, trailing whitespace, no `import *` outside allowed files, no bare `raise` message patterns, etc.).

| File | Purpose / main API |
|---|---|
| `iterables.py` | Combinatorial iteration: `flatten(iterable, levels=None, cls=None)`, `unflatten`, `reshape`, `group`, `multiset`, `sift`, `uniq`, `subsets`, `variations`, `cartes`, `multiset_permutations/combinations/partitions`, `partitions` (reuses dict—copy it), `ordered_partitions`, `binary_partitions`, `kbins`, `necklaces`, `bracelets`, `minlex`, `runs`, `topological_sort` (raises `ValueError` on cycles), `numbered_symbols`, `postorder_traversal`, `common_prefix/suffix`, `has_dups`, `generate_bell/involutions/derangements`, `signed_permutations`. Re-exports `default_sort_key`, `ordered` from `sympy.core.compatibility`. |
| `enumerative.py` | `MultisetPartitionTraverser`, `multiset_partitions_taocp`, visitors (Knuth algorithm 7.1.2.5M); used by `iterables.multiset_partitions`. |
| `lambdify.py` | `lambdify(args, expr, modules=None, printer=None, use_imps=True, dummify=True)` builds a Python function by printing `expr` (numpy/scipy/mpmath/math/sympy namespaces; default prefers numpy→scipy else math+mpmath+sympy), `lambdastr`, `implemented_function`. |
| `codegen.py` | `codegen`, `make_routine`, `Routine`, argument classes, `CCodeGen` (C89/C99), `FCodeGen`, `JuliaCodeGen`, `OctaveCodeGen`, `RustCodeGen`, `get_code_generator`; errors `CodeGenError`, `CodeGenArgumentListError`. Uses `sympy.printing` code printers. |
| `autowrap.py` | `autowrap`, `binary_function`, `ufuncify` and Cython/f2py/ufunc wrappers; compile external code in temp dirs, needs compilers/Cython/numpy; `CodeWrapError`. |
| `decorator.py` | `threaded`, `xthreaded`, `conserve_mpmath_dps`, `public`, `doctest_depends_on`, `memoize_property`, `no_attrs_in_subclass`. |
| `misc.py` | `filldedent`, `rawlines`, `debug`, `find_executable`, `func_name`, `replace`, `translate`, `Undecidable`. |
| `exceptions.py` | `SymPyDeprecationWarning` (`.warn()` helper, shows once per call-site). |
| `memoization.py` | `recurrence_memo`, `assoc_recurrence_memo`. |
| `randtest.py` | `random_complex_number`, `verify_numerically`, `test_derivative_numerically`, `_randrange`, `_randint` (seedable, used by `randMatrix` and polynomials). |
| `runtests.py` | SymPy's own test and doctest runner: `test(*paths, **kwargs)`, `doctest`, `SymPyTests`, `SymPyDocTests`, `PyTestReporter`, `Skipped`; backs `bin/test`, `bin/doctest`, `setup.py test`. Handles hash randomization, `slow`, `split`, `-k`, `--sort`. |
| `pytest.py` | Thin shim: uses real pytest if available else a minimal `raises`, `skip`, `XFAIL`, `SKIP`, `slow`, `warns_deprecated_sympy`; tests import `raises, XFAIL, skip` from here. |
| `source.py`, `timeutils.py`, `magic.py`, `pkgdata.py`, `benchmarking.py`, `mathml/` | `source(obj)` prints source; `timed`; `pollute`; `get_resource`; py.test benchmark plugin (legacy); MathML XSLT data. |

Callers: nearly every SymPy package imports `flatten`, `default_sort_key`, `cartes`, `numbered_symbols`, `sift`, `filldedent`, `public`, `threaded`, `lambdify`, `raises`. `core.compatibility` and `core` are imported by utilities, not vice versa, except for lazy imports.

Key behaviours: `flatten` flattens lists/tuples and other iterables (not strings, not sympy `Basic` unless `cls` given... Basic objects are not iterated); `levels` limits depth. `numbered_symbols` is an infinite generator, skipping `exclude`. `subsets`, `partitions` etc. are generators. `lambdify` with `dummify=True` renames non-identifier args; unknown module raises `NameError`/`ImportError`; matrix results use `numpy.array` when numpy is selected.

## 3. Running tests

From the repo root (via `./t` in this environment):

```
./t python -m pytest sympy/matrices -q
./t python -m pytest sympy/utilities/tests/test_iterables.py -q
./t python bin/test sympy/matrices sympy/utilities      # SymPy runner
./t python bin/doctest sympy/matrices sympy/utilities   # docstring examples
./t python -c "import sympy; sympy.test('matrices')"
```

Test dirs: `sympy/matrices/tests/` (`test_matrices.py` is the largest, `test_commonmatrix.py`, `test_sparse.py`, `test_immutable.py`, `test_interactions.py`, `test_densearith.py` ...), `sympy/matrices/expressions/tests/`, `sympy/utilities/tests/`. Tests marked slow are skipped by `bin/test` unless `--slow`. `test_autowrap`, `test_codegen*` and `test_lambdify` skip parts when numpy/Cython/compilers are absent. Doctests in docstrings are part of CI, so keep examples accurate when changing output formats.
