# Spec: `sympy/physics/quantum/`

Symbolic non-commutative quantum mechanics: states, operators, Hilbert spaces, commutators, tensor products, spin/angular momentum, qubits and quantum circuits. All paths are relative to `sympy/physics/quantum/`. `__init__.py` re-exports the core API only (`AntiCommutator, qapply, Commutator, Dagger, Hilbert spaces, InnerProduct, Operator family, represent family, state classes, TensorProduct, tensor_product_simp, hbar, HBar`). Everything else (gates, spin, qubits, ...) must be imported from its own module.

## Core layer

- `qexpr.py` – `QExpr(Expr)`: base of every state and operator. `is_commutative = False`. Args are a tuple of "labels" (sympified by `_qsympify_sequence`: strings become `Symbol`, sequences become `Tuple`, Matrix kept). Subclasses override `_eval_args`, `default_args` (the base raises `NotImplementedError`), `dimension`, `hilbert_space`/`_eval_hilbert_space`, `default_basis`, and `_print_*` methods. `label`, `is_symbolic`, `_new_rawargs` also live here. Also `QuantumError`, `dispatch_method`, `split_commutative_parts`, `split_qexpr_parts`.
- `dispatch_method(self, basename, arg)` is the central double-dispatch: it calls `self.<basename>_<ClassNameOfArg>`. If that method is missing or returns `None`, it raises `NotImplementedError`. Used by `_apply_operator`, `_eval_innerproduct`, `_eval_commutator`-style hooks. Dispatch is by exact class name, not MRO.
- `dagger.py` – `Dagger(adjoint)`: Hermitian conjugate. Uses `_eval_adjoint`; `Dagger(Dagger(x))` is `x`; reverses products; handles numbers and matrices (conjugate transpose). Unknown objects stay as `Dagger(x)`.
- `hilbert.py` – `HilbertSpace` (`Basic`) with `ComplexSpace(dim)`, `L2(interval)`, `FockSpace`, and composites `TensorProductHilbertSpace`, `TensorPowerHilbertSpace`, `DirectSumHilbertSpace` (built via `*`, `**`, `+`). `HilbertSpaceError(QuantumError)` is raised for invalid arguments or incompatible composites.
- `state.py` – `StateBase(QExpr)`, `KetBase`, `BraBase`, `State`, `Ket`, `Bra`, `TimeDepState/Ket/Bra`, `OrthogonalState/Ket/Bra`, and `Wavefunction(Function)`. Each ket has a `.dual` bra (`dual_class`), and `Dagger(ket)` is the bra. `Ket._eval_innerproduct` dispatches to `_eval_innerproduct_<BraClass>`. `KetBase._apply_operator` dispatches to `_apply_operator_<OpClass>`. `OrthogonalKet` inner products are 0 or 1 by label equality. `Bra*Ket` automatically becomes `InnerProduct`; `Ket*Bra` becomes `OuterProduct`.
- `operator.py` – `Operator`, `HermitianOperator`, `UnitaryOperator` (their `Dagger` is self/inverse, `**-1` for unitary is the dagger), `IdentityOperator` (`dimension` arg, default `oo`), `OuterProduct`, `DifferentialOperator` (acts on `Wavefunction`). `Operator._apply_operator(ket)` dispatches via `dispatch_method`; `Operator * Ket` is applied only by `qapply`. `Operator.inv()`/`**-1` is a symbolic `Pow`.
- `innerproduct.py` – `InnerProduct(bra, ket)`; raises `TypeError` unless given a `BraBase` and a `KetBase`. `.doit()` tries `ket._eval_innerproduct(bra)`, then the dagger-swapped version, and otherwise stays unevaluated.
- `commutator.py` / `anticommutator.py` – `Commutator(A, B)` / `AntiCommutator(A, B)`. Canonical ordering of args: `[A,A]=0`, scalars factor out, args sorted so `[B,A]` becomes `-[A,B]`. `.doit(**hints)` uses `A._eval_commutator(B)` (or its negative via `B`), and expands with `expand`/`commutator` identities. If no hook applies, the result stays symbolic.
- `tensorproduct.py` – `TensorProduct(*args)`: non-commutative outer product of arguments. Commutative factors are pulled out front, and a single arg returns itself. Supports Matrix args (Kronecker product), `_eval_adjoint`, `expand(tensorproduct=True)`. `tensor_product_simp` merges `(A⊗B)*(C⊗D)` into `AC⊗BD` and handles `Pow`.
- `qapply.py` – `qapply(e, **options)` (options: `dagger=False`, `ip_doit=True`) walks the tree (Add, Pow, TensorProduct, Commutator, Mul, InnerProduct, OuterProduct, Dagger) and applies operators to states using `_apply_operator`. `qapply_Mul` is the product worker. Scalars are factored out first. Un-applicable operator/state pairs are left unevaluated rather than raising. `Wavefunction` is not treated as a scalar.
- `represent.py` – `represent(expr, basis=..., format='sympy'|'numpy'|'scipy.sparse', ...)` converts to a matrix or number by calling `_represent_<BasisClassName>(basis, **options)` on the object (falling back to `_represent_default_basis`). Handles Add, Mul, Pow (integer), TensorProduct, Dagger, InnerProduct/OuterProduct. Supporting functions: `rep_innerproduct`, `rep_expectation`, `integrate_result`, `get_basis`, `enumerate_states`. Errors: `TypeError` (not a number, not a Mul, not a bra/ket, not an operator), `NotImplementedError` (no representation, no basis, wrong arg count). Option `replace_none`/`index`/`unities` are passed through.
- `operatorset.py` – `operators_to_state(ops)` and `state_to_operators(state)` use class mapping tables (`state_mapping`, `op_mapping`) between operators and their eigenstates. `NotImplementedError` if there is no mapping.
- `operatorordering.py` – `normal_ordered_form`, `normal_order` for `BosonOp`/`FermionOp` (uses `recursive_limit=10`).
- `matrixutils.py` – conversions `to_sympy/to_numpy/to_scipy_sparse`, plus `matrix_tensor_product`, `matrix_eye`, `matrix_zeros`, `matrix_dagger`, `flatten_scalar`, `matrix_to_zero`. numpy and scipy are optional, and `import_module` yields `None`. Formats other than `sympy` need them. `matrixcache.py`: `MatrixCache` and the global `matrix_cache` of small standard matrices (needs a `numpy` or `scipy` format for those forms).
- `constants.py` – `HBar` singleton (`hbar`, ≈1.05457e-34).

## Domain modules

- Spin: `spin.py` – `JxOp/JyOp/JzOp/J2Op/JplusOp/JminusOp`, `Rotation` (`D`), `WignerD`, `J{x,y,z}Ket/Bra`, coupled variants `J*KetCoupled`, `couple`, `uncouple`, `m_values(j)` (raises `ValueError` on non-half-integer j). Rotations between bases are done through `represent`. `cg.py` – `Wigner3j`, `CG`, `Wigner6j`, `Wigner9j`, `cg_simp`. Invalid quantum numbers raise `ValueError` when evaluated numerically.
- Particles/oscillators: `cartesian.py` (`XOp, YOp, ZOp, PxOp, XKet, PxKet, PositionKet3D` ...), `sho1d.py` (`RaisingOp, LoweringOp, NumberOp, Hamiltonian, SHOKet/SHOBra`), `piab.py` (particle in a box), `boson.py`/`fermion.py` (`BosonOp`, `FermionOp`, Fock/coherent states; their commutators are `_eval_commutator_*` hooks), `pauli.py` (`SigmaX/Y/Z/Plus/Minus`, `SigmaZKet/Bra`, `qsimplify_pauli`), `density.py` (`Density` of (state, prob) pairs, `entropy`, `fidelity`).
- Qubits: `qubit.py` – `Qubit`, `QubitBra`, `IntQubit`, `IntQubitBra`, `matrix_to_qubit`, `qubit_to_matrix`, `matrix_to_density`, `measure_all`, `measure_partial` (`*_oneshot` variants). Qubit labels are 0/1 only (`ValueError` otherwise). The label is printed MSB-first, and qubit index 0 is the **rightmost** bit.
- Gates: `gate.py` – `Gate` (args are target qubit indices; `UnitaryOperator`), `CGate` (controls + gate), `CNotGate`, `UGate`, `OneQubitGate`, `TwoQubitGate`, `H, X, Y, Z, S, T, CNOT, SWAP, CPHASE`, `IdentityGate`, `represent_zbasis`, `gate_simp`, `gate_sort`, `random_circuit`. Duplicate or non-integer targets/controls raise `QuantumError`/`TypeError`. Gates act on `Qubit` via `qapply`, and `represent` requires the `nqubits` option; missing (0) or smaller than `min_qubits` raises `QuantumError`.
- Circuits and algorithms: `qft.py` (`QFT`, `IQFT`, `Fourier`, `RkGate`), `grover.py` (`OracleGate`, `WGate`, `superposition_basis`, `grover_iteration`, `apply_grover`), `shor.py` (`shor(N)`, `CMod`, `period_find`, `OrderFindingException`), `qasm.py` (`Qasm`, `read_qasm`, `read_qasm_file`), `circuitplot.py` (`CircuitPlot`, `circuit_plot`; requires matplotlib), `circuitutils.py` (`find_subcircuit`, `replace_subcircuit`, `convert_to_symbolic_indices`, `convert_to_real_indices`, `random_reduce`, `random_insert`, `flatten_ids`, `kmp_table`), `identitysearch.py` (`GateIdentity`, `bfs_identity_search`, `random_identity_search`, `generate_gate_rules`, `generate_equivalent_ids`, `is_reducible`, `is_degenerate`; scalar check via numpy or scipy sparse when available).

## Relationships

Dependency order is roughly: `qexpr` → `hilbert`, `dagger` → `state`/`operator`/`innerproduct` → `represent`, `qapply`, `commutator`, `tensorproduct` → domain modules → `gate`/`qubit` → algorithms. `state` and `operator` import each other lazily (inside functions) to avoid cycles. `Mul` of states/operators builds `InnerProduct`/`OuterProduct` through `__mul__`/`__rmul__`. Printing (str, pretty, LaTeX) is implemented inside each class through `_print_*`/`_sympystr`/`_pretty`/`_latex` hooks on `QExpr`.

Outside users: `sympy/physics/{paulialgebra,qho_1d,pring,optics/polarization,secondquant-adjacent tests}.py` (`Dagger`, `Operator`, `hbar`, states), `sympy/core/trace.py`, `sympy/core/tests/test_args.py` (every class is instantiated and has its args checked, so new classes must be listed there), `sympy/printing/tests/test_latex.py`, `test_mathml.py`, `sympy/utilities/tests/test_wester.py`, and the docs under `doc/src/modules/physics/quantum/`. Packaging: `setup.py` lists `sympy.physics.quantum` and `.tests`.

## Invariants and gotchas

- Everything is immutable and hashable. Args are always sympified, and `func(*args)` must rebuild the object (test_args checks this).
- Objects are non-commutative: `Mul` order matters, and nothing is evaluated implicitly except dagger and inner/outer product formation.
- Methods named `_represent_X`, `_apply_operator_X`, `_eval_innerproduct_X`, `_eval_commutator_X` are an extension protocol by class name.
- `qapply` and `doit` never raise for "unknown" combinations. `represent` and `dispatch_method` do.

## Tests

Tests are in `tests/test_<module>.py` (spin has the biggest suite, 4,000+ lines; `test_printing.py` covers str, pretty, LaTeX). Run with:

```
./t bin/test sympy/physics/quantum            # whole package (use -k NAME to filter)
./t bin/test sympy/physics/quantum/tests/test_qapply.py
./t bin/doctest sympy/physics/quantum          # docstring examples
./t bin/test sympy/core/tests/test_args.py -k quantum   # argument invariants
```

`pytest` is not installed in the environment. Tests that need numpy, scipy or matplotlib are skipped when these are missing.
