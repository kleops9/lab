# Spec: `django/template/` and `django/utils/` (Django 4.1 alpha)

## 1. `django/template/` – the template system

Pipeline: **source → Lexer → Parser → NodeList (compiled `Template`) → `render(Context)` → str**.

### Core modules
- `base.py`: `Template` (compiles source; `render(context)` wraps `_render` and pushes `context.render_context`; `context.bind_template` is used so `Context.template` is set), `Origin`, `Token`/`TokenType` (TEXT, VAR, BLOCK, COMMENT), `Lexer`/`DebugLexer` (split on `{% %}`, `{{ }}`, `{# #}`), `Parser` (`parse(parse_until)`, `compile_filter`, tag/filter registries from `Library`), `FilterExpression`, `Variable` (resolves literals, then lookups: dict → attribute → list-index; callables are called unless `do_not_call_in_templates`; `alters_data` callables yield `string_if_invalid`; raises `VariableDoesNotExist`), `Node`, `NodeList`, `TextNode`, `VariableNode`, `render_value_in_context` (localizes, then escapes if autoescape), `token_kwargs`.
- `engine.py`: `Engine(dirs, app_dirs, context_processors, debug, loaders, string_if_invalid='', file_charset='utf-8', libraries, builtins, autoescape=True)`. `get_template`, `select_template`, `from_string`, `render_to_string`, `find_template`, `get_template_loaders`; `Engine.get_default()` returns the first configured Django-backend engine (raises `ImproperlyConfigured` if none). If `loaders` is None: filesystem (+ app_directories if app_dirs), wrapped in `cached.Loader` when `debug` is False.
- `context.py`: `BaseContext` (stack of dicts; `push`/`pop`/`update`, `__getitem__` newest-first, `flatten`, `new`), `Context` (`autoescape`, `use_l10n`, `use_tz`, `template_name`, `render_context`, `bind_template`), `RenderContext` (per-template isolation, used by tags for state), `RequestContext` (runs context processors on bind_template; `request` stored; processors from `Engine.template_context_processors`), `make_context(context, request=None)` (context must be a dict/None, else `TypeError`), `ContextPopException`.
- `library.py`: `Library` with decorators `tag`, `simple_tag`, `inclusion_tag`, `filter` (supports `is_safe`, `needs_autoescape`, `expects_localtime`, `stringfilter`), `SimpleNode`, `InclusionNode`, `parse_bits` (arg validation → `TemplateSyntaxError`), `InvalidTemplateLibrary`.
- `defaulttags.py` / `defaultfilters.py` / `loader_tags.py`: built-in tags (`if`, `for`, `with`, `url`, `csrf_token`, `cycle`, `include`, `extends`, `block`, …) and filters (`date`, `escape`, `safe`, `join`, `floatformat`, …). `loader_tags` implements block inheritance (`ExtendsNode`, `BlockNode`, `BlockContext`) and `IncludeNode`. `smartif.py` is the `{% if %}` expression Pratt parser.
- `loader.py`: `get_template`, `select_template`, `render_to_string(template_name, context, request, using)`; iterate over all backends (or the one named by `using`); raise `TemplateDoesNotExist` (collecting `chain` of tried exceptions) or `TemplateSyntaxError` if found but broken (`select_template` with empty list raises `TemplateDoesNotExist`).
- `response.py`: `SimpleTemplateResponse`, `TemplateResponse` – lazy rendering; `render()`, `add_post_render_callback`; pickling an unrendered response raises `ContentNotRenderedError`.
- `context_processors.py`: `debug`, `i18n`, `tz`, `static`, `media`, `csrf`, `request`.
- `exceptions.py`: `TemplateDoesNotExist(msg, tried, backend, chain)`, `TemplateSyntaxError`.
- `utils.py`: `EngineHandler` (the `django.template.engines` registry built from `settings.TEMPLATES`; keys by `NAME`/alias; raises `ImproperlyConfigured` on bad/duplicate aliases).
- `autoreload.py`: registers template dirs for the dev-server reloader and resets loaders on file change.
- `__init__.py`: exports `engines`, `Engine`, `Context`, `Template`, etc., and adds `{% builtins %}` to `base.builtins`.

### `loaders/`
`base.Loader` (`get_template(name, skip=None)` tries `get_template_sources`, honours `skip` origins to allow recursive `extends`; `get_contents(origin)`); `filesystem.Loader` (uses `safe_join`; skips paths outside dirs; `FileNotFoundError` → next); `app_directories.Loader` (subclass using each app's `templates/`); `locmem.Loader` (dict of name→source); `cached.Loader` (caches compiled templates and `TemplateDoesNotExist` by name+skip; `reset()`; template caching key includes skip origins).

### `backends/`
`base.BaseEngine` (settings `NAME`, `DIRS`, `APP_DIRS`, `OPTIONS`; `from_string`, `get_template`, `iter_template_filenames`), `django.DjangoTemplates` (wraps `Engine`, translates exceptions via `reraise` to backend-agnostic ones; `render(context, request)` uses `make_context`), `jinja2.Jinja2` (needs jinja2 installed; adds `url`, `static`, `csrf_input`, `csrf_token`), `dummy.TemplateStrings`, `utils.csrf_input(_lazy)`.

### Behaviours to rely on
- Output is `SafeString`-aware: variables are escaped unless `mark_safe` or `autoescape off`.
- Missing variables render `string_if_invalid` (default `''`); filters on missing vars are skipped; `if` treats exceptions as false.
- Silent failures: `VariableDoesNotExist` and attributes with `silent_variable_failure = True`.
- With `debug=True`, exceptions get `template_debug` info (`DebugLexer`).
- Parser errors raise `TemplateSyntaxError` (unknown tag/filter, unclosed block, bad args).
- Templates are re-entrant only via fresh `Context`; `RenderContext` keeps tag state per template.

### Callers
Inside: `django/utils/*` (`html`, `safestring`, `translation.template`, `formats`, `timezone`). Outside: `django.shortcuts.render`, `django.views.generic.base.TemplateResponseMixin`, `django.forms.renderers`, `django.contrib.admin` (many tags via `Library`), `django.core.mail`, `django.views.debug`, `django.core.checks.templates`, `django.test` (signals `template_rendered`, `setup_test_environment` instruments `Template._render`).

## 2. `django/utils/` – helpers (no framework-wide orchestration)

- Strings and safety: `safestring.py` (`SafeString`, `SafeData`, `mark_safe` — idempotent, works as decorator on callables; `+` of safe + unsafe is unsafe); `html.py` (`escape` returns `SafeString` and escapes `& < > " '`; `conditional_escape`, `format_html`, `format_html_join`, `strip_tags`, `linebreaks`, `urlize`, `json_script`, `escapejs`, `smart_urlquote`); `text.py` (`slugify`, `capfirst`, `get_valid_filename`, `wrap`, `Truncator`, `get_text_list`, `camel_case_to_spaces`, `normalize_newlines`, `compress_string`, `format_lazy`); `encoding.py` (`force_str`, `force_bytes`, `smart_str`, `iri_to_uri`, `uri_to_iri`, `filepath_to_uri`, `DjangoUnicodeDecodeError`); `http.py` (`urlencode`, `urlsafe_base64_*`, `http_date`, `parse_http_date`, `url_has_allowed_host_and_scheme`, `is_same_domain`, `parse_etags`, `quote_etag`); `ipv6.py`; `regex_helper.py`; `jslex.py`; `lorem_ipsum.py`; `termcolors.py`; `baseconv.py`.
- Functional: `functional.py` (`cached_property`, `lazy`, `lazystr`, `keep_lazy`, `keep_lazy_text`, `SimpleLazyObject`/`LazyObject`, `classproperty`); `decorators.py` (`method_decorator`, `decorator_from_middleware`); `deprecation.py` (`RemovedInDjango50Warning`, `RemovedInDjango51Warning`, `MiddlewareMixin`, `warn_about_renamed_method`); `deconstruct.py` (`@deconstructible`); `inspect.py`; `itercompat.py`; `hashable.py` (`make_hashable`); `module_loading.py` (`import_string`, `import_module`, `autodiscover_modules`, `module_has_submodule`); `asyncio.py` (`async_unsafe`, raising `SynchronousOnlyOperation` in a running event loop unless `DJANGO_ALLOW_ASYNC_UNSAFE`); `connection.py` (`BaseConnectionHandler`, thread/asgiref-local connection registry used by caches, DB, template engines are separate); `topological_sort.py`; `tree.py` (`Node`, used by `Q`/`WhereNode`); `version.py` (`get_version`, `get_complete_version`).
- Data structures: `datastructures.py` (`MultiValueDict` — `__getitem__` returns last value, `getlist`, raises `MultiValueDictKeyError`; `OrderedSet`, `CaseInsensitiveMapping`, `ImmutableList`, `DictWrapper`, `FileProxyMixin`).
- Dates/time/numbers: `timezone.py` (`now`, `localtime`, `make_aware`, `make_naive`, `override`, `get_current_timezone`, `is_aware`; `now()` is aware iff `USE_TZ`); `dateformat.py` (`format`, `time_format`, `DateFormat`, `TimeFormat` for template `date` filter chars); `dateparse.py` (`parse_date/time/datetime/duration`; return `None` on no match, `ValueError` on well-formatted invalid); `dates.py` (month/weekday names); `datetime_safe.py`; `duration.py`; `timesince.py` (`timesince`, `timeuntil`); `numberformat.py` (`format`); `formats.py` (`get_format`, `date_format`, `number_format`, `localize`, `localize_input`, `sanitize_separators`; locale format modules cached).
- Crypto: `crypto.py` (`salted_hmac`, `constant_time_compare`, `get_random_string`, `pbkdf2`; uses `settings.SECRET_KEY`).
- Caching/HTTP: `cache.py` (`patch_cache_control`, `patch_vary_headers`, `get_cache_key`, `learn_cache_key`, `get_max_age`); `feedgenerator.py` (RSS/Atom); `xmlutils.py`; `archive.py` (`extract`, rejects path traversal); `_os.py` (`safe_join`: raises `SuspiciousFileOperation` if result escapes base; `to_path`); `log.py` (logging configuration, `AdminEmailHandler`, `ServerFormatter`, `log_response`).
- `autoreload.py`: `run_with_reloader`, `StatReloader`, `WatchmanReloader`, `autoreload_started`/`file_changed` signals, `restart_with_reloader`; used by `runserver` and `template/autoreload.py`.
- `translation/`: `__init__.py` public API (`gettext`, `gettext_lazy`, `ngettext`, `pgettext`, `activate`, `deactivate`, `override`, `get_language`, `get_language_from_request`, `to_locale`, `check_for_language`), delegating via `Trans` to `trans_real` when `USE_I18N` else `trans_null`; `template.py` compiles `{% trans %}`/`{% blocktranslate %}` bits; `reloader.py` watches `.mo` files.

### Invariants
- `escape`, `mark_safe` results are `SafeString`; concatenation of unsafe onto safe loses safety. Lazy functions evaluate only on use.
- Settings-dependent helpers (`timezone`, `formats`, `crypto`, `translation`) require configured settings (`ImproperlyConfigured` otherwise).
- `django.utils` modules must not import from `django.db`/`django.views`; `django.utils.translation` must stay importable without apps loaded.

## 3. Tests
From the repo root (via `./t`):
- `./t python tests/runtests.py template_tests template_backends template_loader`
- `./t python tests/runtests.py utils_tests i18n`
- Single test: `./t python tests/runtests.py template_tests.syntax_tests.test_if --parallel 1`; `-v 2` for verbose.
Template tests live in `tests/template_tests/` (`syntax_tests/`, `filter_tests/`, `templatetags/`), `tests/template_backends/`, `tests/template_loader/`; util tests in `tests/utils_tests/`. jinja2 tests are skipped if jinja2 is missing.
