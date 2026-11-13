# Specification: `astropy/units/`

Physical units and quantities (numbers with units) on top of NumPy. Paths below are relative to `astropy/units/`.

## Layout and purpose

### Core
- `core.py` — unit machinery.
  - `UnitBase`: abstract base with arithmetic (`*`, `/`, `**`), `to()`, `decompose()`, `compose()`, `find_equivalent_units()`, `is_equivalent()`, `physical_type`, string formatting.
  - `NamedUnit` → `IrreducibleUnit` (base units such as m, kg; `UnrecognizedUnit` for parse-tolerant unknowns) and `Unit` (defined via a scale and a unit; `PrefixUnit` is a subclass). `CompositeUnit` is a scale times a list of (base unit, power).
  - `Unit(...)` is created via `_UnitMetaClass.__call__`: it parses strings, copies units, and returns `CompositeUnit` where appropriate. `parse_strict` can be `"raise"`, `"warn"` or `"silent"`.
  - `def_unit()` and `_add_prefixes()` define and register units in a namespace.
  - `_UnitRegistry` holds the *enabled* units, equivalencies and aliases. It is switched with the context managers/functions `set_enabled_units`, `add_enabled_units`, `set_enabled_equivalencies`, `add_enabled_equivalencies`, `set_enabled_aliases`, `add_enabled_aliases`. `get_current_unit_registry()` returns the current registry.
  - Exceptions: `UnitsError`, `UnitScaleError` (ValueError), `UnitConversionError` (ValueError), `UnitTypeError` (TypeError), and `UnitsWarning`.
  - `dimensionless_unscaled` and `one` are the unit-less constants.
- `quantity.py` — `Quantity(np.ndarray)`, the value + `unit` class.
  - `QuantityInfo` is the table/serialization metadata.
  - `SpecificTypeQuantity` is a base for subclasses that need a fixed physical type.
  - Functions `isclose`/`allclose`, and `conf.latex_array_threshold`.
  - `Quantity.__array_ufunc__` and `__array_function__` dispatch to `quantity_helper`.
- `utils.py` — helpers (`is_effectively_unity`, `sanitize_scale`, `validate_power`, `maybe_simple_fraction`, `resolve_fractions`, `quantity_asanyarray`) and docs generators (`generate_unit_summary`).
- `_typing.py` — `Annotated`-based typing (`Quantity[unit]`).
- `decorators.py` — `QuantityInput` / `quantity_input`: validates and converts function arguments from annotations or keywords (`equivalencies`, `strict_dimensionless`), and the return annotation.
- `equivalencies.py` — `Equivalency` (a `UserList`) and factories: `dimensionless_angles`, `logarithmic`, `parallax`, `spectral`, `spectral_density`, `doppler_radio/optical/relativistic`, `doppler_redshift`, `mass_energy`, `brightness_temperature`, `thermodynamic_temperature`, `beam_angular_area`, `temperature`, `temperature_energy`, `pixel_scale`, `plate_scale`, `molar_mass_amu`, plus lazy `with_H0` (via `__getattr__`, since it needs cosmology).
- `physical.py` — `PhysicalType`, `def_physical_type`, `get_physical_type`, and a lazy module `__getattr__` for named physical types. Maps unit dimensions to names ("length", "speed", ...). Handles temperature by replacing it with K.
- `structured.py` — `StructuredUnit` (units for structured dtypes) and `Structure`.
- `deprecated.py`, `required_by_vounit.py` — extra unit sets (`deprecated` and VOUnit-only units), enabled on demand and not by default.

### Unit definitions
`si.py`, `cgs.py`, `astrophys.py`, `imperial.py`, `misc.py`, `photometric.py`, `cds.py`. Each defines units with `def_unit` and registers them in the module namespace. `imperial`, `cds`, `deprecated` and `required_by_vounit` are **not** enabled by default. The package `__init__.py` star-imports modules and finishes with `set_enabled_units([si, cgs, astrophys, function_units, misc, photometric])`. `littleh` and `with_H0` are lazy attributes of the package.

### `format/`
String parsing and printing of units. `Base` (`base.py`) auto-registers subclasses by lowercase `name` in `Base.registry`. Formats: `Generic` (default), `Unscaled`, `CDS`, `Console`, `Fits`, `Latex`, `LatexInline`, `OGIP`, `Unicode`, `VOUnit`. `get_format(None)` returns `Generic`; a `Base` subclass is returned as is; an unknown name raises `ValueError`; a non-str, non-Base argument raises `TypeError`. `utils.py` has shared helpers. `generic`, `cds` and `ogip` use PLY lexers/parsers; the generated `*_lextab.py` and `*_parsetab.py` files are generated artifacts, so do not edit them by hand.

### `function/`
Function units: `FunctionUnitBase` and `FunctionQuantity` (`core.py`); `LogUnit`, `MagUnit`, `DexUnit`, `DecibelUnit`, and the quantities `LogQuantity`, `Magnitude`, `Dex`, `Decibel` (`logarithmic.py`). `function/units.py` defines `dex`, `dB`, `mag` and so on. `mixin.py` has the mixins for these. Arithmetic is restricted: for example, adding magnitudes combines the physical unit, and mixed operations raise `UnitTypeError`.

### `quantity_helper/`
NumPy interoperability.
- `converters.py`: `UFUNC_HELPERS` (a lazy registry of ufunc → function returning input converters and result unit), `UNSUPPORTED_UFUNCS`, and `converters_and_unit()`. It raises `UnitConversionError` / `UnitTypeError` / `TypeError` for incompatible units, for unsupported ufuncs, and for the `reduce`/`accumulate` methods on non-binary or non-unit-preserving ufuncs.
- `helpers.py`: per-ufunc unit rules (`helper_*`, for example `helper_sqrt`, `helper_multiplication`, trig functions that need radians).
- `function_helpers.py`: `SUBCLASS_SAFE_FUNCTIONS`, `FUNCTION_HELPERS`, `DISPATCHED_FUNCTIONS`, `UNSUPPORTED_FUNCTIONS` for `np.*` functions via `__array_function__`.
- `erfa.py`, `scipy_special.py`: registered lazily with `UFUNC_HELPERS.register_module` when erfa/scipy is available.

## How it fits together
- `Quantity` uses `Unit`/`CompositeUnit` for conversion. `UnitBase.to()` and `_get_converter` work in decomposed form; if the units are not convertible they try the equivalencies given as arguments plus those enabled in the registry, and otherwise raise `UnitConversionError`.
- String units go through `format.Generic` (default) in `Unit(str)`. `str()`/`format()` of units go back to the formatter.
- `physical.get_physical_type` relies on `unit.decompose()`, and `UnitBase.physical_type` uses it.
- `decorators` use `Quantity` and `Unit` to check the annotations.
- `function` classes subclass `Quantity` and are linked to `equivalencies.logarithmic`.

### External callers
Almost every subpackage imports `astropy.units`: `coordinates` (by far the most), `cosmology`, `io` (fits, ascii, votable, misc.yaml/asdf serialization), `table` (`Column.unit`, `QTable`; uses `QuantityInfo`), `modeling`, `time`, `timeseries`, `visualization`, `wcs`, `nddata`, `uncertainty`, `stats`, `constants` (`Constant` subclasses `Quantity`), `convolution`, `utils`. `astropy.constants` and `astropy.cosmology` also feed `with_H0` and similar equivalencies.

## Behaviour callers rely on
- `Quantity(value, unit=None, dtype=np.inexact, copy=True, order=None, subok=False, ndmin=0)`:
  - Integer input is upcast to float by default (pass `dtype=None` to keep it). A `Quantity` input without a unit keeps its own unit; with `unit` given, it is converted. A string such as `"1.5 m"` is parsed. If there is no unit, it is dimensionless. A `str` unit that can't be parsed raises `ValueError`.
  - Non-numeric dtypes (for example, strings) raise `TypeError`.
  - `subok=False` returns a plain `Quantity`, not a subclass.
- `q.to(unit, equivalencies=[], copy=True)` returns a new `Quantity`. `q.to_value(unit=None, equivalencies=[])` returns a bare value (a view when no conversion is needed). `q.value` is a view of the data. `q.to_value()` has no unit and returns the value itself.
- Incompatible conversions raise `UnitConversionError`. Adding or comparing incompatible quantities raises `UnitConversionError`, or `UnitTypeError` for ufuncs that need dimensionless input. Comparison of a Quantity with something not convertible via `==` returns `False`; ordering raises.
- Angle-like ufuncs (`np.sin`) convert to radian. `np.exp`, `np.log` and similar require dimensionless input (`UnitTypeError` otherwise). Scaled dimensionless quantities are converted to plain numbers.
- `out=` arguments must be Quantity (or `subok` compatible) and are checked; the unit of `out` is set according to the result.
- `**` accepts only scalar powers (`validate_power` turns floats near a simple fraction into `Fraction`). A non-scalar exponent raises `ValueError`/`TypeError`.
- Units are immutable and hashable. `Unit("m") == Unit("100 cm")` is true, since equality is tested on the decomposed form. Compound units are normalized (powers combined, ordered by name for display).- `Unit(x, parse_strict="raise")` raises `ValueError` for unrecognized strings. Other values create an `UnrecognizedUnit` with a warning or silently, which can't be converted.
- `Unit(...)` with a scale only (for example `Unit(2)`) creates a dimensionless scaled unit. `UnitScaleError` is raised if a scaled unit is not allowed in a context (for example, FITS or `Quantity` with function units).
- Registry switching (`set_enabled_units` etc.) is a context manager when used in a `with` block, and takes effect globally otherwise (it is not thread-safe). The `with` form restores the previous state on exit.
- `np.*` functions not listed in the helper sets raise `TypeError` (or are warned about) when called on a `Quantity`. Do not add functions without adding them to exactly one of the helper sets.
- Pickling and `copy` keep the unit. `__array_priority__` is 10000, so Quantity wins in mixed operations with ndarray.

## Tests
Tests are all in `astropy/units/tests/`, plus doctests inside the modules and `docs/units/`.

```
./t python -m pytest astropy/units -q
./t python -m pytest astropy/units/tests/test_quantity_non_ufuncs.py -q
./t python -m pytest astropy/units/tests/test_units.py -k "pickle" -q
./t python -m pytest astropy/units --doctest-modules -q
```

Test files: `test_units.py` (units), `test_format.py`, `test_equivalencies.py`, `test_logarithmic.py`, `test_physical.py`, `test_structured*.py`, `test_quantity_*` (Quantity, ufunc, array methods, non-ufunc `np` functions, decorator and annotations), `test_aliases.py`, `test_deprecated.py`, `test_photometric.py`, `test_utils.py`. Because many tests rely on the default enabled registry, tests that change it must restore it with `with`.
