# Specification: `django/utils/`

`django/utils/` is a flat collection of helper modules with no single entry point. `__init__.py` is empty, so import each module directly. Nearly all of Django (and third-party code) imports from it. It sits at the bottom of the dependency graph. Most modules need nothing beyond the stdlib. A few lazily import `django.conf.settings`, `django.core.exceptions` or `django.http`. `django.utils` must not import higher layers (models, forms and so on) at module level.

Most-imported modules, by import count in `django/`: `translation`, `functional`, `encoding`, `deprecation`, `regex_helper`, `module_loading`, `http`, `html`, `text`, `safestring`, `version`, `timezone`, `datastructures`, `crypto`.

## Modules

### Lazy evaluation and class helpers
- `functional.py`:
  - `cached_property` stores its result in the instance `__dict__`. `classproperty` is a property on the class.
  - `lazy(func, *resultclasses)` returns a `__proxy__` (subclass of `Promise`) that evaluates on use. `lazystr` is the lazy `str` variant.
  - `keep_lazy(*resultclasses)` and `keep_lazy_text` make a function return a lazy result if any argument is lazy.
  - `LazyObject` and `SimpleLazyObject` defer construction of a wrapped object. `empty` is the sentinel for "not yet set up". `partition(predicate, values)` is also here.
- `decorators.py`:
  - `method_decorator` adapts a function decorator to methods. It can take a list of decorators and a `name=` to decorate a named method on a class.
  - `decorator_from_middleware` and `decorator_from_middleware_with_args` turn a middleware class into a view decorator. `make_middleware_decorator` is the underlying factory.
  - `sync_only_middleware`, `async_only_middleware` and `sync_and_async_middleware` set the `sync_capable` and `async_capable` flags on middleware factories.
  - `classonlymethod` is a classmethod that is not accessible from instances.
- `deconstruct.py`: `@deconstructible` adds `deconstruct()` to a class. It records the constructor args in `__new__` and is used by migrations, validators and storage.
- `deprecation.py`:
  - Warning categories `RemovedInDjango40Warning` and `RemovedInDjango41Warning`.
  - `RenameMethodsBase` and `warn_about_renamed_method` handle renamed methods.
  - `DeprecationInstanceCheck` is a metaclass for deprecated classes.
  - `MiddlewareMixin` is the base for old-style middleware. It supports sync and async `__call__`, and `process_request` and `process_response` hooks.
- `inspect.py`: signature helpers such as `get_func_args`, `func_accepts_kwargs`, `func_supports_parameter`, `method_has_no_args`.
- `hashable.py` (`make_hashable`, which turns dicts and lists into tuples), `itercompat.py` (`is_iterable`), `asyncio.py` (`async_unsafe`, which raises `SynchronousOnlyOperation` when called inside a running event loop unless `DJANGO_ALLOW_ASYNC_UNSAFE` is set), `tree.py` (`Node`, the AND/OR tree used by `Q` and `WhereNode`), `topological_sort.py` (`topological_sort_as_sets`, `stable_topological_sort`, `CyclicDependencyError`), `connection.py` (`BaseConnectionHandler` and `ConnectionProxy`, used by caches, DB connections and similar, with thread/async-local storage).

### Strings, HTML, encoding
- `safestring.py`: `SafeString` (a `str` that implements `__html__`), `SafeData`, `mark_safe`. `mark_safe` returns objects that already have `__html__` unchanged. It wraps callables as a decorator.
- `html.py`:
  - `escape` is lazy-aware and returns a `SafeString`.
  - `conditional_escape` skips anything with `__html__`.
  - `format_html` and `format_html_join` escape their arguments. `escapejs`, `json_script`, `linebreaks`, `strip_tags`, `strip_spaces_between_tags`, `urlize`, `smart_urlquote`, `avoid_wrapping` and the `html_safe` class decorator also live here.
- `text.py`:
  - `slugify`, `capfirst`, `wrap`, `get_valid_filename`, `get_text_list`, `normalize_newlines`, `smart_split`, `unescape_string_literal`, `camel_case_to_spaces`, `phone2numeric`.
  - `compress_string` and `compress_sequence` (gzip).
  - `Truncator` is a `SimpleLazyObject` with `chars` and `words`. `truncate` strings are translated through `gettext`.
- `encoding.py`:
  - `smart_str` returns lazy `Promise` objects untouched. `force_str` always returns `str`. The `*_bytes` variants do the same for bytes.
  - `strings_only=True` leaves `_PROTECTED_TYPES` unconverted. Decode failures raise `DjangoUnicodeDecodeError`.
  - `iri_to_uri`, `uri_to_iri`, `escape_uri_path`, `filepath_to_uri`, `punycode`.
  - Deprecated aliases `smart_text` and `force_text` remain.
- `lorem_ipsum.py`, `jslex.py` (`prepare_js_for_gettext`, used by `makemessages`), `regex_helper.py` (`normalize` reverses a regex into `(format, params)` pairs for URL reversing), `termcolors.py` (`colorize`, `make_style`, `parse_color_setting`), `xmlutils.py` (`SimplerXMLGenerator`), `ipv6.py` (`clean_ipv6_address`, `is_valid_ipv6_address`), `baseconv.py` (`BaseConverter`).

### HTTP, caching, security
- `http.py`:
  - URL quoting (`urlquote*` are deprecated). `urlencode(query, doseq)` handles `MultiValueDict`, drops nothing silently and raises `TypeError` for `None` values.
  - `http_date`, `parse_http_date` (raises `ValueError`), `parse_http_date_safe` (returns `None` on failure).
  - `base36_to_int` (raises `ValueError` if the input is over 13 characters), `int_to_base36`, `urlsafe_base64_encode` and `urlsafe_base64_decode`.
  - `parse_etags`, `quote_etag`, `is_same_domain`.
  - `url_has_allowed_host_and_scheme` is the redirect safety check. `is_safe_url` is a deprecated alias.
  - `parse_qsl` is a backport.
- `cache.py`: response and header helpers (`patch_vary_headers`, `patch_cache_control`, `patch_response_headers`, `add_never_cache_headers`, `get_max_age`), conditional-GET logic (`get_conditional_response`, `set_response_etag`), and per-URL cache keys (`get_cache_key`, `learn_cache_key`). Used by the cache middleware and `django.views.decorators`.
- `crypto.py`:
  - `salted_hmac` (the default algorithm is sha1, and the key is derived from `SECRET_KEY`).
  - `get_random_string`. Calling it without `length` is deprecated.
  - `constant_time_compare` and `pbkdf2`. `InvalidAlgorithm` is raised for unknown hash names.
- `_os.py`: `safe_join` returns the normalized absolute path. If the result escapes the base it raises `SuspiciousFileOperation`. The docstring says `ValueError`, but the code raises `SuspiciousFileOperation`. `to_path` and `symlinks_supported` are also here.
- `archive.py`: `extract(path, to_path)` and `Archive` choose `TarArchive` or `ZipArchive`. `UnrecognizedArchiveFormat` is raised for other formats. The base class strips the common leading directory and copies permissions only when the file is world-readable. It does not itself guard against path traversal (it just strips leading `/` and `\`).

### Dates, numbers, i18n
- `timezone.py`:
  - `now()` is aware when `USE_TZ` is true, otherwise naive.
  - `get_current_timezone`, `activate`, `deactivate`, `override`, `localtime`, `localdate`, `is_aware`, `is_naive`.
  - `make_aware` raises `ValueError` if the value is already aware, for non-pytz zones. `make_naive` does the same for naive values. `get_fixed_timezone`.
- `dateparse.py`: `parse_date`, `parse_time`, `parse_datetime` and `parse_duration`. These return `None` when the format does not match and raise `ValueError` for well-formatted but invalid values.
- `dateformat.py`: `format` and `time_format` implement the `date` template filter format characters (`DateFormat`, `TimeFormat`). `dates.py` holds the weekday and month name tables. `datetime_safe.py` is for years before 1900. `duration.py` holds `duration_string`, `duration_iso_string` and `duration_microseconds`. `timesince.py` holds `timesince` and `timeuntil` (`depth=2`, i18n strings).
- `numberformat.py`: `format(number, decimal_sep, decimal_pos, grouping, thousand_sep, force_grouping, use_l10n)`.
- `formats.py`: locale-aware `get_format`, `date_format`, `time_format`, `number_format`, `localize`, `localize_input`, `sanitize_separators`. It reads `django.conf.locale.*.formats` and `FORMAT_MODULE_PATH`. Results are cached per `(format_type, lang)`. `reset_format_cache` clears the cache and is called when settings change.
- `translation/`:
  - `__init__.py` is the public API: `gettext`, `ngettext`, `pgettext`, `*_lazy`, `activate`, `deactivate`, `override`, `get_language*`, `to_locale`, `to_language`, `get_language_info`, and so on.
  - Calls go through the `_trans` proxy. On first use of each function, `Trans.__getattr__` picks `trans_real` if `settings.USE_I18N` is true, otherwise `trans_null`, and caches the function on the object. Later changes to `USE_I18N` have no effect unless `_trans.__dict__` is cleared (tests do this on `setting_changed`).
  - `trans_real.py` holds `DjangoTranslation` (merges catalogs from Django, apps, `LOCALE_PATHS`) and `TranslationCatalog`. It also holds `get_language_from_request` and `parse_accept_lang_header`. State is thread/async-local.
  - `template.py` has `templatize`, used by `makemessages`. `reloader.py` hooks the autoreloader into `.mo` file changes.
- `version.py`: `VERSION`, `get_version`, `get_complete_version`, `get_docs_version`, `get_git_changeset`.

### Runtime and logging
- `autoreload.py`: the dev-server reloader. `StatReloader` polls mtimes. `WatchmanReloader` uses pywatchman. `get_reloader()` picks one. `run_with_reloader` runs the main function in a thread under a child process that is restarted (exit code 3) on change. `check_errors` records import errors so they can be re-raised.
- `log.py`: `DEFAULT_LOGGING` and `configure_logging` (called by `django.setup()`), `AdminEmailHandler`, `RequireDebugFalse`, `RequireDebugTrue`, `CallbackFilter`, `ServerFormatter`, `log_response`.
- `feedgenerator.py`: `SyndicationFeed`, `Rss201rev2Feed`, `RssUserland091Feed` and `Atom1Feed`. Used by `contrib.syndication`.
- `datastructures.py`:
  - `MultiValueDict` (`__getitem__` returns the last value and raises `MultiValueDictKeyError`, a `KeyError`, for missing keys).
  - `OrderedSet`, `ImmutableList`, `DictWrapper`, `CaseInsensitiveMapping`.
- `module_loading.py`: `import_string` raises `ImportError` for a path with no dot or a missing attribute. `autodiscover_modules`, `module_has_submodule`, `module_dir`.

## Callers
- `django.conf` (settings and lazy objects), `django.core` (management commands use `autoreload`, `termcolors`, `text`, `crypto`, `archive`, `translation`), `django.db` (`functional`, `tree`, `timezone`, `dateparse`, `connection`, `topological_sort`, `deconstruct`), `django.http` and `django.middleware` (`http`, `cache`, `datastructures`, `deprecation.MiddlewareMixin`, `crypto`), `django.template` (`html`, `safestring`, `text`, `formats`, `timesince`, `dateformat`, `translation`), `django.forms` and `django.contrib.*` (`translation`, `html`, `functional`, `formats`, `crypto`, `module_loading`).

## Invariants and gotchas
- Lazy strings (`Promise`) must survive `smart_str` and `keep_lazy`. Do not call `str()` on them early.
- `SafeString` operations: `+` of two safe strings is safe. `%` and `format` on safe strings is not. Anything wrapped in `mark_safe` bypasses autoescaping.
- Deprecated names are kept with `RemovedInDjango40Warning` or `RemovedInDjango41Warning`. Check the warning class before removing or adding anything.
- Moving an import inside a function is often done on purpose, to avoid circular imports and to avoid loading settings at import time.

## Tests
Tests are in `tests/utils_tests/` (one `test_<module>.py` per module). Related tests are in `tests/i18n/`, `tests/cache/`, `tests/template_tests/` and `tests/middleware/`. Run them with Django's own runner:

```
./t python tests/runtests.py utils_tests
./t python tests/runtests.py utils_tests.test_text.TestUtilsText.test_slugify
./t python tests/runtests.py i18n
```

`utils_tests` is the test label for the whole directory. A module (`utils_tests.test_html`), a class or a method can also be given. Add `-v 2` for verbose output and `--parallel 1` to debug. There is no `test_autoreload.py` or `test_log.py` in `tests/utils_tests/` in this checkout. `autoreload` is only touched by `tests/template_tests/test_autoreloader.py`.
