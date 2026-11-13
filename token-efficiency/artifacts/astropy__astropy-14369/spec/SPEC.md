# Spec: `astropy/units/format/`

Unit-string formatters and parsers. Each format is a class (never instantiated) that converts between `astropy.units` unit objects and strings.

## Modules

| File | Purpose / main names |
|---|---|
| `__init__.py` | Re-exports all formats; defines `get_format(format=None)` and `_known_formats()`. |
| `base.py` | `Base`: abstract base and registry. |
| `generic.py` | `Generic` (default, FITS-like grammar, ply lexer/parser), `Unscaled` (Generic without scale), module function `_to_string(cls, unit)` shared with OGIP. |
| `fits.py` | `Fits(Generic)`, name `"fits"`. |
| `vounit.py` | `VOUnit(Generic)`; custom-unit creation. |
| `ogip.py` | `OGIP(Generic)`; its own lexer/grammar. |
| `cds.py` | `CDS(Base)`; its own lexer/grammar. |
| `console.py` | `Console(Base)`, output-only ASCII art. |
| `unicode_format.py` | `Unicode(Console)`, output-only, name `"unicode"`. |
| `latex.py` | `Latex(Base)`, `LatexInline(Latex)` (name `"latex_inline"`); output-only. |
| `utils.py` | Shared helpers: `get_grouped_by_powers`, `split_mantissa_exponent`, `decompose_to_known_units`, `format_power`, `did_you_mean_units`, `unit_deprecation_warning`. |
| `*_lextab.py`, `*_parsetab.py` | Generated ply tables for generic, cds and ogip. Do not edit by hand. Regenerate by deleting them and running `pytest astropy/units`. Fits and VOUnit reuse the generic tables. |

## Base class and registry (`base.py`)

- `Base.__new__` returns `cls`. "Instantiating" a format gives back the class, so all methods are classmethods.
- `__init_subclass__` registers each subclass in `Base.registry` under `cls.name`. If the subclass body does not set `name`, it defaults to `cls.__name__.lower()`. That gives `generic`, `unscaled`, `cds`, `console`, `unicode`, `latex`, `ogip`, `vounit`. `fits` and `latex_inline` set it explicitly.
- Defaults: `Base.parse(s)` and `Base.to_string(u)` raise `NotImplementedError`. A format is output-only exactly when it keeps `Base.parse`. `_known_formats()` uses this to build error messages.

## `get_format(format=None)`

- `None` returns `Generic`.
- A `Base` subclass is returned as is. An instance of a format is the class itself, so it takes the same path.
- A `str` is matched case-insensitively against `Base.registry`. Unknown names raise `ValueError` ("Unknown format ... Valid formatter names are ...").
- Any other type raises `TypeError`.
- It returns the class, not an instance, despite the docstring.

## Callers

Inside `astropy/units`:
- `core.py` imports the package as `unit_format`.
  - `UnitBase.to_string(format=Generic)` calls `get_format(format).to_string(self)`. `__str__`, `__repr__` and `__bytes__` use `Generic`. `_repr_latex_` uses `Latex`.
  - `_UnitMetaClass.__call__` (i.e. `Unit("...", format=..., parse_strict=...)`) calls `get_format(format).parse(s)`. Details are under "Parse behaviour".
  - `core.py` assigns `unit_format.fits.UnitScaleError = UnitScaleError` after defining it. `fits.py` and `vounit.py` raise `core.UnitScaleError`, so `from astropy.units.format.fits import UnitScaleError` works only through this patch.
- `quantity.py` imports `Base` and `Latex`.
- `function/core.py` and `structured.py` pass a format through to `to_string`.
- `__init__.py` runs `core = sys.modules["astropy.units.core"]` to avoid a circular import. The format modules do `from . import core`, so `astropy.units.core` must be importing this package when it first loads. Importing `astropy.units.format` on its own first would fail with `KeyError`.

Outside:
- `io/votable/tree.py` uses `Unit(..., format=<default>, parse_strict="silent")`. It tries `cds` or `vounit` by VOTable version, then the user's `unit_format`. It writes with `to_string("cds")`.
- `io/ascii/cds.py` uses `format="cds"`.
- `io/fits` (`column.py`, `connect.py`, `convenience.py`, `fitstime.py`) uses the `fits`, `generic` and `ogip` formats. It catches `UnitScaleError`.
- `visualization/units.py` accepts a format argument.

## Parse behaviour

- All text parsers are classmethods `parse(s, debug=False)`. They return a unit, raise `ValueError` on failure, and may emit `UnitsWarning`.
- `Unit(...)` wraps parse errors, unless `parse_strict` is `"silent"` or `"warn"`.
  - `NotImplementedError` (output-only format) passes through.
  - Other exceptions become `ValueError("'s' did not parse as <fmt> unit: ...")`. The format name is omitted for exactly `Generic`.
  - `"raise"` (default) raises. `"warn"` warns and returns an `UnrecognizedUnit`. `"silent"` returns an `UnrecognizedUnit`.
- Empty or whitespace strings are handled before the format: `Unit("")` is `dimensionless_unscaled`. `VOUnit.parse("")` also returns it.
- Parsing first tries a short circuit: the whole string as a single unit name via `_parse_unit(s, detailed_exception=False)`. Otherwise it runs the ply parser (`_parser`, `_lexer`, built lazily by `classproperty(lazy=True)`).
- An empty-message `ValueError` from the grammar becomes "Syntax error parsing unit 's'" (CDS: "Syntax error").

**Generic**
- Accepts `bytes` (ASCII-decoded).
- Non-ASCII input is NFC-normalized. GREEK MU becomes MICRO SIGN, U+2212 becomes `-`, superscript digits become `(n)` powers, and `°`, `°C` and `°F` become `deg`, `deg_C` and `deg_F`.
- `_parse_unit` maps symbols such as `%`, `′`, `″`, `Å`, `Ω`, `µ`, `⊙` and `⊕` via the `_unit_symbols`, `_prefixable_unit_symbols` and `_unit_suffix_symbols` tables. Names are looked up in the current unit registry, so enabled units and aliases are honoured.
- Grammar supports `*`, `.`, `/`, `**`, `^`, factors like `10**3`, `1e-3`, fractional powers `(1/2)`, and the functions `sqrt`, `mag`, `dB`, `dex`.
- Comma-separated entries build a `StructuredUnit`.
- More than one `/` (not counting `(n/m)` powers) raises `UnitsWarning`.

**Fits**
- Only a fixed set of names and prefixes is known (`_generate_unit_names`). A name outside it raises `ValueError`.
- Numeric factors other than `10**n` are rejected, and the base must be 10.
- Function units are rejected.
- Deprecated names warn, but the deprecated sets are currently empty.

**VOUnit**
- `"unknown"` and `"UNKNOWN"` return `None`.
- More than one `/` raises `UnitsError`.
- Unknown but identifier-like names become custom units, with a `UnitsWarning`. Quoted names such as `'foo'` become custom units without a warning. Both are stored in the class-level `VOUnit._custom_units`.
- Function units are rejected.
- Deprecated names (e.g. `erg`, `Angstrom`, `au`, `G`) warn on use.

**OGIP**
- Whitespace is significant: it can mean a product.
- `UNKNOWN` is a token; the lexer rule returns `None`, so it parses to `None` rather than a unit.
- A non-power-of-10 scale warns.
- Math functions are known, but only `sqrt` is supported. Others raise `ValueError`. `Crab` and `mCrab` are deprecated.

**CDS**
- Whitespace anywhere raises `ValueError`.
- Supports `10+3`, `10-3` and `x`/`×` factor syntax, `[...]` (a `dex(...)` unit), `---` and `-` (dimensionless), and `%`.
- Only units from `astropy.units.cds` are valid.
- Only base-10 exponents are allowed.

## Output behaviour

`to_string(unit)` is a classmethod that takes a `UnitBase` and returns `str`.

- Composite units are written as scale, then positive powers, then negative powers. Named units are written with their format name: `unit.get_format_name(fmt)`, which falls back to the name.
- **Generic** (`generic._to_string`) writes the scale as `%g`, then positives, then `/ x` or `/ (x y)`. Entries are sorted case-insensitively by name. A unit that is only negative powers starts with `1`. `Unscaled` omits the scale.
- **Fits, OGIP, VOUnit, CDS** first call `utils.decompose_to_known_units`. This replaces units the format does not know with their `_represents` definition, recursively. If the unit is not a `Unit`, e.g. a `PrefixUnit` or `IrreducibleUnit`, the `ValueError` propagates.
  - Fits writes `10**n` for the scale. A scale that is not a power of 10 raises `UnitScaleError`. Entries are sorted by descending power.
  - VOUnit joins entries with `.` and writes powers as `**p`, or `(p)` for fractions. It raises `UnitScaleError` for a scaled dimensionless unit. It raises `ValueError` for `da` and `d` prefixes and for names outside the standard.
  - OGIP uses `generic._to_string`, with `**` powers. It warns if the scale is not a power of 10.
  - CDS writes `---` for dimensionless and `%` for 0.01. Otherwise it writes `mantissa x 10±n` followed by the units joined with `.`. Powers are written as integers, with `int(power)`.
- **Console** writes multi-line fraction art when there are negative powers, and `^n` superscripts. **Unicode** uses `─`, `×` and superscript characters, and its `_format_superscript` raises `KeyError` for characters outside digits, `-`, `−` and `/`.
- **Latex** returns `$\mathrm{...}$`.
  - `\frac{}{}` is used for negative powers, and `LatexInline` uses negative exponents instead. Units are separated by `\,`.
  - A per-unit `_format["latex"]` override wins. Underscores are escaped.
  - A base whose LaTeX already ends in a superscript, e.g. `deg`, is spelled with `short_names[0]` before the power is added.
  - `Latex.format_exponential_notation` handles NaN and infinity.

## Known quirks (as is)

- `utils.format_power` tests the misspelled attributes `denonimator` and `nominator`, so that integer-normalization branch never runs.
- `OGIP._to_decomposed_alternative` ends with `generic._to_string(unit)`, missing the `cls` argument. It would raise `TypeError` if reached.
- `Generic._to_string` returns `None` for anything that is not a `CompositeUnit` or `NamedUnit`.

## Tests

There is no `format/tests` directory and no `test_format.py`. Format behaviour is tested in:
- `astropy/units/tests/test_units.py`
- `astropy/units/tests/test_aliases.py`
- `astropy/units/tests/test_logarithmic.py`
- `astropy/units/tests/test_structured.py`
- `astropy/units/tests/test_quantity.py`
- `astropy/io/fits/tests/test_connect.py`
- `astropy/io/votable/tests/`
- `astropy/io/ascii/tests/`
- doctests in `format/console.py` and `format/unicode_format.py`, plus `docs/units/format.rst`.

Run, from the repository root:

```
./t python -m pytest astropy/units/tests/test_units.py astropy/units/tests/test_aliases.py -q
./t python -m pytest astropy/units -q
./t python -m pytest astropy/units/format --doctest-modules -q
```

The first command passes (299 tests).
