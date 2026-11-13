# Spec: `django/contrib/admin/`

The Django admin: a model-driven CRUD UI. Users register models with an `AdminSite`, each paired with a `ModelAdmin`. The site builds URLs, permission checks and views from that registration.

## Layout and modules

All paths are under `django/contrib/admin/`.

- `__init__.py` re-exports the public API (`register`, `ModelAdmin`, `StackedInline`, `TabularInline`, `AdminSite`, `site`, the list filters, `HORIZONTAL`/`VERTICAL`, `ACTION_CHECKBOX_NAME`). It also defines `autodiscover()`, which calls `autodiscover_modules('admin', register_to=site)`. `default_app_config` points at `apps.AdminConfig`.
- `apps.py`: `SimpleAdminConfig` (no autodiscover) and `AdminConfig` (calls `autodiscover()` in `ready()`). Both register the system checks in `checks.py`.
- `sites.py`: `AdminSite`, `DefaultAdminSite` (a `LazyObject`, exposed as `site`), `AlreadyRegistered`, `NotRegistered`.
- `options.py`: `BaseModelAdmin`, `ModelAdmin`, `InlineModelAdmin`, `StackedInline`, `TabularInline`, `IncorrectLookupParameters`, and constants such as `IS_POPUP_VAR`, `TO_FIELD_VAR`, `HORIZONTAL`, `VERTICAL`. It is the largest file (~2,170 lines).
- `decorators.py`: `@register(*models, site=None)`.
- `actions.py`: the built-in `delete_selected` action.
- `checks.py`: system checks. `check_admin_app` and `check_dependencies` cover the whole app. `BaseModelAdminChecks`, `ModelAdminChecks` and `InlineModelAdminChecks` validate admin options and emit `admin.E###` and `admin.W###` ids.
- `filters.py`: `ListFilter`, `SimpleListFilter`, `FieldListFilter`, and the subclasses `RelatedFieldListFilter`, `RelatedOnlyFieldListFilter`, `BooleanFieldListFilter`, `ChoicesFieldListFilter`, `DateFieldListFilter`, `AllValuesFieldListFilter`. `FieldListFilter.register(test, list_filter_class, take_priority=False)` keeps the registry that `create()` consults.
- `helpers.py`: form-rendering wrappers used by templates: `AdminForm`, `Fieldset`, `Fieldline`, `AdminField`, `AdminReadonlyField`, `InlineAdminFormSet`, `InlineAdminForm`, `InlineFieldset`, `AdminErrorList`, `ActionForm`, and `ACTION_CHECKBOX_NAME`.
- `utils.py`: helpers for lookups, labels and display.
  - Quoting: `quote` / `unquote` escape special characters in pks used in URLs.
  - Fields and labels: `lookup_field`, `label_for_field`, `display_for_field`, `display_for_value`.
  - Filtering: `lookup_needs_distinct`, `prepare_lookup_value`, `get_fields_from_path`, `reverse_field_path`.
  - Deletion: `get_deleted_objects` and `NestedObjects`, a `Collector` subclass used by the delete confirmation page.
  - Logging: `construct_change_message`.
  - Formatting: `model_format_dict`, `model_ngettext`.
- `models.py`: `LogEntry` (table `django_admin_log`) and `LogEntryManager.log_action()`. Constants: `ADDITION`, `CHANGE`, `DELETION`. `change_message` is a JSON list of `added`/`changed`/`deleted` entries; `get_change_message()` renders it, and legacy plain-text messages are returned as is.
- `migrations/`: three migrations for `LogEntry`.
- `widgets.py`: admin widgets.
  - Date, time and file widgets: `AdminDateWidget`, `AdminTimeWidget`, `AdminSplitDateTime`, `AdminFileWidget`.
  - Text-like widgets: `AdminTextareaWidget`, `AdminTextInputWidget`, `AdminEmailInputWidget`, `AdminURLFieldWidget`, `AdminIntegerFieldWidget`, `AdminBigIntegerFieldWidget`, `AdminUUIDInputWidget`.
  - Selection widgets: `FilteredSelectMultiple`, `AdminRadioSelect`.
  - Related-object widgets: `ForeignKeyRawIdWidget`, `ManyToManyRawIdWidget`, `RelatedFieldWidgetWrapper` (the add/change/delete popup links).
  - Autocomplete widgets: `AutocompleteMixin`, `AutocompleteSelect`, `AutocompleteSelectMultiple`.
- `forms.py`: `AdminAuthenticationForm` (rejects non-staff users) and `AdminPasswordChangeForm`.
- `exceptions.py`: `DisallowedModelAdminLookup`, `DisallowedModelAdminToField`. Both subclass `SuspiciousOperation`, so they produce a 400.
- `views/main.py`: `ChangeList`, plus the query-string constants `ALL_VAR` (`all`), `ORDER_VAR` (`o`), `PAGE_VAR` (`p`), `SEARCH_VAR` (`q`), `ERROR_FLAG` (`e`).
- `views/autocomplete.py`: `AutocompleteJsonView`.
- `views/decorators.py`: `staff_member_required`.
- `templatetags/`: `admin_list` (changelist result rendering, pagination, filters, date hierarchy), `admin_modify` (submit row, inline rows), `admin_urls`, `log` (`{% get_admin_log %}`), and `base` (the `InclusionAdminNode` helper).
- `templates/admin/`, `static/admin/`, `locale/` and `bin/` hold the HTML, JS/CSS, translations and the compress script. `tests.py` holds `AdminSeleniumTestCase` for Selenium tests in other apps.

## How the pieces fit

1. `admin.site.register(Model, MyAdmin, **options)` stores `MyAdmin(model, site)` in `site._registry`. Extra `**options` build a dynamic subclass of the admin class.
2. A project's URLconf includes `admin.site.urls`, which is `(get_urls(), 'admin', site.name)`. `AdminSite.get_urls()` adds the site-wide views: `index`, `login`, `logout`, `password_change`, `jsi18n`, `view_on_site`, and `app_list`. For each registered model it mounts `<app_label>/<model_name>/` using `ModelAdmin.urls`.
3. `ModelAdmin.get_urls()` provides the views `changelist`, `add`, `history`, `delete`, `change` and an `<id>/` redirect to `change`. It also provides the `autocomplete` view on the site's `autocomplete/` path, via `AutocompleteJsonView.as_view(model_admin=...)`. Every view is wrapped with `AdminSite.admin_view()`.
4. `changelist_view` builds a `ChangeList`. It parses GET parameters, builds the filters through `ListFilter`s, applies search (`get_search_results`), ordering, pagination and `list_editable`. Templatetags in `admin_list` render the result.
5. `changeform_view` builds the form with `get_form`, plus the inline formsets from `get_inline_instances`. It saves with `save_model`, `save_related` and `log_*`, then responds with `response_add` / `response_change`. The inline classes' `has_*_permission` methods are consulted per inline.
6. `checks.py` runs at `manage.py check` / startup. Each `ModelAdmin` is validated through its `checks_class`.

**Callers outside these directories:**
- `django.apps` (`registry.py`, `config.py`) references admin's autodiscover.
- `contrib/auth/admin.py` (`UserAdmin`), `contenttypes`, `sites`, `flatpages`, `redirects`, `gis/admin` and `admindocs` subclass or use admin classes.
- `contrib/auth/urls.py` and `admindocs` reuse admin helpers.
- Projects use `admin.site.urls`.
- Custom `AdminSite` subclasses are used in tests.

## Behaviour callers rely on

- **Registration:**
  - `register` raises `ImproperlyConfigured` for abstract models and `AlreadyRegistered` for duplicates.
  - Swapped-out models are silently skipped.
  - `unregister` raises `NotRegistered` for unknown models.
  - `disable_action` raises `KeyError` for unknown names. `delete_selected` is registered globally by default.
- **Site permission:** `AdminSite.has_permission` is `is_active and is_staff`. A failed `admin_view` check redirects to the login page, or to the index if the request was for logout. Non-cacheable views are wrapped in `never_cache`.
- **Model permissions:**
  - `has_{add,change,delete,view}_permission` check the Django permission codenames. `has_view_or_change_permission` combines view and change, and `has_module_permission` is true if any of add/change/delete/view is held.
  - Inline permissions are further restricted by the parent object, and for auto-created m2m through models they require change permission on the parent.
  - Views raise `PermissionDenied` (403) on failure.
- **Lookups:**
  - `lookup_allowed` and `to_field_allowed` guard `GET` filter parameters and `_to_field`. Violations raise `DisallowedModelAdminLookup` or `DisallowedModelAdminToField`, which return 400.
  - `ChangeList` ignores `IGNORED_PARAMS` (`all`, `o`, `ot`, `q`, `_popup`, `_to_field`) when computing filter lookups. Invalid filter values raise `IncorrectLookupParameters`, and `changelist_view` handles it with a redirect to `?e=1`.
  - Pagination failures redirect or raise a 404, depending on the case.
- **Change form:**
  - `changeform_view` runs inside `transaction.atomic` on the write database.
  - A missing object redirects to the admin index with a message, not a 404.
  - `_saveasnew` turns a POST into an add.
  - Popup mode (`_popup`) changes the responses to JS snippets.
  - The `ModelAdmin` option `readonly_fields` and `fieldsets` are validated by checks.
  - Default `list_per_page` is 100 and `list_max_show_all` is 200. `empty_value_display` is `'-'` by default.
- **Delete:** `delete_view` uses `get_deleted_objects`, which returns the nested list, model counts, a set of perms_needed and the protected objects. The delete is blocked if there are protected objects or if the user lacks permission on related objects.
- **Actions:** `response_action` handles POSTs where the `action` and `_selected_action` fields are present. The action's `allowed_permissions` are checked. Actions return an `HttpResponse` or `None`. `delete_selected` needs `delete` permission.
- **Autocomplete:** `AutocompleteJsonView` returns 404 if the admin has no `search_fields`, 403 JSON if the user lacks view permission, and otherwise `{results: [{id, text}], pagination: {more}}`, paginated by 20.
- **LogEntry:** `log_addition`, `log_change` and `log_deletion` write via `LogEntry.objects.log_action`. `object_repr` is truncated to 200 characters. `get_edited_object()` and `get_admin_url()` may return `None`.
- **Quoting:** `quote()` and `unquote()` are inverses and escape characters such as `/`, `:` and `_` in primary keys.
- **Invariants:**
  - The `ModelAdmin` registry is per site, so a model may be registered on multiple `AdminSite`s.
  - `admin.E###` check ids are tested by `tests/admin_checks`, so changing a message or id breaks them.
  - Admin imports avoid models at module level, because the package is imported early. Imports such as `contenttypes` and `auth` views are done inside functions.

## Tests

Tests are in the repo `tests/` directory: `admin_*` (`admin_views`, `admin_changelist`, `admin_checks`, `admin_filters`, `admin_inlines`, `admin_widgets`, `admin_utils`, `admin_ordering`, `admin_registration`, `admin_custom_urls`, `admin_default_site`, `admin_autodiscover`, `admin_docs`, `admin_scripts`), as well as `modeladmin` and `generic_inline_admin`.

Run them with the Django runner:

```
./t python tests/runtests.py admin_views modeladmin
./t python tests/runtests.py admin_changelist.tests.ChangeListTests.test_name
```

Selenium tests are skipped unless `--selenium=<browser>` is given. Add `--parallel=1` to debug.
