# Specification: `astropy/io/fits/`

Pure-Python FITS reader/writer (derived from PyFITS) plus two C extensions. Public API is re-exported from `astropy/io/fits/__init__.py`.

## Layout and purpose

**Top-level modules (`astropy/io/fits/`)**
- `__init__.py` – `Conf` config (`conf.enable_record_valued_keyword_cards`, `extension_name_case_sensitive`, `strip_header_whitespace`, `use_memmap`, `lazy_load_hdus`, `enable_uint`; all default True). Defines the public API: `open` = `hdu.hdulist.fitsopen`, `Header`, `Card`, `Column`, `ColDefs`, `FITS_rec`, `FITS_record`, `Section`, `GroupData`, `VerifyError`, plus everything in `card/column/convenience/diff/hdu.__all__`. Config is defined *before* the submodule imports because submodules read it.
- `card.py` – `Card` (one 80-char header card: keyword, value, comment; parse from string via `Card.fromstring`, format to `str(card)`), `Undefined`, `UNDEFINED`, value formatting helpers (`_format_value`, `_format_float`). Handles HIERARCH, CONTINUE (long strings), commentary cards, record-valued keyword cards (RVKC, `key.field: value`).
- `header.py` – `Header`: ordered list of `Card`s with dict-like access by keyword, `(keyword, n)` tuple, or integer index; `.comments`, `.add_history/comment/blank`, `.append/insert/update/extend/set/rename_keyword`, `Header.fromstring/fromfile/tofile/totextfile/fromtextfile`, `copy`, `clear`, `strip`. Also `_BasicHeader` (lightweight, used by `HDUList` lazy scanning) and `_DelayedHeader`.
- `column.py` – `Column` (name/format/unit/null/bscale/bzero/disp/start/dim/array), `ColDefs` (column collection; notifies the parent table/`FITS_rec` on change via `NotifierMixin`), `_AsciiColDefs`, format parsers (`_parse_tformat`, `_convert_fits2record`, `_convert_record2fits`, TDISP helpers), `_VLF` (variable-length array container), `_wrapx/_unwrapx` (X bit columns), `_makep` (P/Q descriptors).
- `fitsrec.py` – `FITS_rec` (numpy `recarray` subclass for table data; applies TSCAL/TZERO, bool/bit/string/VLA conversion lazily per-field; `_converted` cache), `FITS_record` (single row view).
- `file.py` – `_File`: low-level file/stream/URL/gzip/bz2/zip/pathlib wrapper. Modes `readonly|update|append|denywrite|ostream` (`_normalize_fits_mode`); memmap handling; `readarray`, `writearray`, `_overwrite_existing`.
- `verify.py` – `_Verify` mixin (`verify(option)`, `run_option`), `_ErrList`, `VerifyError`, `VerifyWarning`. Options: `ignore|warn|exception|fix|silentfix` and `fix+warn`, etc.
- `util.py` – `NotifierMixin`, file-object introspection (`isreadable`, `iswritable`, `fileobj_mode`, …), `_array_from_file/_array_to_file`, `ignore_sigint`, `encode_ascii/decode_ascii`, `itersubclasses`.
- `convenience.py` – one-call functions: `getheader`, `getdata`, `getval`, `setval`, `delval`, `writeto`, `append`, `update`, `info`, `printdiff`, `tabledump`, `tableload`, `table_to_hdu`; helper `_getext` resolves `ext`/`extname`/`extver`/positional args.
- `diff.py` – `FITSDiff`, `HDUDiff`, `HeaderDiff`, `ImageDataDiff`, `RawDataDiff`, `TableDataDiff` (all `_BaseDiff`; `.identical`, `.report()`), `report_diff_keyword_attr`.
- `connect.py` – registers the `'fits'` format with `astropy.table.Table` (I/O registry: `is_fits`, `read_table_fits`, `write_table_fits`); mixin column encode/decode (`_encode_mixins`, `_decode_mixins`). Imported by `astropy/table/__init__.py`.
- `fitstime.py` – FITS time-coordinate convention (`fits_to_time`, `time_to_fits`) used by `connect.py`.
- `_utils.pyx` (Cython, `_utils.so`) – fast helpers; `src/compressionmodule.c` → `compression` extension (tile compression via bundled cfitsio); `setup_package.py` builds them.
- `scripts/` – CLI entry points (`setup.cfg`): `fitsinfo`, `fitsheader` (`HeaderFormatter`, `parse`), `fitsdiff`, `fitscheck` (checksum verify/update).

**`hdu/` subpackage**
- `base.py` – `_BaseHDU` (metaclass `_BaseHDUMeta` auto-registers subclasses via `match_header`), `_ValidHDU` (header/data lifecycle, size computation, CHECKSUM/DATASUM, `add_checksum`, `update_header`, `_writeto`), `ExtensionHDU`, `NonstandardExtHDU`, `_NonstandardHDU`, `_CorruptedHDU`, `register_hdu/unregister_hdu`, `DELAYED`, `BITPIX2DTYPE`, `DTYPE2BITPIX`. `_hdu_class_from_header` picks the class by trying registered classes (user-registered first, then `itersubclasses`) via `match_header`.
- `hdulist.py` – `fitsopen` (public `fits.open`) and `HDUList` (list subclass: indexing by int/name/`(name, ver)`, `append/insert/pop`, `flush`, `writeto`, `close`, `info`, `index_of`, `update_extend`, `fromstring`, `fromfile`, context manager; lazy loading with `_read_next_hdu`).
- `image.py` – `_ImageBaseHDU`, `PrimaryHDU`, `ImageHDU`, `Section` (`hdu.section[...]` partial read without loading whole image). Scaling (BSCALE/BZERO), `scale()`, unsigned-int convention (`uint`).
- `table.py` – `_TableLikeHDU`, `_TableBaseHDU`, `TableHDU` (ASCII), `BinTableHDU`, `FITSTableDumpDialect`; `from_columns`, `columns`, `dump/load`.
- `compressed.py` – `CompImageHDU` (subclass of `BinTableHDU`; presents a tile-compressed image as an image; `CompImageHeader` translates ZXXX keywords ↔ image keywords; calls the `compression` C module).
- `groups.py` – random-groups: `GroupsHDU`, `GroupData`, `Group`.
- `streaming.py` – `StreamingHDU` (write HDU incrementally).
- `nonstandard.py` – `FitsHDU` (FITS-in-FITS, XTENSION='FITS').

## Data flow

`fits.open(name)` → `_File` (opens/decompresses) → `HDUList._readfrom` → reads header blocks (2880 bytes) into `Header` → `_BaseHDU._readfrom_internal` → `_hdu_class_from_header` chooses class → HDU keeps `_data_offset`, and `.data` is a lazy property (`lazyproperty`) that memmaps/reads on first access. Writing: `HDUList.flush/writeto` → each HDU `_prewriteto` (update header, checksum), `_writeheader`, `_writedata`, `_postwriteto`. Table data lives in `FITS_rec` with `ColDefs`; header TFORM etc. are regenerated from `ColDefs` at write time.

## Callers outside the package
`astropy.table` (via `connect`), `astropy.wcs` (`wcs.py`), `astropy.nddata.ccddata`, `astropy.visualization` (`fits2bitmap`, wcsaxes), `astropy.io.votable.tree` (fits-in-votable), `astropy.io.misc.asdf` fits tags, `astropy.timeseries.io` (kepler), `astropy.utils.diff`/`metadata` tests, `astropy.tests.runner`.

## Behaviours callers rely on
- **Open**: default `mode='readonly'`, `memmap=conf.use_memmap`, `lazy_load_hdus=conf.lazy_load_hdus`. An empty file raises `OSError`; non-FITS data raises `OSError` ("Header missing END card"/not a FITS file) unless `ignore_missing_end=True`. `ostream` mode creates an empty `HDUList`. Update/append changes are written on `flush()`/`close()`; `save_backup=True` makes `.bak`. Opened HDULists are closed explicitly or via `with`; memmapped data is read-only for `readonly`/`denywrite`; `data` stays valid after close only if loaded into memory (otherwise a view of the closed mmap is kept alive).
- **HDUList**: the first HDU must be primary (`PrimaryHDU`/`GroupsHDU`); appending an extension to an empty list auto-inserts an empty `PrimaryHDU`; inserting at 0 converts types as needed. Name lookup is case-insensitive unless `extension_name_case_sensitive`; missing key raises `KeyError`; duplicate EXTNAMEs return the first match with a warning-free lookup (use `(name, ver)`). `writeto(..., overwrite=False)` raises `OSError` if the file exists. Default `output_verify='exception'` for `writeto`, `'fix'` for `flush`.
- **Header**: keywords are uppercase-normalised (HIERARCH allows mixed case); indexing a missing keyword raises `KeyError`, bad index `IndexError`; commentary keywords (`COMMENT`, `HISTORY`, blank) return a `_HeaderCommentaryCards`; duplicate keywords are allowed (use `(kw, n)`); values: str, bool, int, float, complex, `UNDEFINED`, None. `Header.copy`, iteration yields keywords. Card images are always padded to 80 chars; header padded to multiples of 2880 bytes. Invalid cards are parsed lazily and reported at `verify()`.
- **Card**: keyword ≤ 8 chars (else HIERARCH with a warning); string values longer than a card are split using CONTINUE; floats formatted with up to 16 significant digits; comments truncated with a warning when they do not fit.
- **Data**: image data is a numpy array in native byte order after scaling; BITPIX→dtype map in `BITPIX2DTYPE`; scaled ints become float32/64 unless `do_not_scale_image_data`; `uint=True` default yields unsigned ints for BZERO convention. Table data is `FITS_rec`; fields convert on access (bool 'T'/'F', scaled columns, strings stripped of trailing spaces, VLAs as object arrays). Assigning `hdu.data` updates NAXIS/BITPIX etc. on write, not immediately; call `hdu.update_header()`.
- **Verification**: `VerifyError` for unfixable problems under `exception`; fixable ones are warnings (`VerifyWarning`) under `fix`/`warn`.
- **Convenience**: `getdata(file, ext)` returns data (with `header=True` returns `(data, header)`); `ext` defaults to first HDU with data (primary if it has data, else first extension); `writeto` raises `OSError` on existing file unless `overwrite=True`; `getval/setval/delval` operate in place; `append` creates the file if missing.
- **Checksums**: `checksum=True` on open verifies (warns on mismatch); on write adds CHECKSUM/DATASUM.
- **Compressed images**: `compression_type` in `RICE_1` (default), `GZIP_1`, `GZIP_2`, `PLIO_1`, `HCOMPRESS_1`; `tile_size` default is one row; lossy quantisation controlled by `quantize_level`.

## Tests
Tests are in `astropy/io/fits/tests/` (data in `tests/data/`; module per area: `test_core`, `test_hdulist`, `test_image`, `test_table`, `test_header` via `test_core`, `test_diff`, `test_checksum`, `test_connect`, `test_fitstime`, `test_groups`, scripts tests, etc.). Run:

```
./t python -m pytest astropy/io/fits -q
./t python -m pytest astropy/io/fits/tests/test_table.py -k name
```
Compiled extensions (`compression`, `_utils`) must be built in place. Note: in this checkout's environment numpy is 1.25, which removed `np.int` and similar aliases still used by this older code, so many tests error at collection or fail with `AttributeError: module 'numpy' has no attribute 'int'` (e.g. `connect.py` import, `test_core.py::TestCore::test_byteswap`); this is environmental, not a regression.
