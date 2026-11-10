# Spec: `django/contrib/admin/`

The Django admin: a model-driven CRUD site. Everything below is under `django/contrib/admin/`.

## Modules

- `__init__.py` – re-exports the public API (`ModelAdmin`, `StackedInline`, `TabularInline`, `AdminSite`, `site`, list filters, `register`, `autodiscover`, `action`-related names). `autodiscover()` calls `autodiscover_modules('admin', register_to=site)`. `default_app_config = 'django.contrib.admin.apps.AdminConfig'`.
- `apps.py` – `SimpleAdminConfig` (no discovery; `default_site = 'django.contrib.admin.sites.AdminSite'`) and `AdminConfig` (its `ready()` also runs `autodiscover()`). `ready()` registers `check_dependencies` and `check_admin_app` under `Tags.admin`.
- `sites.py` – `AdminSite`, `DefaultAdminSite` (lazy proxy; `django.contrib.admin.site` is an instance, built from `apps.get_app_config('admin').default_site`), `AlreadyRegistered`, `NotRegistered`.
- `options.py` – `BaseModelAdmin`, `ModelAdmin`, `InlineModelAdmin`, `StackedInline`, `TabularInline`, `IncorrectLookupParameters`, helpers `get_content_type_for_model`, `get_ul_class`.
- `decorators.py` – `@register(*models, site=None)`: registers the decorated ModelAdmin class.
- `actions.py` – `delete_selected(modeladmin, request, queryset)`, the built-in bulk action (confirmation page, then deletes; checks delete permission on every collected object).
- `filters.py` – list filters: `ListFilter` → `SimpleListFilter` (user-defined, needs `title`, `parameter_name`, `lookups()`, `queryset()`) and `FieldListFilter` (registry via `FieldListFilter.register(test, list_filter_class, take_priority=False)`; subclasses `RelatedFieldListFilter`, `RelatedOnlyFieldListFilter`, `BooleanFieldListFilter`, `ChoicesFieldListFilter`, `DateFieldListFilter`, `AllValuesFieldListFilter`).
- `views/main.py` – `ChangeList`: builds the changelist queryset from `request.GET` (filters, search `q`, ordering `o`, page `p`, `_changelist_filters`), pagination, and `url_for_result`. Raises `IncorrectLookupParameters` on bad lookups; `SuspiciousOperation`‑derived errors propagate. Always appends a deterministic ordering (pk fallback / unique constraints).
- `views/autocomplete.py` – `AutocompleteJsonView`: JSON `{results:[{id,text}], pagination:{more}}` for `autocomplete_fields`. 404 if the ModelAdmin has no `search_fields`; 403 JSON if the user lacks view/change permission on the related model (`has_perm`).
- `views/decorators.py` – `staff_member_required`.
- `helpers.py` – template-side wrappers: `AdminForm`, `Fieldset`, `Fieldline`, `AdminField`, `AdminReadonlyField`, `InlineAdminFormSet`, `InlineAdminForm`, `InlineFieldset`, `AdminErrorList`, `ActionForm` (action select + `select_across`), `ACTION_CHECKBOX_NAME`.
- `utils.py` – `quote`/`unquote` (escape `_`-prefixed chars in pks for URLs; round-trip), `lookup_needs_distinct`, `prepare_lookup_value`, `flatten(_fieldsets)`, `get_deleted_objects`/`NestedObjects` (delete collector listing related objects, protected objects, perms needed), `lookup_field`, `label_for_field`, `help_text_for_field`, `display_for_field/value`, `get_fields_from_path`, `reverse_field_path`, `get_model_from_relation`, `model_format_dict`, `model_ngettext`, `construct_change_message` (JSON list for `LogEntry.change_message`).
- `models.py` – `LogEntry` (table `django_admin_log`; `ADDITION/CHANGE/DELETION`; `get_change_message()` renders the JSON, falling back to raw text) and `LogEntryManager.log_action(...)`. Migrations 0001–0003 in `migrations/`.
- `widgets.py` – admin widgets: date/time/split, `FilteredSelectMultiple`, `ForeignKeyRawIdWidget`, `ManyToManyRawIdWidget`, `RelatedFieldWidgetWrapper` (add/change/delete popup links), `AutocompleteSelect(Multiple)`/`AutocompleteMixin`, text/URL/integer/UUID widgets, `url_params_from_lookup_dict`.
- `forms.py` – `AdminAuthenticationForm` (rejects non-staff with `invalid_login`), `AdminPasswordChangeForm`.
- `checks.py` – system checks: `check_dependencies` (admin.E401–E404: contenttypes, auth, messages, template context processors/middleware), `check_admin_app` (runs `site.check()`), and `BaseModelAdminChecks`/`ModelAdminChecks`/`InlineModelAdminChecks` (error ids `admin.E1xx`–`E3xx`; each `_check_*` returns a list of `checks.Error`). Validates every ModelAdmin option when registered.
- `exceptions.py` – `DisallowedModelAdminLookup`, `DisallowedModelAdminToField` (both `SuspiciousOperation` → 400).
- `templatetags/` – `admin_list` (changelist rendering, pagination, `result_list`, `date_hierarchy`, `search_form`, `admin_actions`), `admin_modify` (submit row, inline fieldset rendering), `admin_urls` (`admin_urlname`, `add_preserved_filters`), `log` (`get_admin_log`), `base` (`InclusionAdminNode`).
- `templates/`, `static/`, `locale/`, `bin/compress.py` – assets, no Python logic.
- `tests.py` – `AdminSeleniumTestCase`, `CSPMiddleware` (helper for other tests' Selenium cases, not a test module).

## How it fits together

1. `INSTALLED_APPS` includes `django.contrib.admin` → `AdminConfig.ready()` → `autodiscover()` imports each app's `admin` module, which calls `site.register(Model, ModelAdmin)` or uses `@register`.
2. `AdminSite.register(model_or_iterable, admin_class=None, **options)`: abstract models raise `ImproperlyConfigured`; already-registered raises `AlreadyRegistered`; with `options`, a subclass of `admin_class` is created; swapped-out models are silently skipped; the ModelAdmin is instantiated as `admin_class(model, site)`. Validation happens only in system checks (`AdminSite.check`), not at registration. `unregister` raises `NotRegistered`. `_registry` maps model → ModelAdmin instance.
3. Project `urls.py` includes `admin.site.urls` (→ `(get_urls(), 'admin', self.name)`). `AdminSite.get_urls()` wraps views with `admin_view` (permission via `has_permission` = active and staff; non-permitted → redirect to login, logout redirects to index; `never_cache` unless `cacheable`; `csrf_protect` unless view is `csrf_exempt`), adds index, login, logout, password_change(_done), jsi18n, `r/<ct>/<id>/` (contenttypes shortcut), `<app_label>/` app_index, and for each registered model `<app>/<model>/` including `ModelAdmin.get_urls()`.
4. `ModelAdmin.get_urls()` provides `changelist`, `add`, `history`, `delete`, `change` (and `autocomplete`), named `admin:<app>_<model>_<action>`. Views: `changelist_view`, `add_view`, `change_view` (both via `changeform_view`, atomic transaction), `delete_view`, `history_view`, `autocomplete_view`. They use `ChangeList`, helpers, `utils`, widgets (via `formfield_for_dbfield`), and `LogEntry` (`log_addition/change/deletion`).
5. Inlines: `get_inline_instances` filters out inlines where the user has none of add/change/delete/view permission; `get_formsets_with_inlines`, `InlineModelAdmin.get_formset` builds inline formsets.

External users: `django/contrib/auth/admin.py`, `sites/admin.py`, `flatpages/admin.py`, `redirects/admin.py`, `contenttypes/admin.py` (generic inlines), `gis/admin` (subclasses `ModelAdmin`), `admindocs` (uses `admin.site`/`admin_view`), `django/apps` (default_app_config handling), and `django/contrib/auth/urls.py` references.

## Behaviour callers rely on

- Permissions: `BaseModelAdmin.has_{add,change,delete}_permission` check `<app>.<action>_<model>` via `request.user.has_perm`. `has_view_permission` is true for view **or** change perm. `has_view_or_change_permission` and `has_module_permission` (any perm on the app) exist. `obj` is not examined by default; override to get per-object rules. `obj=None` means "any object".
- `InlineModelAdmin` overrides: for auto-created (m2m through) models, `has_add/change/delete_permission` all return `has_view_permission`, which checks view/change on the *other* related model. So a user with only view permission on the related model is treated as able to add/change/delete through-rows (note when changing permission logic). Otherwise they defer to the base class (add takes an extra `obj` argument). `InlineModelAdmin.get_queryset` returns `.none()` without view-or-change permission.
- `ModelAdmin.get_queryset` uses `_default_manager` ordered by `get_ordering`. `get_search_results(request, qs, term)` returns `(qs, may_have_duplicates)`.
- `changelist_view` with no view/change permission raises `PermissionDenied`; invalid filter params redirect to `?e=1`; unknown model/object ids redirect to admin index with a message; add/change POST without permission raises `PermissionDenied`; `to_field` not allowed raises `DisallowedModelAdminToField`.
- Actions: `AdminSite.add_action`/`disable_action`; `ModelAdmin.actions`, `get_actions` (adds `delete_selected` if delete permission, honours `allowed_permissions`), `action_form`, `actions_on_top/bottom`, `actions_selection_counter`.
- `AdminSite.each_context` supplies `site_title`, `site_header`, `site_url` (uses `SCRIPT_NAME` if `site_url` is `'/'`), `has_permission`, `available_apps`, `is_popup=False`. Class attributes `site_title`, `site_header`, `index_title`, `login_form`, `index_template` etc. are customisation points; `empty_value_display` default `'-'`.
- `quote(unquote(s)) == s`. `LogEntry.object_id` is text; `get_edited_object()` returns `content_type.get_object_for_this_type(pk=object_id)`; `get_admin_url()` returns `None` if no content type.
- Registering a model twice, or a non-model, fails loudly at import/registration time; misconfigured options show up as system-check errors, not runtime errors, so keep `checks.py` in sync with any new `ModelAdmin` option.

## Tests

Tests live outside this package in `tests/`: `admin_views`, `admin_changelist`, `admin_checks`, `admin_filters`, `admin_inlines`, `admin_utils`, `admin_widgets`, `admin_registration`, `admin_ordering`, `admin_custom_urls`, `admin_default_site`, `admin_autodiscover`, `admin_docs`, `admin_scripts`, `modeladmin`, `generic_inline_admin`. Run, e.g.:

```
./t python tests/runtests.py admin_views admin_inlines modeladmin
./t python tests/runtests.py admin_views.tests.AdminViewPermissionsTest
```

Selenium tests are skipped unless `--selenium=firefox` (or similar) is passed.
