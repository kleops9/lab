# Specification: `django/contrib/admin/`

The Django admin: a site object that exposes per-model CRUD views generated from `ModelAdmin` declarations, plus the supporting forms, widgets, filters, templatetags, templates and static assets. Paths below are relative to `django/contrib/admin/`.

## Modules

### Package root
- `__init__.py` – public API re-exports (`register`, `ModelAdmin`, `StackedInline`, `TabularInline`, `HORIZONTAL`, `VERTICAL`, `AdminSite`, `site`, all list filters). `autodiscover()` calls `autodiscover_modules('admin', register_to=site)`. Sets `default_app_config` to `apps.AdminConfig`.
- `apps.py` – `SimpleAdminConfig` (plain app config, no autodiscovery) and `AdminConfig` (its `ready()` calls `autodiscover()`, importing every installed app's `admin` module).
- `decorators.py` – `register(*models, site=None)`: class decorator that calls `site.register(models, admin_class=cls)`. Raises `ValueError` if no models, if `site` is not an `AdminSite`, or if the class is not a `ModelAdmin` subclass.
- `exceptions.py` – `DisallowedModelAdminLookup` and `DisallowedModelAdminToField`, both `SuspiciousOperation` (so they produce HTTP 400).
- `forms.py` – `AdminAuthenticationForm` (rejects non-staff users with `invalid_login`), `AdminPasswordChangeForm`.
- `actions.py` – `delete_selected(modeladmin, request, queryset)`, the built-in site-wide action. `allowed_permissions = ('delete',)`.
- `models.py` – `LogEntry` (user, content_type, object_id, object_repr, action_flag, change_message, `action_time`) and `LogEntryManager.log_action(...)`. Flags: `ADDITION=1`, `CHANGE=2`, `DELETION=3`. `log_action` JSON-encodes a list `change_message` and truncates `object_repr` to 200 chars. `LogEntry.get_change_message()` renders the message (JSON structure or legacy string) in the current language. `migrations/` holds its migrations.
- `tests.py` – `AdminSeleniumTestCase` (a `SeleniumTestCase` + `StaticLiveServerTestCase` with a CSP middleware), used by other test suites.
- `bin/compress.py`, `locale/`, `static/admin/`, `templates/admin/` – JS minification helper, translations, assets and templates.

### `sites.py`
- `AdminSite(name='admin')` – holds `_registry` (model → ModelAdmin instance) and `_actions` (initially `delete_selected`). Key methods:
  - `register(model_or_iterable, admin_class=None, **options)`: defaults to `ModelAdmin`. If `**options` are given, it builds a subclass of `admin_class` with them. It raises `ImproperlyConfigured` for abstract models and `AlreadyRegistered` for duplicates. Swapped-out models are silently skipped.
  - `unregister(...)`: raises `NotRegistered` if the model is absent.
  - `is_registered`, `add_action`, `disable_action`, `get_action`, `actions`.
  - `has_permission(request)`: active and staff.
  - `admin_view(view, cacheable=False)`: wraps a view with the permission check (redirects to login, or to index for logout), `never_cache` unless cacheable, and `csrf_protect` unless the view is `csrf_exempt`.
  - `get_urls()` / `urls`: returns the tuple `(urlpatterns, 'admin', self.name)`. Patterns: index, login, logout, password_change(+done), jsi18n, `r/<ct>/<obj>/` (view_on_site), and `<app>/<model>/` including each `ModelAdmin.urls`, plus an `app_list` pattern.
  - `each_context(request)`, `index`, `app_index`, `login`, `logout`, `password_change(_done)`, `i18n_javascript`.
  - `get_app_list`/`_build_app_dict`: only models where `has_module_permission` is true, sorted by name.
  - Attributes `site_title`, `site_header`, `index_title`, `site_url`, `login_form`, and `*_template` are overridable class attributes. `empty_value_display` is a property.
- `site` is a module-level `DefaultAdminSite` (a `LazyObject`) whose `_setup` instantiates the class named by `apps.get_app_config('admin').default_site` (`SimpleAdminConfig.default_site`, default `'django.contrib.admin.sites.AdminSite'`). Custom sites are normally made by subclassing `AdminSite` and setting that attribute on a custom app config.

### `options.py`
- `BaseModelAdmin` – shared options (`fields`, `fieldsets`, `exclude`, `readonly_fields`, `raw_id_fields`, `autocomplete_fields`, `radio_fields`, `prepopulated_fields`, `formfield_overrides`, `ordering`, ...). Provides `formfield_for_dbfield` (and the `formfield_for_foreignkey`, `formfield_for_manytomany` and `formfield_for_choice_field` variants), the `get_*` hooks (each takes `request`), `lookup_allowed`, `to_field_allowed`, and the `has_{add,change,delete,view}_permission` family, which checks `auth` perms like `app.change_model`. Change permission implies view.
- `ModelAdmin(model, admin_site)` – defines the views and hooks.
  - Views: `changelist_view`, `add_view`, `change_view` (both via `changeform_view`), `delete_view`, `history_view`, `autocomplete_view`. `get_urls()` is built from these.
  - Save and log hooks: `save_model`, `save_formset`, `save_related`, `delete_model`, `delete_queryset`, `log_addition`, `log_change`, `log_deletion`, `message_user`.
  - Response hooks: `response_add`, `response_change`, `response_delete`, `response_action`.
  - Builders: `get_form`, `get_changelist`, `get_changelist_instance`, `get_search_results`, `get_actions`, `get_inline_instances`, `get_deleted_objects`.
  - Actions can be functions or method names. Each is filtered by `allowed_permissions`, which maps to `has_<perm>_permission`.
- `InlineModelAdmin`, `StackedInline`, `TabularInline` – inline editing via `get_formset`, with `get_extra`/`get_min_num`/`get_max_num`. Inline permissions are checked against the target model, and for auto-created m2m through models against the related model.
- `IncorrectLookupParameters`, `get_content_type_for_model`, `HORIZONTAL`/`VERTICAL`.

### `views/`
- `main.py` – `ChangeList` builds the changelist from `request.GET`. It handles filter specs, search (`q`), ordering (`o`), pagination (`p`, `all`) and `list_editable`. Constants: `ALL_VAR`, `ORDER_VAR`, `PAGE_VAR`, `SEARCH_VAR`, `ERROR_FLAG`, `IS_POPUP_VAR`, `TO_FIELD_VAR`. Invalid lookups raise `IncorrectLookupParameters` (the view redirects with `?e=1`). `DisallowedModelAdminLookup` is raised for lookups that `lookup_allowed` rejects. `ChangeListSearchForm` validates the search term.
- `autocomplete.py` – `AutocompleteJsonView(BaseListView)`, 20 per page. It returns `{results: [{id, text}], pagination: {more}}`. It raises 404 if the admin has no `search_fields`, and returns a 403 JSON response without view permission.
- `decorators.py` – `staff_member_required`.

### Others
- `checks.py` – system checks (`admin.E###`/`W###`) via `BaseModelAdminChecks`, `ModelAdminChecks`, `InlineModelAdminChecks`. `check_dependencies` verifies required apps, context processors and middleware. It is run by `AdminSite.check` and by `ModelAdmin.check`.
- `filters.py` – `ListFilter`, `SimpleListFilter` (needs `title`, `parameter_name`, `lookups()`, `queryset()`), `FieldListFilter` with a registry (`FieldListFilter.register(test, cls, take_priority=False)`), and the concrete `Boolean`, `Choices`, `Date`, `AllValues`, `Related`, `RelatedOnly` and `Empty` filters. `ListFilter` constructors raise `ImproperlyConfigured` for a missing title or parameter. `lookup_kwargs` come from `used_parameters`.
- `helpers.py` – template-facing wrappers: `AdminForm`, `Fieldset`, `Fieldline`, `AdminField`, `AdminReadonlyField`, `InlineAdminFormSet`, `InlineAdminForm`, `AdminErrorList`, and `ActionForm` (with `ACTION_CHECKBOX_NAME='_selected_action'`).
- `utils.py` – `quote`/`unquote` (escape `_`/`/`-style chars in pk URLs), `lookup_field`, `label_for_field`, `display_for_field`/`display_for_value`, `get_deleted_objects` with `NestedObjects` (a `Collector`), `flatten_fieldsets`, `lookup_needs_distinct`, `prepare_lookup_value`, `model_ngettext`, `construct_change_message`, `reverse_field_path`, `get_fields_from_path`.
- `widgets.py` – `FilteredSelectMultiple`, `Admin*Widget`s, `ForeignKeyRawIdWidget`, `ManyToManyRawIdWidget`, `RelatedFieldWidgetWrapper` (the add/change/delete icons), `AutocompleteMixin`, `AutocompleteSelect`, `AutocompleteSelectMultiple`.
- `templatetags/` – `admin_list` (changelist rendering: `result_list`, `pagination`, `date_hierarchy`, `search_form`, `admin_actions`), `admin_modify` (`submit_row`, `prepopulated_fields_js`), `admin_urls` (`admin_urlname`, `add_preserved_filters`), `log` (`get_admin_log`), `base.InclusionAdminNode`.

## How the pieces fit
1. At startup `AdminConfig.ready()` runs `autodiscover()`, which imports each app's `admin.py`. That module calls `@admin.register` or `site.register`, filling `site._registry`.
2. The project URLconf includes `admin.site.urls`. `AdminSite.get_urls` mounts every `ModelAdmin.urls`, with each view wrapped by `admin_view`.
3. A request calls a `ModelAdmin` view. The changelist builds a `ChangeList` using the filters and `utils`. Change and add forms use `get_form`/`get_formset`, `helpers` and `widgets`. Templates use `templatetags`. Writes are logged to `LogEntry`.

External callers:
- `django/apps/registry.py` and `django/apps/config.py` reference `django.contrib.admin`.
- `contrib/auth/admin.py`, `contenttypes/admin.py`, `sites/admin.py`, `flatpages/admin.py` and `redirects/admin.py` register their models.
- `contrib/auth/urls.py` references the admin.
- `contrib/admindocs` uses it for views, and `contrib/gis/admin` subclasses `ModelAdmin`.
- Admin templates reverse the `admin:` namespace, and `AdminSite.name` is the URL instance namespace.

## Invariants and edge cases
- Registration is keyed by model class. A model can be registered once per site, and several sites may coexist.
- Every view that returns a response for a missing permission raises `PermissionDenied` (403). Unknown or invalid object ids redirect to the admin index with a message. Non-staff or inactive users are redirected to login.
- Primary keys in URLs are passed through `quote`/`unquote`.
- `to_field` and filter lookups in the query string are validated (`to_field_allowed`, `lookup_allowed`), or a `SuspiciousOperation` is raised.
- Admin requires `django.contrib.auth`, `contenttypes`, `messages` and `sessions`, plus the matching middleware and the `DjangoTemplates` backend (checked in `checks.check_dependencies`).
- `delete_selected` deletes only after a POST with `post` set, and refuses if protected objects exist or permissions are lacking.

## Tests
Tests live in `tests/`: `admin_views`, `admin_changelist`, `admin_checks`, `admin_filters`, `admin_inlines`, `admin_widgets`, `admin_utils`, `admin_ordering`, `admin_registration`, `admin_custom_urls`, `admin_default_site`, `admin_autodiscover`, `admin_scripts`, `admin_docs`, `modeladmin` and `generic_inline_admin`.

```
./t python tests/runtests.py admin_views modeladmin admin_checks
./t python tests/runtests.py admin_views.tests.AdminViewBasicTest.test_basic_add_GET
```
Selenium tests need `--selenium=firefox`.
