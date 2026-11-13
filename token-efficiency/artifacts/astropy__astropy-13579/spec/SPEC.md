# Spec: `astropy/wcs/wcsapi/wrappers/`

Wrappers that take an object implementing the Low Level WCS API (`BaseLowLevelWCS`) and return another one with modified behaviour. The only concrete wrapper is a slicing wrapper.

## Files

| File | Purpose |
|---|---|
| `__init__.py` | `from .sliced_wcs import *` (so `sanitize_slices` and `SlicedLowLevelWCS`) and `from .base import BaseWCSWrapper`. `astropy/wcs/wcsapi/__init__.py` does `from .wrappers import *`, so these names are importable from `astropy.wcs.wcsapi`. `astropy/wcs/wcsapi/__init__.py` does `from .wrappers import *`, so all three names are importable from `astropy.wcs.wcsapi`. |
| `base.py` | `BaseWCSWrapper(BaseLowLevelWCS, metaclass=abc.ABCMeta)` |
| `sliced_wcs.py` | `sanitize_slices`, `combine_slices` (not in `__all__`), `SlicedLowLevelWCS` |
| `tests/__init__.py` | Empty. There are no test files in this directory. |

## `BaseWCSWrapper` (`base.py`)

- `__init__(self, wcs, *args, **kwargs)` only stores `self._wcs = wcs`.
- It passes these properties straight through to `self._wcs`: `pixel_n_dim`, `world_n_dim`, `world_axis_physical_types`, `world_axis_units`, `world_axis_object_components`, `world_axis_object_classes`, `pixel_shape`, `pixel_bounds`, `pixel_axis_names`, `world_axis_names`, `axis_correlation_matrix`, `serialized_classes`.
- `pixel_to_world_values` and `world_to_pixel_values` are abstract, so subclasses must implement both.
- `__str__` returns `wcs_info_str(self)`. `__repr__` is `object.__repr__` + newline + `str(self)`.
- It does not define `array_shape`, `array_index_to_world_values` and so on. Those come from `BaseLowLevelWCS`.

## `sanitize_slices(slices, ndim)` (`sliced_wcs.py`)

Normalises an array-order slice specification into a list of exactly `ndim` items, each a `slice` or an integer.

- A non-tuple/list input is wrapped as a 1-tuple.
- A slice that is longer than `ndim` raises `ValueError`.
- Any iterable item (for example an array or list) raises `IndexError`.
- A single `Ellipsis` is expanded to `slice(None)` entries, enough to reach `ndim`. More than one `Ellipsis` raises `IndexError`.
- A slice with a step that is truthy and not 1 raises `IndexError`. A step of `None` or 1 is accepted. Items that are not a `slice` or `numbers.Integral` raise `IndexError`.
- Missing trailing entries are padded with `slice(None)`.
- Negative indices and `stop` values are not normalised or rejected here.

## `combine_slices(slice1, slice2)`

Composes two successive 1-D slices into one. `slice1` must be a slice. `slice2` may be an int, in which case the result is an int (`slice2`, plus `slice1.start` when that is set). Any slice with a step that is not `None` raises `ValueError`. Note that `step=1` is also rejected here, unlike in `sanitize_slices`. Negative indices are not handled, and the result is not clipped to the array extent.

## `SlicedLowLevelWCS(wcs, slices)` (`sliced_wcs.py`)

Subclass of `BaseWCSWrapper`. It does not modify the wrapped WCS. It records which pixel and world dimensions are kept and translates every call.

### Construction

- `slices` is in **array (numpy) order**, i.e. reversed relative to pixel order. It is sanitised against `wcs.pixel_n_dim`.
- If `wcs` is already a `SlicedLowLevelWCS`, the slices are composed with `combine_slices` and `self._wcs` is the original underlying WCS. Chains of nested wrappers are therefore never built.
- Internal state:
  - `_wcs`
  - `_slices_array` (array order)
  - `_slices_pixel` (reversed copy, pixel order)
  - `_pixel_keep`: indices of pixel axes whose slice is not an integer
  - `_world_keep`: indices of world axes correlated, via `axis_correlation_matrix[world, pixel]`, with at least one kept pixel axis
- Integer slices drop pixel axes. World axes are dropped only if they depend on no kept pixel axis. Dropping a pixel axis therefore does not necessarily drop a world axis.
- If no pixel axes or no world axes remain, it raises `ValueError`.

### Behaviour of the methods and properties

- `pixel_n_dim` and `world_n_dim` are the counts of kept axes.
- `world_axis_physical_types`, `world_axis_units`, `world_axis_names` and `world_axis_object_components` are selected with `_world_keep`. `pixel_axis_names` is selected with `_pixel_keep`.
- `world_axis_object_classes` keeps only the classes whose keys are used by the kept components.
- `axis_correlation_matrix` is the wrapped matrix restricted to the kept rows and columns.
- `array_shape`:
  - Returns `None` if the wrapped `array_shape` is falsy.
  - Otherwise returns the sliced shape, computed with `np.broadcast_to(0, shape)[slices].shape`.
- `pixel_shape` is the reversed `array_shape`, or `None` when `array_shape` is falsy.
- `pixel_bounds`:
  - Returns `None` if the wrapped bounds are `None`.
  - Otherwise returns a tuple of `(min, max)` pairs for the kept axes, shifted by the slice start.
  - It is not clipped to the slice stop.
- `pixel_to_world_values(*pixel_arrays)`:
  - Takes one array per kept pixel axis.
  - Fills dropped axes with their integer index, and adds `slice.start` to kept axes.
  - Broadcasts the inputs, calls the wrapped WCS, and selects the kept world outputs.
  - Returns a single array (not a list) when exactly one world axis remains and the wrapped WCS has more than one.
  - A 0-d ndarray result is returned unchanged.
- `world_to_pixel_values(*world_arrays)`:
  - Takes one array per kept world axis. Dropped world axes are filled with `1.` (an arbitrary value).
  - Broadcasts the inputs and calls the wrapped WCS, subtracts `slice.start` from the pixel results, and keeps the kept pixel axes.
  - Returns a bare array rather than a tuple when one pixel axis remains and the wrapped WCS has more than one.
  - Because dropped world axes are filled with an arbitrary value, results for kept pixels are only exact if the kept pixel axes are independent of the dropped world axes. Treat this as a limitation.
- `dropped_world_dimensions` (a `lazyproperty`):
  - Returns a `dict`, empty when no world axes are dropped.
  - Otherwise it has the keys `value`, `world_axis_names`, `world_axis_physical_types`, `world_axis_units`, `world_axis_object_components`, `world_axis_object_classes` (a dict) and `serialized_classes`.
  - `value` is computed at pixel 0 of every kept pixel axis, and is therefore relative to the slice start.
  - It is cached, so it does not change after first access.

## Callers

Inside `astropy/wcs`:

- `astropy/wcs/wcsapi/fitswcs.py`: `SlicedFITSWCS(SlicedLowLevelWCS, HighLevelWCSMixin)`. It adds the high-level API.
- `astropy/wcs/wcs.py` (about line 3106): `WCS.__getitem__` returns a `SlicedFITSWCS` for slices that drop axes.
- `astropy/wcs/wcsapi/sliced_low_level_wcs.py`: a deprecated shim that re-exports `SlicedLowLevelWCS` and `sanitize_slices` and emits `AstropyDeprecationWarning` on import.

Outside `astropy/wcs`:

- `astropy/nddata/mixins/ndslicing.py` and `nddata.py`: they slice `NDData.wcs.low_level_wcs`.
- `astropy/visualization/wcsaxes/wcsapi.py`: it uses `isinstance(..., SlicedLowLevelWCS)` checks and reads `_wcs`, and constructs `SlicedLowLevelWCS(wcs, wcs_slice[::-1])`. It therefore depends on the private attributes `_wcs` and `_slices_array`.
- `docs/wcs/wcsapi.rst` documents the class.

## Tests

There is no `wrappers/tests/test_*.py`, and no dedicated test file for `SlicedLowLevelWCS` exists in the repo (a comment in `wcsapi/tests/test_utils.py` mentions a `test_sliced_low_level_wcs.py` that is absent). Indirect coverage:

- `astropy/wcs/tests/test_utils.py` (`test_slice*`, through `WCS.__getitem__` and `SlicedFITSWCS`)
- `astropy/nddata/tests/test_nddata.py`
- `astropy/visualization/wcsaxes/tests/test_wcsapi.py` and `test_misc.py`

Run them with:

```
./t python -m pytest astropy/wcs/tests/test_utils.py astropy/nddata/tests/test_nddata.py astropy/visualization/wcsaxes/tests/test_wcsapi.py
```

Docs doctests for `docs/wcs/wcsapi.rst` need remote data.
