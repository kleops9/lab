# Specification: `astropy/io/ascii/`

An extensible reader/writer for ASCII tables. It produces and consumes `astropy.table.Table`. All paths are relative to `astropy/io/ascii/`.

## Architecture

A format is a `BaseReader` subclass (`core.py`) that composes four parts:

- **Inputter** (`BaseInputter`): turns input into a list of lines.
- **Header** (`BaseHeader`): finds the header, builds the `Column` objects (names, `str_vals`), and parses table meta.
- **Data** (`BaseData`): selects data lines and applies `fill_values` masking. The same class does the writer-side formatting.
- **Outputter** (`TableOutputter`): converts string columns to typed numpy columns and builds the `Table`.

Header and Data each own a **Splitter** (`BaseSplitter`, `DefaultSplitter`, `WhitespaceSplitter`). `DefaultSplitter` is built on `csv`.

`BaseReader.__init__` cross-links `data.header` and `header.data`.

### Format registration (`MetaBaseReader`, core.py)

- Any class that defines `_format_name` in its own `__dict__` is added to `core.FORMAT_CLASSES`.
- If it also defines `_fast`, it is added to `core.FAST_CLASSES`.
- Registration also adds the `astropy.io.registry` reader and writer for `Table`:
  - the name `ascii.<_format_name>`, plus any `_io_registry_format_aliases`;
  - the writer is skipped if `_io_registry_can_write = False`;
  - `_io_registry_suffix` registers a filename identifier.
- A new format therefore needs only a subclass with `_format_name` and `_description`.

## Modules

| File | Purpose and main names |
|---|---|
| `__init__.py` | Re-exports the public API: all format classes, the `core` base classes, `read`, `write`, `get_reader`, `get_writer`, `set_guess`, `get_read_trace`. It imports `connect` first. |
| `core.py` | Base machinery (see above). Also holds the exceptions, `convert_numpy`, `_get_reader`/`_get_writer`, `_apply_include_exclude_names`, `CsvWriter`, `FORMAT_CLASSES`/`FAST_CLASSES`, and the `MaskedConstant` `masked`. |
| `ui.py` | The public entry points `read`, `write`, `get_reader`, `get_writer`, `set_guess`, `get_read_trace`. It also holds guessing (`_guess`, `_get_guess_kwargs_list`), chunked reading (`_read_in_chunks`) and kwarg type validation. |
| `connect.py` | Glue to `Table.read`/`Table.write`: `io_read`, `io_write`, `io_identify`, `_get_connectors_table` (used by the docs). |
| `docs.py` | `READ_DOCSTRING`, `WRITE_DOCSTRING`, `READ_KWARG_TYPES`, `WRITE_KWARG_TYPES`. |
| `basic.py` | `Basic` (`basic`, alias `ascii`), `NoHeader`, `CommentedHeader`, `Tab`, `Csv`, `Rdb`, with their Header/Data/Splitter classes. |
| `fastbasic.py` | `FastBasic` and `FastCsv`, `FastTab`, `FastNoHeader`, `FastCommentedHeader`, `FastRdb`. These wrap the Cython `cparser.pyx` (`CParser` for reading, `FastWriter` for writing). They are not `BaseReader` subclasses but use `MetaBaseReader`. |
| `fixedwidth.py` | `FixedWidth`, `FixedWidthNoHeader`, `FixedWidthTwoLine`, plus the `FixedWidth*` header/data/splitter classes. |
| `rst.py` | `RST` (a `FixedWidth` subclass). |
| `ecsv.py` | `Ecsv`, `EcsvHeader`, `EcsvOutputter`, `EcsvData`, `InvalidEcsvDatatypeWarning`. |
| `ipac.py` | `Ipac`, with `IpacFormatError` and `IpacFormatErrorDBMS`. |
| `cds.py` | `Cds`: the CDS/Vizier `ReadMe` format. Read-only. |
| `mrt.py` | `Mrt`: AAS Machine-Readable Table. It subclasses the `cds` classes and supports writing. |
| `daophot.py` | `Daophot`: `DaophotHeader`, `DaophotInputter`. Read-only. |
| `sextractor.py` | `SExtractor`. Read-only. |
| `latex.py` | `Latex`, `AASTex`, and the `latexdicts` dict of preset styles. |
| `html.py` | `HTML`. It needs BeautifulSoup (`bs4`) and raises `OptionalTableImportError` without it. |
| `qdp.py` | `QDP`: reads/writes QDP files with several tables and error columns. |
| `misc.py` | Small helpers: `first_true_index`, `first_false_index`, `sortmore`, `groupmore`. |
| `setup_package.py` | Builds the `cparser` C extension. `src/` holds the C tokenizer sources. |

## Callers

Outside this package:

- `astropy/table/__init__.py` imports `astropy.io.ascii.connect`, which registers `ascii.*` with the I/O registry. `Table.read(..., format="ascii.<fmt>")` then reaches `connect.io_read` → `ui.read`, and `Table.write` reaches `connect.io_write` → `ui.write`.
- `format="ascii"` means guess. A prefix `ascii.` is stripped and passed to `read` as `format=`.
- `astropy/coordinates/funcs.py` calls `ascii.read(..., names=...)`.
- `astropy/utils/iers/iers.py` uses `ascii.no_header` and `convert_numpy`.
- `astropy/io/fits/connect.py` converts to the ascii format.
- `astropy/table/pprint.py` shares formatting code.

Inside the package, the format modules depend on `core`, `basic` and `fixedwidth`. `ui.py` depends on every format module and on `cparser`.

## Behaviour callers rely on

### `ui.read(table, guess=None, **kwargs)`

- **Input.** `table` can be a filename, a file-like object, a newline-containing string, or a list of strings. A path is user-expanded (`~`).
- **Return value.** A `Table`.
- **kwargs handling.**
  - `read` deep-copies the kwargs.
  - Their types are validated against `READ_KWARG_TYPES` (duck-typed); a bad type raises `TypeError`. Unlisted kwargs and `None` values pass.
  - The kwarg `format` is resolved by `_get_format_class`: unknown names raise `ValueError`. The legacy `Reader=` kwarg also works.
- **Defaults.**
  - `fill_values` defaults to `[("", "0")]`, so empty fields become masked `0`.
  - `guess` defaults to the module global `_GUESS`, which is `True` and is changed by `set_guess`.
  - `fast_reader` defaults to enabled. It may be `bool`, `"force"`, or a dict (for example `chunk_size`, `use_fast_converter`, `exponent_style`).
- **Chunked reading.** If `fast_reader` is enabled and `chunk_size` is set, `read` goes through `_read_in_chunks`.
- **Fast reader disabled.** A user-supplied `Outputter` disables the fast reader.
- **Reading and guessing.**
  - With guessing on, the input is first read into a string, so streams are not consumed twice. This is skipped when `readme` is given (CDS).
  - A string with no newline gets `os.linesep` appended so it is not mistaken for a filename.
  - `_probably_html` puts `HTML` first in the guess list.
  - `_guess` builds the candidates (order is tuned; do not reorder casually). It runs: optional HTML, `Ecsv`, `FixedWidthTwoLine`, `RST`, `FastBasic`/`Basic`, Rdb, Tab, `Cds`, `Mrt`, `Daophot`, `SExtractor`, `Ipac`, `Latex`, `AASTex`, then the basic-style readers over delimiters `| , space \s` × quotechars `" '`.
  - A fast version is tried before its slow one.
  - Candidates that conflict with user kwargs are dropped, and duplicates are removed.
  - If fewer than two candidates remain, `_guess` returns `None` and `read` redoes a plain read. Errors then surface directly.
  - Each guess runs with `strict_names=True` and `guessing=True`. Numeric column names, or names with certain leading or trailing characters, are rejected under `strict_names`.
  - Only a whitelist of exceptions is swallowed: `InconsistentTableError`, `ValueError`, `TypeError`, `AttributeError`, `OptionalTableImportError`, `ParameterError`, `CParserError`. `OSError` propagates.
  - The last attempt uses the original kwargs without `strict_names`. If that also fails, `InconsistentTableError` lists all the failed guesses.
  - `get_read_trace()` returns the attempts for the last `read`.
- **Fast reader without guessing.** Without guessing, `fast_<format>` is tried first when it exists. On `ParameterError`, `CParserError` or `UnicodeEncodeError` it falls back to the slow reader. With `fast_reader="force"` it raises `InconsistentTableError` instead.

### `BaseReader.read` and `_get_reader`

`BaseReader.read` runs the pipeline in this order:

1. `inputter.get_lines`
2. `data.get_data_lines`
3. `header.update_meta`
4. `header.get_cols`
5. `check_column_names`
6. `get_str_vals`
7. `data.masks`
8. include/exclude names
9. outputter

- A row whose length differs from the header goes to `inconsistent_handler`. The default raises `InconsistentTableError`. Returning `None` skips the row.
- `InconsistentTableError` subclasses `ValueError`.
- `_get_reader` maps kwargs onto the instance:
  - `delimiter`, `comment`, `quotechar`, `header_start`, `data_start`, `data_end`, `converters`, `names`, `include_names`, `exclude_names`, `fill_values` and its include/exclude names, `encoding`, `strict_names`, and the `*_Splitter` classes.
  - A `header_start` change also moves `data_start` by the default header length. The exceptions are `fixed_width_two_line` and `commented_header`.
  - A format whose `header.start_line` is `None` rejects a non-`None` `header_start` with `ValueError`.
  - `names` containing `None` raises `TypeError`; duplicate `names` raise `ValueError`.
  - A slow reader given `fast_reader="force"` raises `ParameterError`.
- Names are de-duplicated (`_deduplicate_names`), then `names`, `include_names` and `exclude_names` are applied.
- Type inference (`convert_numpy`) tries bool, int, float, then str. A column can be forced to a type through `converters`.

### `ui.write(table, output=None, format=None, Writer=None, fast_writer=True, *, overwrite=False, **kwargs)`

- **Output target.**
  - The default format is `Basic`.
  - `output=None` writes to `sys.stdout`.
  - An existing path raises `OSError` unless `overwrite=True`.
- **Input table.**
  - A non-`Table` input is converted with `Table(...)`.
  - A `Table` is shallow-copied, so the caller's table is not altered.
- **Warnings.** `formats` keys that match no column give an `AstropyWarning`.
- **Fast writer.** It is disabled if the table has mixin columns.
- **Fast formats.** `FAST_CLASSES` writers write directly to the output.
- **Slow writers.**
  - `writer.write(table)` returns a list of lines, which are joined with `os.linesep`.
  - Files are opened with `newline=""`.
- **Slow-writer details.**
  - Multidimensional columns raise `ValueError` unless the class sets `max_ndim` higher. `max_ndim` is 1 by default, `None` (no limit) for ECSV, and 2 for HTML.
  - `fill_values=None` is treated as absent. A user `fill_values` is prepended to the class default (`_get_writer`).
  - `strip_whitespace` defaults to `True`.
  - The `commented_header` writer needs a `str` `comment`, otherwise `ValueError`.
  - `Ecsv.update_table_data` serializes mixin columns inside `serialize_context_as("ecsv")`.
- **Read-only formats.** `Cds`, `Daophot` and `SExtractor` set `_io_registry_can_write = False`.

### Misc

- `core.masked` is a `MaskedConstant`, used as the fill marker.
- Each reader instance keeps `meta = {"table": ..., "cols": ...}`. The table meta ends up in `Table.meta`.

## Tests

Run these from the repo root:

```
./t python -m pytest astropy/io/ascii -q
./t python -m pytest astropy/io/ascii/tests/test_read.py -k <expr>
```

- On the current checkout this gives 823 passed, 36 skipped and 6 xfailed in about 14 s.
- The tests are in `tests/`: `test_read`, `test_write`, `test_c_reader` (fast reader), `test_ecsv`, `test_fixedwidth`, `test_html`, `test_qdp`, `test_cds*`, `test_ipac_definitions`, `test_connect`, `test_types`, `test_compressed`.
- `tests/common.py` has shared helpers.
- `test_html` needs `bs4`.
- Doctests in the module docstrings: add `--doctest-modules`. The docs also live in `docs/io/ascii/`.
- The Cython extension must be built (`cparser*.so` present) before `ui` can be imported.
