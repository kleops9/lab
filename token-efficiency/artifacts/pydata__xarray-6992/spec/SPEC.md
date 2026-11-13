# Specification: `xarray/core/`

`xarray/core/` is the engine of xarray. It holds the labelled-array data model
(`Variable`, `DataArray`, `Dataset`), indexes and coordinates, alignment, merging,
concatenation, computation, and the lazy-indexing machinery. `xarray/core/__init__.py`
is empty; users reach the public API via `xarray/__init__.py`, which re-exports from here.

## Layering (low to high)

1. **Utilities**: `utils.py`, `types.py`, `options.py`, `pycompat.py`, `npcompat.py`,
   `pdcompat.py`, `dtypes.py`, `nputils.py`, `nanops.py`, `duck_array_ops.py`,
   `dask_array_ops.py`.
2. **Indexing**: `indexing.py`, `indexes.py`.
3. **Data model**: `variable.py`, `coordinates.py`, `common.py`, `arithmetic.py`, `ops.py`,
   `_typed_ops.py`, `_reductions.py`.
4. **Combination**: `alignment.py`, `merge.py`, `concat.py`, `combine.py`.
5. **Containers**: `dataarray.py`, `dataset.py`.
6. **Higher-level operations**: `computation.py`, `groupby.py`, `resample.py`,
   `resample_cftime.py`, `rolling.py`, `rolling_exp.py`, `weighted.py`, `missing.py`,
   `parallel.py`, `accessor_dt.py`, `accessor_str.py`, `extensions.py`, `formatting.py`,
   `formatting_html.py`.

`dataarray.py`, `dataset.py` and `variable.py` import many of the higher-level modules.
Higher-level modules refer back to the containers only under `TYPE_CHECKING` or through
lazy in-function imports. Keep that pattern to avoid import cycles.

## Modules

### Foundations
- `utils.py`: helpers such as `Frozen`, `HybridMappingProxy`, `OrderedSet`, `NdimSizeLenMixin`,
  `NDArrayMixin`, `ReprObject`, `HiddenKeyDict`, `UncachedAccessor`, and the `Default`
  enum (the `_default` sentinel).
- `types.py`: type aliases only, such as `JoinOptions`, `CompatOptions`,
  `CombineAttrsOptions` and `T_Xarray`.
- `options.py`: global `OPTIONS` dict and the `set_options` context manager/function.
  Defaults: `arithmetic_join="inner"`, `display_max_rows=12`, `display_width=80`,
  `display_style="html"`, `keep_attrs="default"`, `use_bottleneck=True`,
  `use_flox=True`, `cmap_sequential="viridis"`, `cmap_divergent="RdBu_r"`. An unknown
  key or an invalid value raises `ValueError`. `file_cache_maxsize` is applied to the
  backend file cache as a side effect.
- `dtypes.py`: NA-promotion (`maybe_promote`, `get_fill_value`, `result_type`), infinities
  and the `INF`/`NINF` sentinels. `dtypes.NA` is the default `fill_value` marker.
- `duck_array_ops.py`, `nputils.py`, `nanops.py`, `dask_array_ops.py`: dispatch of array
  functions over numpy, dask, sparse, cupy and array-API arrays. NaN-aware reductions use
  bottleneck when `use_bottleneck` is set.

### Indexing and indexes
- `indexing.py`: `BasicIndexer`, `OuterIndexer` and `VectorizedIndexer` (all
  `ExplicitIndexer` subclasses). Lazy wrappers: `LazilyIndexedArray`,
  `CopyOnWriteArray`, `MemoryCachedArray`. Adapters: `NumpyIndexingAdapter`,
  `DaskIndexingAdapter`, `PandasIndexingAdapter`, `PandasMultiIndexingAdapter`,
  `ArrayApiIndexingAdapter`. Also `IndexSelResult`, `expanded_indexer`, and
  `explicit_indexing_adapter`, which maps indexers onto what a backend supports.
  Backends in `xarray/backends` build on these classes.
- `indexes.py`: `Index` (base class for custom indexes), `PandasIndex`,
  `PandasMultiIndex`, and the `Indexes` mapping. Helpers include `default_indexes`,
  `create_default_index_implicit`, `indexes_equal`, `isel_indexes` and
  `assert_no_index_corrupted`. `.sel` label lookups go through `Index.sel`, which returns
  an `IndexSelResult`.

### Data model
- `variable.py`: `Variable` (dims, data, attrs, encoding), `IndexVariable` (immutable 1-D
  variable backed by a pandas index), `as_variable`, `as_compatible_data`, `broadcast_variables`,
  `concat`, and `MissingDimensionsError`. `as_variable(obj, name)` accepts a Variable, a
  tuple `(dims, data[, attrs, encoding])`, a scalar, or an array with a matching name;
  a variable named like a dimension becomes an `IndexVariable`.
- `coordinates.py`: `Coordinates` mapping plus `DatasetCoordinates` and
  `DataArrayCoordinates`. Assignment goes through merge logic. `assert_coordinate_consistent`
  and `drop_coords` are helpers.
- `common.py`: `AbstractArray`, `AttrAccessMixin` (attribute-style access), and
  `DataWithCoords`, the shared base of DataArray and Dataset. It supplies `assign_coords`,
  `groupby`, `rolling`, `resample`, `where`, `pipe`, and `full_like`/`zeros_like`/`ones_like`.
- `arithmetic.py`, `ops.py`, `_typed_ops.py`, `_reductions.py`: operator and reduction mixins.
  **`_typed_ops.py` and `_reductions.py` are generated** by `xarray/util/generate_ops.py` and
  `xarray/util/generate_reductions.py`. Edit the generators, not these files.
  Binary ops on Dataset/DataArray use `OPTIONS["arithmetic_join"]`.
- `dataarray.py`: `DataArray`. `dataset.py`: `Dataset`, which also holds
  `DataVariables` and the module-level `merge_*`/`dataset_*_method` calls. Both files are
  very large. Most public methods delegate to the modules above.

### Combination
- `alignment.py`: `align`, `broadcast`, `reindex`, `reindex_like`, `deep_align`, and the
  `Aligner` class (internal; it holds the join logic). `join` takes
  `inner|outer|left|right|exact|override`. `exact` raises `ValueError` on unequal indexes,
  and an invalid join also raises `ValueError`. `align` returns new objects and does not
  mutate its inputs. Unindexed dimensions must have equal sizes; otherwise `ValueError`.
- `merge.py`: `merge` (public), `merge_core`, `merge_collected`, `unique_variable`,
  `merge_attrs`, `MergeError(ValueError)`, `dataset_merge_method`, `dataset_update_method`.
  Defaults for `merge`: `compat="no_conflicts"`, `join="outer"`, `combine_attrs="override"`.
  Unnamed DataArrays passed to `merge` raise `ValueError`. Conflicting values raise `MergeError`.
- `concat.py`: `concat(objs, dim, data_vars="all", coords="different", compat="equals",
  positions=None, fill_value=dtypes.NA, join="outer", combine_attrs="override")`.
  It handles Dataset and DataArray inputs and mixed types raise `TypeError`. The
  `dim` can be a new dimension, an existing one, a DataArray, or a pandas Index. An empty
  `objs` raises `ValueError`.
- `combine.py`: `combine_nested` (explicit nested-list layout) and `combine_by_coords`
  (infers order from monotonic dimension coordinates). `combine_by_coords` defaults to
  `combine_attrs="no_conflicts"`. Non-monotonic or ambiguous coordinates raise `ValueError`.
  Both build on `concat` and `merge`.

### Operations
- `computation.py`: `apply_ufunc` (the general broadcasting/dask wrapper; `dask` is
  `forbidden`, `allowed` or `parallelized`), plus `dot`, `where`, `cov`, `corr`, `cross`,
  `polyval`, `unify_chunks`, `_calc_idxminmax`. Variable-level work is done in
  `apply_variable_ufunc`.
- `groupby.py`: `GroupBy`, `DataArrayGroupBy`, `DatasetGroupBy`, and helpers. An empty
  group raises `ValueError`; `grouper` and `bins` together raise `TypeError`. `resample.py` and `resample_cftime.py`
  specialise GroupBy for time bins (`Resample`, `CFTimeGrouper`). Resampling over a
  pandas time index uses `pd.Grouper`.
- `rolling.py` (`Rolling`, `Coarsen` and their DataArray/Dataset subclasses),
  `rolling_exp.py` (`RollingExp`, needs numbagg), `weighted.py` (`Weighted`;
  `weights` must be a DataArray without missing values; NaN data is masked).
- `missing.py`: interpolation (`interp`, `interp_na`) plus `ffill`/`bfill`.
  Needs bottleneck or numbagg for fill; scipy for most interpolation methods.
- `parallel.py`: `map_blocks`, which requires dask. `template` and result dims/coords
  are checked.
- `accessor_dt.py`, `accessor_str.py`: `.dt` and `.str` accessors.
  `extensions.py`: `register_dataarray_accessor` and `register_dataset_accessor`.
  Re-registering a name emits `AccessorRegistrationWarning`.
- `formatting.py`, `formatting_html.py`: text and HTML reprs. They are controlled by the
  `display_*` options.

## Callers outside `core/`
- `xarray/__init__.py` re-exports the public API.
- `xarray/backends/*` (`api.py`, `zarr.py`, `netCDF4_.py`, `common.py`, ...) use `Dataset`,
  `Variable`, `indexing`, `combine`, `merge`, `utils` and `file_cache_maxsize`.
- `xarray/conventions.py` and `xarray/coding/*` use `Variable`, `indexing` and `duck_array_ops`.
  `coding/cftimeindex.py` and `coding/frequencies.py` also use `core` helpers.
- `xarray/plot/*`, `xarray/convert.py`, `xarray/testing.py`, `xarray/tutorial.py` and
  `xarray/util/generate_*.py` use the containers, `utils` and `formatting`.

## Cross-cutting invariants
- Dimension names are hashables. A dimension coordinate has the same name as its single dim, and
  becomes an index by default. Indexes must stay consistent with their coordinate variables
  (`assert_no_index_corrupted`).
- Operations return new objects, and `inplace`-style mutation is limited to explicit
  methods such as `__setitem__`, `update` and `coords[...] =`. `IndexVariable` data is immutable.
- `keep_attrs` defaults to dropping attrs for most operations, with `OPTIONS["keep_attrs"]`
  as global override. Per-call arguments take precedence.
- Arithmetic aligns with `arithmetic_join` (default inner). Name is kept only if all operands
  share it.
- Dask-backed data stays lazy unless an op needs values. Lazy backend arrays are wrapped by
  the indexing classes so that indexing is deferred.
- Error conventions: `ValueError` for bad arguments or conflicts, `KeyError` for missing
  names, `MergeError` for conflicts, `TypeError` for wrong types.

## Running tests
Tests live in `xarray/tests/` (`testpaths` also include `properties/`). In this checkout
`test_dataarray.py`, `test_dataset.py`, `test_groupby.py` and `test_coordinates.py` are
absent. Core-relevant files that exist: `test_variable.py`, `test_indexes.py`,
`test_indexing.py`, `test_merge.py`, `test_concat.py`, `test_combine.py`,
`test_computation.py`, `test_rolling.py`, `test_weighted.py`, `test_missing.py`,
`test_interp.py`, `test_dask.py`, `test_duck_array_ops.py`, `test_formatting.py`,
`test_options.py`, `test_utils.py`, `test_dtypes.py`, `test_accessor_dt.py`,
`test_accessor_str.py`, `test_extensions.py`.

```
./t python -m pytest xarray/tests/test_merge.py -q
./t python -m pytest xarray/tests/test_dataset.py -k "align" -q
./t python -m pytest xarray/tests -x -q -n 4    # whole suite; -n needs pytest-xdist
```
Markers: `flaky`, `slow`, `network`. Tests needing optional packages (dask, scipy, cftime,
bottleneck, sparse, ...) are skipped when they are not installed. Doctests are run with
`--doctest-modules xarray/core`.
