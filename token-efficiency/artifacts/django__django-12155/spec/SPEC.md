# Spec: `django/contrib/admindocs/`

Admin documentation generator: staff-only pages under a user-chosen URL prefix (conventionally `admin/doc/`) that document template tags/filters, views, models, and templates, using docstrings rendered from reStructuredText (docutils), plus an `X-View` middleware.

## Layout

| Path | Purpose |
|---|---|
| `__init__.py` | Sets `default_app_config = '...apps.AdminDocsConfig'`. |
| `apps.py` | `AdminDocsConfig` (`name='django.contrib.admindocs'`, verbose name "Administrative Documentation"). |
| `urls.py` | `urlpatterns` for all doc pages (include it; see below). |
| `views.py` | Class-based views and helper functions. |
| `utils.py` | Docstring parsing, reST rendering, docutils roles, URL-regex simplification. |
| `middleware.py` | `XViewMiddleware`. |
| `templates/admin_doc/*.html` | One template per view: `index`, `bookmarklets`, `template_tag_index`, `template_filter_index`, `view_index`, `view_detail`, `model_index`, `model_detail`, `template_detail`, `missing_docutils`. |
| `locale/` | Translations only (`.po`/`.mo`); not hand-edited code. |

## urls.py

Intended use: `path('admin/doc/', include('django.contrib.admindocs.urls'))`, placed before `admin/`. URL names (all `django-admindocs-*`):

- `docroot` (`''`, `BaseAdminDocsView` with `template_name='admin_doc/index.html'`)
- `bookmarklets`, `tags`, `filters`, `views-index`
- `views-detail` (`views/<view>/`, `<view>` is a dotted path string)
- `models-index`
- `models-detail` (regex `^models/(?P<app_label>[^\.]+)\.(?P<model_name>[^/]+)/$`)
- `templates` (`templates/<path:template>/`)

The name `django-admindocs-docroot` is relied on from outside: `utils.parse_rst` reverses it for `link_base`, and `django/contrib/admin/templates/admin/base.html` and `registration/password_change_*.html` use `{% url 'django-admindocs-docroot' as docsroot %}` to show a "Documentation" link only when admindocs is routed.

## views.py

`MODEL_METHODS_EXCLUDE = ('_', 'add_', 'delete', 'save', 'set_')`: model attribute names starting with any of these are not documented.

`BaseAdminDocsView(TemplateView)`
- `dispatch` is wrapped with `staff_member_required` (non-staff are redirected to admin login).
- If `utils.docutils_is_available` is False, renders `admin_doc/missing_docutils.html` with `admin.site.each_context(request)` instead of the real view (for every subclass, any method).
- `get_context_data` merges `admin.site.each_context(request)` into the context. Subclasses call `super().get_context_data(**{**kwargs, ...})`.

Subclasses and the context keys they add:
- `BookmarkletsView`: static template only.
- `TemplateTagIndexView` → `tags`; `TemplateFilterIndexView` → `filters`. Each is a list of dicts `name, title, body, meta, library`. Built from `Engine.get_default()`: builtins first (module name `''`), then app libraries; `library` is the last dotted component of the module name, then `engine.template_libraries` sorted by name. Docstrings go through `parse_docstring` then `parse_rst` (context `'tag'`/`'filter'`). If `Engine.get_default()` raises `ImproperlyConfigured` (non-trivial TEMPLATES), the list is empty (no error).
- `ViewIndexView` → `views`: dicts `full_name, url, url_name, namespace, name`. Walks `settings.ROOT_URLCONF` via `extract_views_from_urlpatterns`; `url` is passed through `simplify_regex`.
- `ViewDetailView` → `name, summary, body, meta`. `_get_view_func(view)` returns the callable only if `get_resolver(get_urlconf())._is_callback(view)`; otherwise returns None → `Http404`. Handles `module.Class.method` dotted paths by retrying the import with the last module component as a class.
- `ModelIndexView` → `models` (list of `Options` for all `apps.get_models()`).
- `ModelDetailView` → `name` (`app_label.ObjectName`), `summary`, `description`, `fields`, `methods`. Unknown app label or model → `Http404` with a translated message. Fields: every `opts.fields` entry (ForeignKey shows the target model name and a reST link; other fields use `get_readable_field_data_type`), then `<m2m>.all`/`.count` for many-to-many, then properties and zero-argument methods from `model.__dict__` (only plain functions and properties, minus excluded prefixes; those with `*args`/`**kwargs` or arguments go into `methods` with an `arguments` string built with `repr` of defaults), then `<accessor>.all`/`.count` for `opts.related_objects`. Each entry has `name, data_type, verbose` (+ `help_text` for real fields).
- `TemplateDetailView` → `name`, `templates`: for each directory in the default engine's `dirs`, dict `file, exists, contents, order`; contents are `''` when missing. Does not consult template loaders. Empty list on `ImproperlyConfigured`. The template path comes straight from the URL (`<path:template>`) and is joined to each directory with no sanitising in this code, so treat changes here as security-sensitive. (`tests/admin_docs/evilfile.txt` is used to check that reST `raw`/`include` directives are disabled, not path traversal.)

Module-level helpers:
- `get_return_data_type(func_name)`: `'List'` for `get_*_list`, `'Integer'` for `get_*_count`, else `''`.
- `get_readable_field_data_type(field)`: `field.description % field.__dict__`.
- `extract_views_from_urlpatterns(urlpatterns, base='', namespace=None)` → list of `(callback, full_regex_string, namespace_list_or_None, name)`. Recurses into resolvers (skipping those whose `url_patterns` raise `ImportError`), skips patterns raising `ViewDoesNotExist`, raises `TypeError` for objects that are neither resolver nor pattern. (Docstring says two-tuple; it is four.)
- `simplify_regex(pattern)`: replaces named groups with `<name>`, unnamed groups with `<var>`, strips `^`, `$`, `?`, and ensures a leading `/`.

## utils.py

- `docutils_is_available`: False if `docutils` import fails. When True, registers docutils roles at import time (global side effect): `cmsreference` (default role, uses `default_reference_context`) and `model`, `view`, `template`, `filter`, `tag` from `ROLES` URL templates; link target is `link_base + path + lowercased text`.
- `get_view_name(view_func)` → `module + '.' + __qualname__` (falls back to class name). Also used by `middleware.py` and `views.py`.
- `trim_docstring(docstring)`: PEP 257 indentation trimming; returns `''` for empty/whitespace/None.
- `parse_docstring(docstring)` → `(title, body, metadata)`. Splits on blank lines; first paragraph is title; if the last paragraph parses as RFC-822 headers (`HeaderParser`) with at least one header it becomes `metadata` (dict) and is removed from body; otherwise body is all remaining paragraphs. Single paragraph → empty body/metadata. Never raises for a `None` docstring (title `''`).
- `parse_rst(text, default_reference_context, thing_being_parsed=None)` → `mark_safe` HTML fragment. Requires docutils. `raw` and file insertion are disabled; initial header level 3; text is wrapped in `default-role:: cmsreference`. Calls `reverse('django-admindocs-docroot')`, so it raises `NoReverseMatch` if admindocs URLs are not installed. Callers pass falsy text through unrendered (`title and parse_rst(...)`).
- `replace_named_groups(pattern)` / `replace_unnamed_groups(pattern)`: balance-aware (nested and backslash-escaped parentheses) group replacement; used by `simplify_regex`. Named groups must be replaced first.

## middleware.py

`XViewMiddleware.process_view`: asserts `request.user` exists (AuthenticationMiddleware is required, else `AssertionError`). For `HEAD` requests where `REMOTE_ADDR` is in `settings.INTERNAL_IPS` or the user is active staff, short-circuits with an empty `HttpResponse` carrying `X-View: <module.qualname>`. Otherwise returns None (normal processing). The admin bookmarklets rely on this.

## Callers

Inside: `urls.py` → `views.py` → `utils.py`; `middleware.py` → `utils.get_view_name`. Outside: the project's urlconf (`include`), `MIDDLEWARE`/`INSTALLED_APPS` settings, admin templates (docroot link), docs at `docs/ref/contrib/admin/admindocs.txt`. Uses `django.contrib.admin` (`staff_member_required`, `admin.site.each_context`), `django.template.engine.Engine`, `django.utils.inspect`.

## Tests

Tests live in `tests/admin_docs/` (`tests.py`, `test_views.py`, `test_middleware.py`, with `urls.py`, `namespace_urls.py`, `views.py`, `models.py` as fixtures). Run:

```
./t python tests/runtests.py admin_docs
./t python tests/runtests.py admin_docs.test_views.AdminDocViewTests
```

Many view tests need docutils installed; they are skipped (`@unittest.skipUnless(utils.docutils_is_available, ...)`) otherwise.
