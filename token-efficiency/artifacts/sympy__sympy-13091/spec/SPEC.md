# SPEC: core, geometry, optics, vector, polys, agca, domains, tensor/array, utilities

SymPy 1.1.2.dev (`sympy/release.py`), Python 2/3 compatible code (via `sympy.core.compatibility`). Paths below are relative to `sympy/`.

## 1. `core/` – the expression engine
Everything else depends on it. `core/__init__.py` re-exports the public names (`S`, `Basic`, `Expr`, `Symbol`, `Add`, `Mul`, `Pow`, `Integer`, `Function`, `Eq`, `Tuple`, ...).

| File | Purpose / main objects |
|---|---|
| `basic.py` | `Basic` (root of all symbolic objects; `args`, `func`, `subs`, `xreplace`, `replace`, `match`, `atoms`, `free_symbols`, `has`, `find`, `rewrite`, `doit`, `sort_key`), `Atom`, `preorder_traversal`. |
| `expr.py` | `Expr` (arithmetic dunders, `expand`, `coeff`, `as_coeff_Mul/Add`, `as_numer_denom`, `series`, `is_constant`, `equals`), `AtomicExpr`, `UnevaluatedExpr`. |
| `add.py`, `mul.py`, `power.py`, `mod.py` | `Add`, `Mul`, `Pow`, `Mod`; canonicalising `flatten`/`__new__`. Also `prod`, `integer_nthroot`. |
| `numbers.py` | `Number`, `Float`, `Rational`, `Integer`, singletons (`Zero`, `One`, `NegativeOne`, `Half`, `Infinity`, `NaN`, `ComplexInfinity`, `Exp1`, `Pi`, `ImaginaryUnit`...), `igcd`, `ilcm`, `mod_inverse`, `comp`, `seterr`. |
| `symbol.py` | `Symbol` (assumption kwargs, e.g. `real=True`), `Dummy` (unique), `Wild`, `symbols()`, `var()`. |
| `function.py` | `Function`/`Application`/`FunctionClass`, `UndefinedFunction`, `Lambda`, `Derivative`, `Subs`, `diff`, `expand*` family, `count_ops`, `nfloat`, `PoleError`, `ArgumentIndexError`. |
| `relational.py` | `Eq`, `Ne`, `Lt`, `Le`, `Gt`, `Ge` (+ long names). |
| `sympify.py` | `sympify` (strings go through `sympy.parsing`), `_sympify` (strict), `kernS`, `SympifyError`, `CantSympify`. |
| `assumptions.py`, `facts.py`, `logic.py`, `rules.py` | Old assumption system: `ManagedProperties` metaclass builds `is_*` properties from `_assume_defined`; `FactKB`/`FactRules` do implication closure; three-valued logic (`True/False/None`). |
| `singleton.py` | `S` (`SingletonRegistry`) and `Singleton` metaclass: one instance per class, lazily accessed as `S.Name`. |
| `cache.py` | `@cacheit` (lru-cache; disabled with `SYMPY_USE_CACHE=no`, `clear_cache()`). |
| `evalf.py` | `EvalfMixin.evalf`/`N`; mpmath-backed numerics with `subs`, `maxn`, `chop`, `strict` options; `PrecisionExhausted`. |
| `exprtools.py` | `gcd_terms`, `factor_terms`, `factor_nc`, `Factors`, `Term`. |
| `containers.py` | `Tuple`, `Dict`, `OrderedSet`. `compatibility.py`: py2/3 shims, `ordered`, `default_sort_key`, `iterable`, `as_int`, `with_metaclass`. |
| `evaluate.py` | `evaluate(bool)` context manager sets global flag (`global_evaluate`) that makes `Add/Mul/Pow` skip evaluation. |
| `operations.py` | `AssocOp`, `LatticeOp`. `decorators.py` (`_sympifyit`, `call_highest_priority`), `multidimensional.py` (`vectorize`), `trace.py`, `coreerrors.py`, `backend.py`, `alphabets.py`. |

Caller-relied behaviour:
- Objects are immutable and hashable; `Basic.__eq__` is structural (not mathematical – use `Eq`/`equals`). `__new__` evaluates; `evaluate=False` kwarg suppresses it.
- Args are sympified; failures raise `SympifyError` (a `ValueError`). `sympify(a, strict=True)` raises instead of falling back to `str`. Iterables become sympified containers.
- `Add`/`Mul` args are sorted canonically (hash-independent); `Add()`=0, `Mul()`=1. `Pow` of exact numbers evaluates (`S.Zero**-1` is `zoo`).
- Assumption queries return `True`, `False` or `None` (unknown).- `Float(x, dps)`; `evalf(n)` yields n digits; `Rational(p, q)` with `q=0` yields `zoo`/`nan`, not an exception.
- Comparisons `x < y` on non-comparable expressions raise `TypeError`.

## 2. `polys/` – polynomial algebra
Layered (low to high):
1. **Dense/sparse representations**: `densebasic.py`, `densearith.py`, `densetools.py`, `euclidtools.py` (gcd, resultants), `factortools.py`, `sqfreetools.py`, `galoistools.py` (GF(p)), `rootisolation.py`, `heuristicgcd.py`, `modulargcd.py`, `subresultants_qq_zz.py`: functions on nested lists (`dup_*` univariate, `dmp_*` multivariate; arguments `(f, u, K)` where `u` = nvars-1, `K` = domain).
2. **Domains** (§3) and **wrappers**: `polyclasses.py` (`DMP`, `DMF`, `ANP` – dense poly/frac/algebraic number carrying a domain); `rings.py` (`ring()`, `xring`, `PolyRing`, `PolyElement` – sparse dict polynomials), `fields.py` (`field()`, `FracField`, `FracElement`), `monomials.py`, `orderings.py` (`lex`, `grlex`, `grevlex`, `ProductOrder`).
3. **Expression front-end**: `polytools.py` – `Poly`, `PurePoly`, `GroebnerBasis`, and functions `poly`, `degree`, `gcd`, `lcm`, `div/quo/rem`, `resultant`, `discriminant`, `factor`, `factor_list`, `sqf`, `cancel`, `reduced`, `groebner`, `together`-style helpers, `real_roots`, `nroots`, `terms_gcd`, `compose/decompose`, `sturm`, `monic`, `primitive`. Argument parsing is in `polyoptions.py` (`Options`; keys `domain`, `modulus`, `extension`, `gens`, `order`, `field`, `greedy`...), `constructor.py` (`construct_domain`), `polyutils.py` (`_parallel_dict_from_expr`, `_dict_from_expr`), `polyconfig.py` (`setup`, env `SYMPY_GROUND_TYPES`).
4. Others: `polyroots.py` (`roots`, `root_factors`, closed forms to quintic; `roots` returns dict root->multiplicity, only radicals-solvable roots unless `multiple`/flags), `rootoftools.py` (`rootof`, `RootOf`, `ComplexRootOf`, `RootSum`), `groebnertools.py` (`groebner`, Buchberger/F5B), `fglmtools.py`, `partfrac.py` (`apart`), `rationaltools.py` (`together`), `polyfuncs.py` (`symmetrize`, `horner`, `interpolate`, `viete`), `numberfields.py` (`minpoly`, `primitive_element`, `field_isomorphism`), `orthopolys.py` (Chebyshev, Legendre, ... dense `*_poly` generators), `specialpolys.py`, `ring_series.py`, `dispersion.py`, `distributedmodules.py`, `polymatrix.py`, `solvers.py` (linear systems over rings), `compatibility.py`.
5. `polyerrors.py`: `PolynomialError`, `GeneratorsNeeded`, `GeneratorsError`, `PolificationFailed`, `ComputationFailed`, `NotInvertible`, `ExactQuotientFailed`, `DomainError`, `CoercionFailed`, `UnificationFailed`, `NotAlgebraic`, `RefinementFailed`, `OptionError`, `FlagError`, `HeuristicGCDFailed`, `NotReversible`, `HomomorphismFailed`, `ExtraneousFactors`, `BasePolynomialError`.

Behaviour:
- Public functions accept expressions or `Poly`, plus `*gens` and options; they return the same kind (expression, or `Poly` when `polys=True` or any input is a `Poly`). Failure to find generators raises `GeneratorsNeeded`/`PolificationFailed` (wrapped as `ComputationFailed`).
- `Poly(expr)` default domain is inferred (`ZZ`, `QQ`, `ZZ[y]`, `EX`...); `Poly(0)` has degree `-oo`; `Poly` with non-polynomial input raises `PolynomialError`; division across non-field domains requires `exquo`/`pdiv` or raises `ExactQuotientFailed`.
- `factor` returns a unevaluated-structure `Mul` with content; `factor_list` returns `(coeff, [(f, m), ...])`.
- Modulus option requires prime and uses symmetric representation unless `symmetric=False`.

## 3. `polys/domains/` – coefficient domains
`domain.py` (`Domain` base: `convert`, `unify`, `from_sympy`/`to_sympy`, `get_ring`, `get_field`, `poly_ring` (`K[x]`), `frac_field` (`K.frac_field`), `is_*` flags, `zero/one`, `dtype`), `ring.py`, `field.py`, `simpledomain.py`, `compositedomain.py`, `characteristiczero.py`, `domainelement.py`. Instances exported in `__init__.py`: `ZZ`, `QQ`, `ZZ_python`, `QQ_python`, `ZZ_gmpy`, `QQ_gmpy`, `GF`/`FF`, `RR`, `CC`, `EX`, `FractionField`/`FF`, `AlgebraicField` (`QQ.algebraic_field(*ext)`), `PolynomialRing`, `QuotientRing`. Modules: `integerring.py`, `rationalfield.py`, `finitefield.py`, `modularinteger.py`, `realfield.py`, `complexfield.py`, `mpelements.py`, `algebraicfield.py`, `polynomialring.py`, `fractionfield.py`, `old_*`, `quotientring.py`, `expressiondomain.py` (`EX`: arbitrary expressions, zero testing unreliable), and `groundtypes.py` choosing python vs gmpy (`SYMPY_GROUND_TYPES=python|gmpy`; the python types `PythonInteger`, `PythonRational` are used if gmpy is absent).
- `Domain.convert` raises `CoercionFailed`; `unify` raises `UnificationFailed`; `ZZ.exquo` raises `ExactQuotientFailed`; `from_sympy` raises `CoercionFailed` on bad input. `ZZ.quo` is floor division.

## 4. `polys/agca/` – modules over polynomial rings
`modules.py` (`FreeModule`, `SubModule`, `QuotientModule`, element classes; construct via `ring.free_module(n)`, `.submodule(*gens)`, `/`), `ideals.py` (`Ideal`, `ModuleImplementedIdeal`; `ring.ideal(...)`, ops `+ * & /`, `contains`, `reduce_element`, `saturate`), `homomorphisms.py` (`homomorphism(M, N, matrix)`, `kernel`, `image`, `is_injective` ...). Use Gröbner bases (`groebnertools`) and `ModuleOrder`/`distributedmodules`. Base ring must be a polynomial ring (or quotient) over a field; otherwise `NotImplementedError`.
## 5. `geometry/`
`entity.py` (`GeometryEntity(Basic)` – `intersection`, `is_similar`, `encloses`, `translate/scale/rotate/reflect`, `bounds`; `GeometrySet`, which is also a `Set`), `point.py` (`Point` factory: `Point(*coords)` dispatches to `Point2D`/`Point3D`; `distance`, `midpoint`, `dot`, `is_collinear`), `line.py` (`LinearEntity`, `Line/Ray/Segment` and 2D/3D variants; `Line(p1, p2)` or `Line(p, slope=)`), `ellipse.py` (`Ellipse`, `Circle`), `polygon.py` (`Polygon`, `RegularPolygon`, `Triangle`), `curve.py` (`Curve`), `parabola.py`, `plane.py` (`Plane`), `util.py` (`intersection`, `convex_hull`, `centroid`, `idiff`, `are_similar`, `are_coplanar`, `closest_points`, `farthest_points`), `exceptions.py` (`GeometryError`).
- Constructors sympify coordinates. Coincident points for `Line` raise `ValueError`; non-numeric/degenerate input raises `ValueError`/`GeometryError`; `Polygon` of ≤2 distinct points collapses to `Point`/`Segment`; `Triangle` of collinear points raises `ValueError`.
- `intersection` returns a list (empty if none), sorted via `default_sort_key`; mixing 2D and 3D points pads with 0 for `Point` ops.

## 6. `physics/optics/`
`gaussopt.py` – ray-transfer matrices (`RayTransferMatrix`, `FreeSpace`, `FlatRefraction`, `CurvedRefraction`, `FlatMirror`, `CurvedMirror`, `ThinLens`, `GeometricRay`, `BeamParameter`) and helpers `waist2rayleigh`, `rayleigh2waist`, `geometric_conj_ab/af/bf`, `gaussian_conj`, `conjugate_gauss_beams`. `medium.py` – `Medium(Symbol)` (permittivity, permeability, `refractive_index`, `speed`). `waves.py` – `TWave` (transverse wave: amplitude, frequency, phase, time_period, wavelength). `utils.py` – `refraction_angle`, `fresnel_coefficients`, `deviation`, `brewster_angle`, `critical_angle`, `lens_makers_formula`, `mirror_formula`, `lens_formula`, `hyperfocal_distance`, `transverse_magnification`. Depends on `sympy.matrices`, `sympy.physics.units`; many results are symbolic expressions; invalid inputs raise `TypeError`/`ValueError`.

## 7. `physics/vector/`
Classical-mechanics vectors (plain `object`s, not `Basic`): `frame.py` (`ReferenceFrame`, `CoordinateSym`; `orient(parent, 'Axis'|'Body'|'Space'|'Quaternion', ...)`, `dcm`, `ang_vel_in`), `vector.py` (`Vector`, stored as list of `(Matrix, frame)`; `dot`, `cross`, `outer`, `express`, `diff(var, frame)`, `dt`; `VectorTypeError`), `dyadic.py` (`Dyadic`), `point.py` (`Point`: `set_pos`, `set_vel`, `v1pt_theory`, `v2pt_theory`, `a1pt_theory`, `vel(frame)`), `functions.py` (`dynamicsymbols`, `cross`, `dot`, `express`, `time_derivative`, `outer`, `kinematic_equations`, `get_motion_params`, `partial_velocity`, `dynamicsymbols._t`), `fieldfunctions.py` (`curl`, `divergence`, `gradient`, `scalar_potential`, `is_conservative`, `is_solenoidal`), `printing.py` (`vprint`, `vpprint`, `vlatex`, `init_vprinting`). Used by `physics/mechanics`. Errors: `TypeError`/`ValueError` on wrong types, undefined relationships (`ValueError` "No Connecting Path").
## 8. `tensor/array/`
`ndim_array.py` (`NDimArray`, `ImmutableNDimArray(Basic)`), `dense_ndim_array.py` (`ImmutableDenseNDimArray`, `MutableDenseNDimArray`), `sparse_ndim_array.py` (`ImmutableSparseNDimArray`, `MutableSparseNDimArray`; dict storage), `mutable_ndim_array.py`, `arrayop.py` (`tensorproduct`, `tensorcontraction`, `derive_by_array`, `permutedims`). `Array = ImmutableDenseNDimArray`.
- `Array(data, shape=None)`; shape inferred from nested iterables; flat list needs shape (else rank 1). Wrong element count → `ValueError`. Indices: tuple or flat int; out of range → `ValueError("Index ... out of border")`. Rank-0 arrays supported. Immutable ones are hashable; mutable ones support `__setitem__` and `reshape` in-place semantic; `tolist()`, `tomatrix()` (rank ≤2), `.rank()`, `.shape`, `len`.
- Contraction axes must have equal dimension, else `ValueError`.

## 9. `utilities/`
- `iterables.py`: `flatten`, `group`, `multiset*`, `partitions`, `subsets`, `variations`, `cartes`, `sift`, `take`, `uniq`, `numbered_symbols`, `topological_sort`, `default_sort_key`, `ordered`, `minlex`, `necklaces`, permutation/derangement generators, etc. `enumerative.py`: `MultisetPartitionTraverser`. `memoization.py`, `decorator.py` (`threaded`, `xthreaded`, `public`, `doctest_depends_on`, `memoize_property`, `conserve_mpmath_dps`), `misc.py` (`filldedent`, `debug`, `func_name`, `translate`, `find_executable`, `Undecidable`), `exceptions.py`, `source.py`, `pkgdata.py`, `timeutils.py`, `benchmarking.py`, `magic.py`, `randtest.py` (`verify_numerically`, `random_complex_number`).
- `lambdify.py`: `lambdify(args, expr, modules=None, printer=None, use_imps=True, dummify=True)` → Python function; default modules `["math","mpmath","sympy"]` (or `numpy` if installed). `lambdastr`, `implemented_function`. `codegen.py`: `codegen`, `make_routine`, `Routine`, `CCodeGen`/`C89`/`C99`, `FCodeGen`, `JuliaCodeGen`, `OctaveCodeGen`, `RustCodeGen`; `autowrap.py`: `autowrap`, `binary_function`, `ufuncify` (need compilers/Cython/f2py; tests skip otherwise). `mathml/` XSL data.
- `runtests.py` (the `test()`/`doctest()` framework; `pytest.py` provides `raises`, `XFAIL`, `SKIP`, `slow`, `skip`, `warns_deprecated_sympy`-style helpers, working without py.test).

## 10. Dependencies / callers
- Inside: `polys` uses `core` (`Expr`, `sympify`, `S`) and `utilities.iterables`; `domains` use `polys.polyerrors`; `geometry`, `optics`, `vector`, `tensor/array` build on `core` + `matrices`; `core` lazily imports from `polys`, `simplify`, `functions`, `printing`, `utilities` (to avoid cycles – imports inside functions).
- Outside: nearly every package – `functions`, `matrices`, `solvers`, `integrals`, `simplify`, `series`, `printing`, `sets`, `logic`, `ntheory`, `combinatorics`, `physics/*` and `sympy/__init__.py` (`from .core import *`, `from .polys import *`, `from .utilities import *`).
- Printers dispatch on class name via `_print_<ClassName>` along the MRO.

## 11. Running tests
Tests live in `<pkg>/tests/test_*.py`. pytest is **not** installed; use SymPy's runner from the repo root (prefix `./t` in this sandbox):
- `python bin/test sympy/geometry` or `python bin/test sympy/geometry/tests/test_point.py` (12 pass); short names like `core` also work. `-k substring` filters.
- API: `python -c "import sympy; sympy.test('geometry')"`. Doctests: `python bin/doctest sympy/core/basic.py` (25 passed, 1 failed here).
- Observed: `sympy/geometry` gives 64 passed, 5 skipped, 1 exception; `test_basic.py` collects 0 tests.
- Env: `SYMPY_USE_CACHE`, `SYMPY_GROUND_TYPES`; hash randomization is on (`PYTHONHASHSEED`). Helpers: `from sympy.utilities.pytest import raises, XFAIL, slow, skip`.
