# Specification: `sympy/combinatorics/`

Permutations, permutation groups, finitely presented and free groups, and
enumeration of combinatorial objects (subsets, partitions, Gray codes, Prüfer
sequences), plus tensor canonicalization. Everything is pure Python; there is
no compiled code.

## Public API

`sympy/combinatorics/__init__.py` re-exports: `Permutation`, `Cycle`, `Prufer`,
`cyclic`, `alternating`, `symmetric`, `dihedral`, `Subset`, `Partition`,
`IntegerPartition`, `RGS_rank`, `RGS_unrank`, `RGS_enum`, `Polyhedron`,
`tetrahedron`, `cube`, `octahedron`, `dodecahedron`, `icosahedron`,
`PermutationGroup`, `DirectProduct`, `GrayCode`, `SymmetricGroup`,
`DihedralGroup`, `CyclicGroup`, `AlternatingGroup`, `AbelianGroup`,
`RubikGroup`. Free and finitely presented groups are **not** re-exported; import
them from `free_groups` / `fp_groups`. The top-level `sympy/__init__.py` does
not import combinatorics (the star-import is commented out).

## Modules

### `permutations.py` — core data type
- `Cycle(dict)`: a permutation in cycle notation. `Cycle(1,2)(2,3)` composes
  left to right. `.list(size=None)` gives the array form (empty Cycle needs an
  explicit size, else `ValueError`). Elements must be non-negative and unique
  within a cycle.
- `Permutation(Basic)`: immutable, 0-based. Constructor accepts an array form
  (`[0,2,1]`), a list of cycles (`[[0,1],[4,5,6]]`), a `Cycle`, a `Permutation`
  (copy or resize), or an int `n` (identity of size n), plus `size=`.
  - Array form must contain exactly 0..n-1 with no repeats, otherwise
    `ValueError`. Cycle form may omit fixed points; a singleton cycle such as
    `[19]` or `size=` pads the permutation with fixed points. `size` can only
    grow a permutation, never truncate it.
  - `Permutation._af_new(list)` is the trusted fast constructor (no validation,
    no copy); used all over the package and by `sympy.tensor`.
  - `Permutation.print_cyclic` (class flag) controls `str`/`repr` output
    (cyclic by default); printers in `sympy/printing/{str,latex,pretty/pretty}.py`
    read it.
  - Multiplication `p*q` means apply `p` first then `q` (`(p*q)(i) == q(p(i))`).
    Operands of different size are padded with fixed points, so the result has
    the larger size. `p**n` works for negative `n`; `~p` is the inverse;
    `p^q` is the conjugate `q**-1*p*q`; `i^p` / `p(i)` is the image of `i`.
    `p+n` / `p-n` step in lexicographic rank order.
  - Properties and methods: `array_form`, `cyclic_form` (cycles without
    singletons), `full_cyclic_form`, `size`, `support`, `order`, `parity`,
    `is_even`/`is_odd`, `signature`, `cycle_structure`, `cycles`,
    `transpositions`, `inversions`, `descents`, `ascents`, `commutator`,
    `commutes_with`, `cardinality`, `rank`/`unrank_lex`,
    `rank_nonlex`/`unrank_nonlex`, `rank_trotterjohnson`/`unrank_*`,
    `next_lex`/`next_nonlex`/`next_trotterjohnson`, `random`,
    `josephus`, inversion vectors, and precedence/adjacency/positional
    distances. Binary methods that need equal sizes raise `ValueError`
    ("must be of equal size").
  - Module-level `_af_*` helpers (`_af_rmul`, `_af_rmuln`, `_af_parity`,
    `_af_invert`, `_af_pow`, `_af_commutes_with`) operate on raw lists and are
    the hot path for groups.

### `perm_groups.py` — `PermutationGroup(Basic)`
Constructed from generators (Permutations, Cycles, or a list of them); duplicates
are removed unless `dups=False`; generators of differing size are padded to the
max size (or `degree=`). No args gives the trivial group on degree 1.
Group equality compares as groups (same order, mutual containment), not
generator lists. `G*H` is the direct-product-style action on combined points
(see `__mul__`).
- Many properties are cached on `_attr` fields (`_order`, `_is_abelian`, …);
  `schreier_sims` fills `_base`, `_strong_gens`, `_basic_orbits`,
  `_transversals`. Methods that change generators must not reuse these.
- Structure: `generators`, `degree`, `order`, `elements`, `generate(method)`,
  `contains(g, strict=True)` (`in`), `center`, `centralizer`, `commutator`,
  `derived_series`, `derived_subgroup`, `lower_central_series`,
  `normal_closure`, `stabilizer`, `pointwise_stabilizer`, `coset_*`,
  `is_abelian/nilpotent/solvable/transitive/primitive/trivial/normal/subgroup/alt_sym`,
  `orbit(s)`, `orbit_transversal`, `schreier_vector`, `minimal_block`,
  `max_div`, `transitivity_degree`, `subgroup_search(prop, …)`.
- BSGS: `schreier_sims`, `schreier_sims_incremental`,
  `schreier_sims_random` (randomized; `is_alt_sym`, `is_primitive`, and
  `order` paths can be probabilistic, with `_random_prec` for tests),
  `baseswap`, `base`, `strong_gens`, `basic_orbits`, `basic_transversals`,
  `basic_stabilizers`.
- Module helpers: `_orbit`, `_orbits`, `_orbit_transversal`, `_stabilizer`.
- Points are ints `0..degree-1`. Non-`strict` variants of `contains`,
  `is_subgroup`, etc. tolerate size mismatches; strict ones return/raise on them.

### `util.py`
Internal BSGS helpers used by `PermutationGroup` and `tensor_can`:
`_base_ordering`, `_check_cycles_alt_sym`, `_distribute_gens_by_base`,
`_handle_precomputed_bsgs`, `_orbits_transversals_from_bsgs`, `_remove_gens`,
`_strip`, `_strip_af`, `_strong_gens_from_distr`.

### `named_groups.py`, `generators.py`, `group_constructs.py`
- `generators.py`: generators as iterators of Permutations: `symmetric(n)`,
  `cyclic(n)`, `alternating(n)`, `dihedral(n)`, `rubik_cube_generators()`,
  `rubik(n)`.
- `named_groups.py`: `SymmetricGroup(n)`, `CyclicGroup(n)`, `DihedralGroup(n)`,
  `AlternatingGroup(n)`, `AbelianGroup(*orders)`, `RubikGroup(n)` — return
  `PermutationGroup`s with the known order/flags pre-populated (e.g. `_is_sym`,
  `_order`, precomputed BSGS for symmetric/alternating). Small `n` has special
  cases (Alternating `n<4`, Symmetric `n<3`); `RubikGroup(n)` raises
  `ValueError` for `n <= 1`.
- `group_constructs.py`: `DirectProduct(*groups)` — block-diagonal embedding;
  degree is the sum of degrees.

### `free_groups.py`, `fp_groups.py`
- `free_group(symbols)`, `xfree_group`, `vfree_group` (the latter two inject
  generators into caller namespace). `FreeGroup`, `FreeGroupElement` (tuple
  subclass of `(symbol, exponent)` pairs, kept freely reduced; has
  `array_form`, `letter_form`, `identity`, `inverse`, `eliminate_word`,
  `subword_index`, `is_dependent`, cyclic reduction, etc.).
- `fp_group`, `xfp_group`, `vfp_group`, `FpGroup(fr_grp, relators)`:
  `order(strategy="relator_based")` (may be `S.Infinity`),
  `coset_enumeration(H, strategy)`, `index(H, strategy)`.
- `CosetTable`: Todd-Coxeter tables; `coset_enumeration_r` (HLT) and
  `coset_enumeration_c` (Felsch), `low_index_subgroups`, plus
  Reidemeister–Schreier (`reidemeister_presentation`, `rewrite`,
  `elimination_technique_1/2`, `simplify_presentation`).
### Enumeration objects
- `subsets.py`: `Subset(subset, superset)` (binary / lex / Gray ordering,
  `prev_*`/`next_*`, `unrank_*`), `ksubsets`.
- `partitions.py`: `Partition` (a `FiniteSet` of `FiniteSet`s that must be disjoint and cover; RGS
  conversion, rank), `IntegerPartition`, `random_integer_partition`,
  `RGS_generalized/enum/unrank/rank`.
- `graycode.py`: `GrayCode(n, start=, rank=)` iterator plus `bin_to_gray`,
  `gray_to_bin`, `random_bitstring`, `get_subset_from_bitstring`,
  `graycode_subsets`.
- `prufer.py`: `Prufer` (tree ⇄ Prüfer code ⇄ rank).
- `polyhedron.py`: `Polyhedron(corners, faces, pgroup)` with `rotate`,
  `reset`, and prebuilt `tetrahedron`, `cube`, `octahedron`,
  `dodecahedron`, `icosahedron` built lazily by `_pgroup_calcs()`.

### `tensor_can.py`
Butler–Portugal canonicalization of tensor index permutations. Permutations
are array forms with two extra trailing points for sign (`n`, `n+1`).
Key: `canonicalize(g, dummies, msym, *v)`, `double_coset_can_rep`,
`canonical_free`, `get_symmetric_group_sgs`, `bsgs_direct_product`,
`perm_af_direct_product`, `tensor_gens`, `get_minimal_bsgs`. Heavily used by
`sympy/tensor/tensor.py`.

### `testutil.py`
Brute-force checkers for tests (`_verify_bsgs`, `_verify_centralizer`,
`_verify_normal_closure`, `canonicalize_naive`, `graph_certificate`,
`_cmp_perm_lists`). Not for production use.

## Dependencies
- Inside: `permutations` is the base. `perm_groups` → `permutations`, `util`.
  `named_groups`, `generators`, `group_constructs`, `polyhedron`,
  `tensor_can` → `Permutation`/`PermutationGroup`. `fp_groups` →
  `free_groups`. `perm_groups` also uses `sympy.ntheory.sieve`, `factorial`
  and `sympy.utilities.randtest._randrange`.
- Outside callers: `sympy/tensor/tensor.py` (`tensor_can`, `_af_new`,
  `_af_invert`), `sympy/diffgeom/diffgeom.py` (`Permutation`),
  `sympy/printing/{str,latex,pretty/pretty}.py` (Permutation/Cycle printing),
  `sympy/utilities/iterables.py` (`minlex`, referenced by `Polyhedron`;
  `Partition`/`Permutation` cross-references), `sympy/functions/combinatorial/numbers.py`
  (docs), `sympy/tensor/array/arrayop.py`, and `sympy/core/tests/test_args.py`
  (checks every `Basic` subclass here is constructible and picklable/recreatable
  via `.args`).

## Invariants and gotchas
- `Permutation` and `PermutationGroup` are `Basic` subclasses: `args` must be
  enough to rebuild the object (`test_args`). `Permutation` stores the array
  form as its args; size is part of identity (`Permutation([0,1])` !=
  `Permutation([0,1,2])`).
- Array forms returned by `array_form` are copies; mutating them is safe, but
  `_af_*` functions assume valid input and do not check.
- Operations mixing sizes pad rather than fail for `*`, but groups require all
  generators to be the same degree (padded at construction).
- Randomized group algorithms use `random.randrange`/`choice` and
  `_randrange`; they are probabilistic.

## Running tests
From the repo root:
- `python bin/test sympy/combinatorics` (whole package)
- `python bin/test sympy/combinatorics/tests/test_perm_groups.py`
- `python bin/test sympy/combinatorics -k test_name` for one test
- Doctests (many examples live in docstrings): `python bin/doctest sympy/combinatorics`
- Equivalent: `python -c "import sympy; sympy.test('sympy/combinatorics')"`.
pytest is not installed in this environment; the repo runner above is.
Also run `sympy/core/tests/test_args.py` and `sympy/tensor` tests after changes
to constructors or `tensor_can`.
Tests live in `sympy/combinatorics/tests/test_<module>.py`. There is no
`test_permutations.py` or `test_named_groups`-style coverage for every module;
`permutations.py` is covered by its doctests and the group tests.
