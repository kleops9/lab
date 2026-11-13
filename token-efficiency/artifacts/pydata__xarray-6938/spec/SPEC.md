# Spec: `xarray/core/`

`xarray/core/` holds the in-memory data model and algorithms of xarray: `Variable`, `DataArray`, `Dataset`, indexes, alignment, merging, combining, computation, and the groupby/rolling/resample/weighted helpers. It has no I/O; file formats live in `xarray/backends/` and `xarray/coding/`. All paths below are relative to `xarray/core/`.

## Layers (bottom to top)

1. **Utilities and compat**
   - `utils.py`: `Frozen`, `OrderedSet`, `HybridMappingProxy`, `NdimSizeLenMixin`, `NDArrayMixin`, `ReprObject`, `HiddenKeyDict`, `UncachedAccessor`, the `Default` enum (`_default` sentinel), and many helpers (`either_dict_or_kwargs`, `is_dict_like`, `infix_dims`, `drop_dims_from_indexers`, ...).
   - `pycompat.py`: `is_dask_collection`, `is_duck_dask_array`, and optional-dependency detection.
   - `npcompat.py`, `pdcompat.py`, `dask_array_compat.py`: version shims.
   - `dtypes.py`: `NA`/`INF`/`NINF` sentinels, `maybe_promote`, `get_fill_value`, `result_type`.
   - `types.py`: typing aliases and option `Literal`s (`JoinOptions`, `CompatOptions`, `CombineAttrsOptions`, ...).
   - `options.py`: global `OPTIONS` dict and the `set_options` context manager/function. Options: `arithmetic_join` ("inner" default), `keep_attrs` ("default"), `display_*`, `cmap_*`, `enable_cftimeindex`, `file_cache_maxsize`, `warn_for_unclosed_files`, `use_bottleneck`, `use_flox`. An unknown name or an invalid value raises `ValueError`.
   - `extensions.py`: `register_dataarray_accessor`, `register_dataset_accessor` and `_CachedAccessor`. Re-registering an existing name emits `AccessorRegistrationWarning`.
2. **Array-level ops**
   - `duck_array_ops.py`: numpy/dask/duck-array dispatch (`where`, `fillna`, `concatenate`, `stack`, `isnull`, `astype`, reductions such as `mean`/`sum` that are NaN-aware via `nanops.py`, `nputils.py` and optional bottleneck). `dask_array_ops.py` has dask-specific kernels.
   - `ops.py`: injects the reduce/`fillna`/`where_method` helpers; `_reductions.py` and `_typed_ops.py` are **generated** (`xarray/util/generate_reductions.py`, `generate_ops.py`). Do not edit them by hand; edit the generator and re-run it.
   - `arithmetic.py`: `SupportsArithmetic` (`__array_ufunc__`, which routes through `apply_ufunc`) plus the per-class arithmetic mixins.
   - `missing.py`: `interp`, `interp_na`, `ffill`, `bfill`, `NumpyInterpolator`, `ScipyInterpolator`.
   - `indexing.py`: the explicit indexer classes `BasicIndexer`, `OuterIndexer`, `VectorizedIndexer`, and the lazy wrappers `LazilyIndexedArray`, `CopyOnWriteArray`, `MemoryCachedArray`, `PandasIndexingAdapter`, `DaskIndexingAdapter`, etc. It also has `expanded_indexer`, `group_indexers_by_index`, `map_index_queries` and `IndexSelResult`. Backends build on these wrappers.
3. **Core objects**
   - `variable.py`: `Variable` (dims, data, attrs, encoding) and `IndexVariable` (a 1-D, immutable-by-name variable backed by a pandas index). Also `as_variable`, `as_compatible_data`, `broadcast_variables`, `concat`, `calculate_dimensions`. Errors: `MissingDimensionsError`, `ValueError` on dim/shape mismatch.
   - `indexes.py`: `Index` (base class for extension), `PandasIndex`, `PandasMultiIndex`, `Indexes` (a Mapping of coord name to index), `default_indexes`, `create_default_index_implicit`, `indexes_equal`, `isel_indexes`, `roll_indexes`.
   - `coordinates.py`: `Coordinates` (base), `DatasetCoordinates`, `DataArrayCoordinates`, `assert_coordinate_consistent`, `drop_coords`.
   - `common.py`: `AbstractArray`, `AttrAccessMixin` (attribute-style access), `DataWithCoords`. These are shared by `DataArray` and `Dataset` and provide `groupby`, `rolling`, `coarsen`, `resample`, `weighted`, `assign_coords`, `pipe`, `where`, `isin`, `full_like`, `zeros_like`, `ones_like`.
   - `dataarray.py`: `DataArray`, a `Variable` plus coords, name and indexes. Many methods delegate to a temporary Dataset (`_to_temp_dataset`) or to `Variable`.
   - `dataset.py`: `Dataset`, a dict of variables plus coords, dims, attrs, indexes and encoding. It is the largest module and has most of the API: `isel`/`sel`, `reindex`, `interp`, `merge`, `update`, `stack`, `to_*`, `map`, `chunk`, `drop_*`, `rename`, and so on.
4. **Combining and aligning**
   - `alignment.py`: `Aligner`, `align`, `deep_align`, `reindex`, `reindex_like`, `broadcast`.
   - `merge.py`: `merge`, `merge_core`, `merge_collected`, `unique_variable`, `merge_attrs`, `MergeError`, `dataset_merge_method`, `dataset_update_method`.
   - `concat.py`: `concat`, which dispatches to `_dataset_concat` or `_dataarray_concat`.
   - `combine.py`: `combine_nested` (hypercube inferred from nested list position) and `combine_by_coords` (inferred from monotonic coordinates).
5. **Computation and grouped ops**
   - `computation.py`: `apply_ufunc` (the central vectorisation engine, with `_UFuncSignature`, `apply_variable_ufunc`, `apply_dataset_vfunc`, `apply_dataarray_vfunc`), plus `dot`, `where`, `cov`, `corr`, `cross`, `polyval`, `unify_chunks`.
   - `groupby.py`: `GroupBy`, `DataArrayGroupBy`, `DatasetGroupBy`.
   - `resample.py`: `Resample` and the DataArray and Dataset subclasses; `resample_cftime.py`: `CFTimeGrouper`.
   - `rolling.py`: `DataArrayRolling`, `DatasetRolling`, `DataArrayCoarsen`, `DatasetCoarsen`; `rolling_exp.py`: `RollingExp` (numbagg).
   - `weighted.py`: `DataArrayWeighted`, `DatasetWeighted`.
   - `parallel.py`: `map_blocks` (dask-only; `template=` is optional).
   - `accessor_dt.py` (`.dt`) and `accessor_str.py` (`.str`) are the datetime and string accessors, wired in as `UncachedAccessor`/`_CachedAccessor` on `DataArray`.
   - `formatting.py` and `formatting_html.py` produce `repr` and `_repr_html_` output.

## Callers

- **Outside:** `xarray/__init__.py` re-exports the public names: `Dataset`, `DataArray`, `Variable`, `IndexVariable`, `Coordinates`, `align`, `broadcast`, `merge`, `concat`, `combine_*`, `apply_ufunc`, `dot`, `where`, `cov`, `corr`, `polyval`, `map_blocks`, `set_options`, `get_options`, `register_*_accessor`, `MergeError`. `xarray/backends/` (open/save, lazy-array wrappers from `indexing.py`), `xarray/coding/`, `xarray/conventions.py`, `xarray/convert.py`, `xarray/plot/` and `xarray/testing.py` (assertions that use `Variable.equals/identical`) all import from `core`.
- **Inside:** the data flow is `dataset.py`/`dataarray.py` → `merge`/`alignment`/`indexes`/`coordinates` → `variable.py` → `indexing`/`duck_array_ops`. `computation.apply_ufunc` underlies arithmetic, and `groupby`, `rolling` and `weighted` call back into the objects. Many circular imports are avoided by `TYPE_CHECKING` guards and function-local imports, so keep new imports lazy where the existing code does so.

## Behaviour callers rely on

- **Immutability by default.** Most methods return new objects. Data is shared, not copied, unless `deep=True`/`copy=True`. In-place operations (`update`, `__setitem__`, `assign` on a copy) mutate the Dataset itself.
- **Dimensions.** Dimension names are Hashables, sizes must agree across variables in a Dataset (`ValueError` otherwise), and `Variable.dims` is always a tuple. An `IndexVariable`/dimension coordinate has the same name as its single dim.
- **Indexes.** Every index coordinate has an entry in `xindexes`. Setting an index coordinate whose values are not unique is allowed, but label-based `sel` and `reindex` on non-unique indexes raise.
- **Alignment.** `align(join="inner")` is the default, and `join` can be `inner`, `outer`, `left`, `right`, `exact` or `override`. `exact` raises `ValueError` on mismatch. Arithmetic uses `OPTIONS["arithmetic_join"]` (inner). `reindex` fills with `fill_value` (default `dtypes.NA`, promoted to NaN/NaT). It raises when the index is not unique.
- **Merge.** `merge` defaults are `compat="no_conflicts"`, `join="outer"`, `combine_attrs="override"` (take the first object's attrs). Conflicting values raise `MergeError`. Unnamed DataArrays raise `ValueError`.
- **Concat.** Defaults are `data_vars="all"`, `coords="different"`, `compat="equals"`, `join="outer"`, `combine_attrs="override"`. Objects must be all Dataset or all DataArray, or `TypeError`/`ValueError` is raised. `dim` can be a new dimension name, an existing name, a DataArray or a pandas Index.
- **combine.** `combine_by_coords` raises `ValueError` if the coords do not define a monotonic global order or have gaps/overlaps. `combine_nested` requires `concat_dim` to match the nesting depth.
- **Attributes.** `keep_attrs` defaults to `False` for reductions and binary ops. `OPTIONS["keep_attrs"]="default"` defers to each function's own default. `apply_ufunc(keep_attrs=...)` accepts a bool or a string.
- **apply_ufunc.** It broadcasts by dimension name, moves `input_core_dims` last, and `dask` is `"forbidden"` (default; raises on a dask array), `"allowed"` or `"parallelized"` (which requires `output_dtypes`). `exclude_dims` can change core dimension sizes only when it is allowed.
- **Reductions.** `skipna` is applied to float/object/datetime dtypes by default. `dim=None` reduces over all dims, and unknown dims raise `ValueError`. Integer reductions that need NaN fill promote to float.
- **Selection.** `sel` takes labels (with `method` and `tolerance`) and `isel` takes positions. Both accept `drop=` and `missing_dims` ("raise", "warn", "ignore"). Unknown dims or keys raise `KeyError`/`ValueError`. Vectorised (DataArray) indexers broadcast by their own dims.
- **GroupBy.** Groups are sorted by unique value. NaN groups are dropped. `squeeze=True` by default (a deprecation target). Reductions and `map` recombine in original order along the group dim. `resample` needs a datetime-like index (`CFTimeIndex` goes through `CFTimeGrouper`).
- **Rolling/coarsen.** `min_periods` defaults to the window size, and `center=False`. `coarsen` needs `boundary="exact"` unless `boundary`/`side` is given (`ValueError` when the size is not divisible).
- **Lazy arrays.** Backend arrays are wrapped in `indexing.py` adapters, so indexing is deferred until values are accessed.
- **Generated code.** Edit `util/generate_*.py` instead of `_reductions.py` or `_typed_ops.py`.

## Tests

Tests are in `xarray/tests/`, named `test_<module>.py` (for example `test_dataset.py`, `test_dataarray.py`, `test_variable.py`, `test_indexing.py`, `test_merge.py`, `test_concat.py`, `test_combine.py`, `test_alignment` (in `test_dataset`/`test_dataarray`), `test_computation.py`, `test_groupby.py`, `test_rolling`/`test_weighted.py`, `test_missing.py`, `test_duck_array_ops.py`, `test_utils.py`, `test_options.py`). Shared helpers are in `xarray/tests/__init__.py` (`requires_dask`, `assert_*`, `raise_if_dask_computes`) and fixtures are in `conftest.py`. Markers are `flaky`, `network` and `slow`.

```
./t python -m pytest xarray/tests/test_variable.py -q
./t python -m pytest xarray/tests/test_dataset.py -k "merge" -q
./t bash -c 'python -m pytest xarray/tests -q -x 2>&1 | tail -30'
```

Optional dependencies (dask, bottleneck, scipy, cftime, ...) cause tests to be skipped when they are not installed. Run doctests, which are used in many docstrings, with `--doctest-modules xarray/core/<file>.py`.
