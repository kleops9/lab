# Spec: `sympy/matrices/expressions/`

Symbolic matrix expressions: matrices with symbolic (or unspecified) entries, and lazy operations on them. All paths below are relative to `sympy/matrices/expressions/`. There are no subpackages other than `tests/`.

`__init__.py` re-exports the public API: `MatrixSlice, BlockMatrix, BlockDiagMatrix, block_collapse, blockcut, FunctionMatrix, Inverse, MatAdd, Identity, MatrixExpr, MatrixSymbol, ZeroMatrix, OneMatrix, matrix_symbols, MatMul, MatPow, Trace, trace, Determinant, det, Transpose, Adjoint, hadamard_product, HadamardProduct, hadamard_power, HadamardPower, DiagonalMatrix, DiagonalOf, DiagonalizeVector, diagonalize_vector, DotProduct, kronecker_product, KroneckerProduct, combine_kronecker`. It is also reachable via `sympy.matrices` and `sympy`. `DFT`, `IDFT`, the factorization classes and `ElementwiseApplyFunction` are not re-exported; import them from their modules.

## Modules

### `matexpr.py` (core)
- `MatrixExpr(Expr)`: base class. Flags: `is_Matrix=True`, `is_MatrixExpr=True`, `is_commutative=False`, `is_number/is_symbol/is_scalar=False`. Subclasses must define `shape` (a `(rows, cols)` tuple of sympy expressions) and `_entry(i, j, **kwargs)`. The base `_entry` raises `NotImplementedError`.
  - Properties: `rows`, `cols`, `is_square` (`rows == cols`, may be `None` if symbolic), `T`, `I`. Methods: `transpose/adjoint/conjugate/inverse/inv`, `as_explicit()`, `as_mutable()`, `equals`, `valid_index`, `_eval_derivative*`, and matrix-derivative support via `_matrix_derivative`, `_LeftRightArgs` and `_make_matrix`.
  - Operators: `+ - * @ **` build `MatAdd` or `MatMul`, then call `.doit()`. `MatAdd` is built with `check=True`. `__pow__` raises `ShapeError` for a non-square base, and returns `self` for an `Identity` base. Exponent 0 gives `Identity(n)`, exponent 1 gives `self`, and anything else gives `MatPow(...).doit(deep=False)`. `x / A` raises `NotImplementedError` (`__rdiv__`); `A / x` is `A * x**-1`. `scalar ** A` raises `NotImplementedError`.
  - `__getitem__`:
    - `A[i, j]` calls `_entry` after `valid_index`. An out-of-range index raises `IndexError`; symbolic indices are allowed.
    - A slice in either position gives `MatrixSlice`.
    - A single integer index is row-major and needs an `Integer` column count, otherwise `IndexError`.
  - `as_explicit()` returns an `ImmutableDenseMatrix`. The shape must be concrete.
- `MatrixSymbol(name, n, m)`: leaf with a name and shape. A string name becomes a `Symbol`; the shape is checked by `_check_dim` (`ValueError` unless a nonnegative integer or symbolic). Args are `(Symbol, n, m)`; hashing uses name and shape. Entries are `MatrixElement`. `doit` is the identity.
- `MatrixElement(parent, i, j)`: scalar `Expr` for an unevaluated entry. `doit` calls `parent._entry` when `deep`.
- `Identity(n)`, `ZeroMatrix(m, n)`, `OneMatrix(m, n)`: constant matrices. `Identity` is square, with `inverse` equal to itself. `ZeroMatrix` raises `ValueError` on `inverse`, and `ZeroMatrix**0` gives `Identity`. `GenericIdentity` and `GenericZeroMatrix` are shapeless singletons used as the empty `MatMul`/`MatAdd`. Their `shape`, `rows` and `cols` raise `TypeError`.
- `matrix_symbols(expr)` returns the `MatrixSymbol`s in `expr`.
- `get_postprocessor(cls)` plus the `Basic._constructor_postprocessor_mapping[MatrixExpr]` registration makes core `Mul`/`Add` results that contain a `MatrixExpr` convert into `MatMul`/`MatAdd`. This is why `2*A` or `x*A` gives a `MatMul`.

### Operation modules
Each class stores its operands in `args`. Constructors validate shapes (`sympy.matrices.common.ShapeError`, a `ValueError` subclass) unless noted. `doit(**hints)` evaluates arguments (deep) and applies the canonicalisation rules.
- `matadd.py`: `MatAdd(MatrixExpr, Add)`, with `identity = GenericZeroMatrix()`.
  - `MatAdd()` returns the identity.
  - `check` defaults to **False** in the constructor. The operators pass `check=True`. With the check, mixing scalars and matrices raises `TypeError`, misaligned shapes raise `ShapeError`, and all-scalar args collapse to an `Add`.
  - `shape` is the shape of `args[0]`.
  - Canonicalisation rules: `merge_explicit` and `combine` (collect equal terms into coefficients).
- `matmul.py`: `MatMul(MatrixExpr, Mul)`, with `identity = GenericIdentity()`.
  - `MatMul()` returns the identity. Identity args are filtered out. `check` defaults to **True**: inner dimensions are validated (`ShapeError`), and an all-scalar product returns the scalar factor.
  - `as_coeff_matrices()` splits the scalar coefficient from the matrix factors.
  - `shape` is `(first.rows, last.cols)`.
  - `_entry` builds a `Sum` over dummy indices `i_1, ...`, and expands it with `doit` when the bounds are numeric.
  - Rules in `doit`: `any_zeros`, `merge_explicit`, `xxinv` (`A*A**-1` to `Identity`), `remove_ids`, `factor_in_front`, `combine_powers`. `only_squares` raises `RuntimeError` on non-square input. `_eval_inverse` raises `ShapeError` for non-square factors, and `_eval_determinant` and `_eval_trace` are provided. `refine_MatMul` is for `refine`/assumptions. Noncommutative scalars raise `NotImplementedError` in `_entry`.
- `matpow.py`: `MatPow(base, exp)`. A non-matrix base raises `TypeError`. `_entry` raises `ShapeError` for a non-square base. `doit` expands a positive integer exponent into a `MatMul` of copies, and a negative one into the inverse. A singular explicit matrix raises `ValueError`.
- `inverse.py`: `Inverse(mat, exp=-1)` is a `MatPow` subclass with `arg`. A non-matrix raises `TypeError`, a non-square matrix raises `ShapeError`, and `Inverse(Inverse(A))` is `A`. `doit` on a `MatrixSymbol` stays unevaluated. `refine_Inverse` raises `ValueError` for a known-singular matrix.
- `transpose.py`: `Transpose`, with `transpose(expr)` as the helper (`Transpose(expr).doit()`). `doit` pushes the transpose through products and sums, using `_eval_transpose` on the argument. `refine_Transpose` is provided.
- `adjoint.py`: `Adjoint` (conjugate transpose). `doit` uses `_eval_adjoint` of the argument.
- `trace.py`: `Trace(mat)` is a **scalar `Expr`**. A non-matrix raises `TypeError`, a non-square matrix raises `ShapeError`. `doit` uses `_eval_trace`. `trace(expr)` is `Trace(expr).doit()`. `rewrite(Sum)` is supported.
- `determinant.py`: `Determinant(mat)` is a scalar `Expr`, with the same errors as `Trace`. `det(expr)` is `Determinant(expr).doit()`. `refine_Determinant` is provided.
- `dotproduct.py`: `DotProduct(a, b)` is a scalar. Both args must be matrices that are vectors of equal length, otherwise `TypeError`. `doit` picks `a*b.T`-style products according to row/column orientation and returns the single entry (`mul[0]`); no conjugation.
- `hadamard.py`: `HadamardProduct`, via `hadamard_product(*m)`, which raises `TypeError` for no args and returns the argument for one. `validate` raises `TypeError` on a scalar/matrix mix and `ShapeError` on mismatch. `canonicalize` flattens, extracts scalar coefficients, and handles zero and identity. `HadamardPower`, via `hadamard_power(base, exp)`, is an elementwise power: `exp == 1` returns the base, and a matrix exponent raises `ValueError`.
- `kronecker.py`: `KroneckerProduct`, via `kronecker_product(*m)` (`TypeError` for no args; for explicit matrices it returns an explicit matrix). `combine_kronecker` applies the mixed-product identity to sums, products and powers.
- `diagonal.py`: `DiagonalMatrix` (the diagonal of a matrix, zeros elsewhere), `DiagonalOf` (the diagonal as a column vector), `DiagonalizeVector`, `diagonalize_vector(v)`.
- `blockmatrix.py`: `BlockMatrix(blocks)` takes a 2-D list or matrix of matrices, and validates that block sizes are consistent (`ValueError`). Properties are `blocks`, `blockshape`, `rowblocksizes` and `colblocksizes`. `_blockmul` and `_blockadd` apply only when the block structures conform. `BlockDiagMatrix(*mats)` has `diag`. `block_collapse(expr)` uses a rule pipeline (`bc_unpack`, `bc_matadd`, `bc_block_plus_ident`, `bc_dist`, `bc_matmul`, `bc_transpose`, `bc_inverse`) to simplify block expressions. `blockcut(expr, rowsizes, colsizes)` splits an expression into a `BlockMatrix` of `MatrixSlice`s. `deblock` and `reblock_2x2` are helpers.
- `slice.py`: `MatrixSlice(parent, rowslice, colslice)`, where slices are `(start, stop, step)` triples. Invalid or out-of-range slices raise `IndexError`. `mat_slice_of_slice` is the helper for nested slices.
- `funcmatrix.py`: `FunctionMatrix(rows, cols, lamda)`, with entries `lamda(i, j)`. `lamda` must be a `Lambda` of two arguments, otherwise `ValueError`. The shape must be a nonnegative integer or symbolic, otherwise `ValueError`.
- `applyfunc.py`: `ElementwiseApplyFunction(function, expr)` applies a function to each entry.
- `fourier.py`: `DFT(n)` and `IDFT(n)`, with the inverse of each being the other.
- `factorizations.py`: placeholder `Factorization` subclasses (`LofLU`, `UofLU`, `QofQR`, `EigenValues`, `UofSVD`, ...), plus `lu`, `qr`, `eig` and `svd`. They are symbolic only and not computed.

## How it fits together
- Everything derives from `MatrixExpr`. Operators on `MatrixExpr` instantiate `MatAdd`/`MatMul`/`MatPow` and then call `doit`. `transpose` and `inverse` dispatch to the `_eval_*` hooks, which each class overrides. Scalar-valued classes (`Trace`, `Determinant`, `DotProduct`) are plain `Expr`.
- Imports among modules are mostly lazy (inside functions) to avoid cycles. `matexpr.py` imports `MatMul`, `MatAdd`, `MatPow` etc. inside methods.
- Canonicalisation uses `sympy.strategies` (`rm_id`, `condition`, `exhaust`, `do_one`, `typed`, `bottom_up`, `unpack`) with per-class `rules` and `canonicalize`.
- **Explicit matrices**: `ImmutableMatrix` and `MutableMatrix` (`sympy/matrices/immutable.py`, `dense.py`) are allowed as operands. `merge_explicit` folds adjacent ones, and `as_explicit` converts an expression to one. In `matrices/common.py`, `matrices/matrices.py` and `dense.py`, matrix classes interoperate with `MatrixExpr`. Dense `__mul__` and `__add__` hand off when the other operand is a `MatrixExpr`.
- Callers outside this package:
  - Core: `core/add.py`, `core/mul.py`, `core/expr.py` (via the postprocessor mapping).
  - Simplification: `simplify/simplify.py`, `simplify/powsimp.py`, `simplify/cse_main.py`.
  - Assumptions: `assumptions/handlers/matrices.py`, `assumptions/sathandlers.py`.
  - Printing: `printing/{str,latex,pretty,mathml,codeprinter,theanocode,tensorflow,rcode}`.
  - Code generation: `codegen/{array_utils,matrix_nodes,rewriting,ast}.py`.
  - Other: `stats/crv_types.py`, `stats/joint_rv_types.py`, `unify/usympy.py`, `physics/quantum/matrixutils.py`, `geometry/point.py`.

## Behaviour callers rely on
- Expressions are immutable `Basic` trees, so `args` can be rebuilt via `func(*args)`. Construction does little work. `doit()` does the simplification, and it is called by the operators automatically.
- Shapes can be symbolic. Checks that can't be decided (e.g. `n == m` with symbols) are generally allowed, not rejected. `is_square` may be `None`.
- `ShapeError` is the standard shape-mismatch error, and `TypeError` the wrong-argument-kind error. A mix of scalar and matrix in `MatAdd` raises `TypeError`.
- `MatAdd()` and `MatMul()` with no args return the generic (shapeless) identities, whose shape access raises `TypeError`.
- `MatMul` with only scalar args returns a scalar, not a `MatMul`.
- `A[i, j]` on a product yields an unevaluated `Sum` when bounds are symbolic.
- `MatrixSymbol` equality is by name and shape.

## Tests
Tests are in `tests/test_*.py`, one file per module (plus `test_derivatives.py` and `test_indexing.py`). They use sympy's runner or pytest:

```
./t python bin/test sympy/matrices/expressions
./t python bin/test sympy/matrices/expressions/tests/test_matmul.py
```

At the time of writing this gave 170 passed and 4 expected to fail. pytest is **not** installed in the environment, so use `bin/test` (or `python -c 'import sympy; sympy.test("matrices/expressions")'`). Tests elsewhere that exercise this code include `sympy/matrices/tests/test_interactions.py`, `sympy/assumptions/tests/test_matrices.py`, the printing tests and `sympy/codegen/tests/test_array_utils.py`.
