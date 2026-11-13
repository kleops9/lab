# Spec: `django/db/models/` and `django/contrib/admin/` (Django 3.1 alpha)

## 1. `django/db/models/` — the ORM

Public names are re-exported from `django/db/models/__init__.py` (fields, expressions, aggregates, `Q`, `F`, `Manager`, `QuerySet`, `Model`, `on_delete` handlers, indexes, constraints, enums, signals).

| Path | Purpose / main names |
|---|---|
| `base.py` | `Model` (metaclass `ModelBase`): construction, `save()`/`save_base()`/`_save_table()`, `delete()`, `refresh_from_db()`, `full_clean()`/`clean_fields()`/`validate_unique()`, `check()`, `DEFERRED`, `subclass_exception`. `ModelBase` builds `_meta`, `DoesNotExist`/`MultipleObjectsReturned`, handles abstract/proxy/multi-table inheritance, registers the model in the app registry. |
| `options.py` | `Options` (`Model._meta`): fields/relations introspection (`get_fields`, `get_field`, `concrete_fields`, `pk`, `parents`, `related_objects`, `label`, `db_table`, `ordering`, `indexes`, `constraints`, etc.); many properties are `cached_property` and are expired via `_expire_cache`. `normalize_together`, `make_immutable_fields_list`. |
| `fields/__init__.py` | `Field` base and all concrete field types (`CharField`, `IntegerField`, `DateTimeField`, `AutoField`, …) and `NOT_PROVIDED`. A field has `get_prep_value`, `get_db_prep_value`, `to_python`, `validate`, `formfield`, `deconstruct`, `contribute_to_class`. |
| `fields/related.py` | `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, `create_many_to_many_intermediary_model`, lazy relation resolution (`lazy_related_operation`). |
| `fields/related_descriptors.py` | Attribute descriptors for relations (forward/reverse many-to-one, one-to-one, M2M managers via `create_*_manager`). |
| `fields/reverse_related.py` | `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel` (reverse side, holds `on_delete`, `related_name`, `limit_choices_to`). |
| `fields/related_lookups.py`, `files.py`, `mixins.py`, `proxy.py` | Related lookups (`RelatedIn`, …), `FileField`/`ImageField`, field mixins, `OrderWrt`. |
| `query.py` | `QuerySet` (lazy, chainable, cached; `filter/exclude/annotate/aggregate/order_by/select_related/prefetch_related/only/defer/values/values_list/bulk_create/bulk_update/update/delete/get/get_or_create/update_or_create/in_bulk/iterator/…`), `RawQuerySet`, `Prefetch`, `prefetch_related_objects`, iterable classes (`ModelIterable`, …), `EmptyQuerySet`. Internals: `_raw_delete(using)` runs a DELETE without loading objects. |
| `manager.py` | `BaseManager`, `Manager`, `ManagerDescriptor`, `EmptyManager`. Manager methods are copied from `QuerySet` (`from_queryset`). `_base_manager` (unfiltered, used for related access and deletion) vs `_default_manager`. |
| `sql/query.py` | `Query` (SQL-building state: where tree, joins, annotations, select, ordering, `resolve_lookup_value`, `build_filter`, `setup_joins`, `add_q`, `combine`), `RawQuery`, `JoinPromoter`. |
| `sql/compiler.py` | `SQLCompiler`, `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`; turn `Query` into SQL + params and execute it. Obtained via `connection.ops.compiler()`. |
| `sql/subqueries.py` | `DeleteQuery` (`delete_batch`), `UpdateQuery` (`update_batch`), `InsertQuery`, `AggregateQuery`. |
| `sql/where.py`, `datastructures.py`, `constants.py` | `WhereNode`, `Join`, `BaseTable`, `Empty`, `EmptyResultSet`/`FullResultSet` signalling, constants such as `GET_ITERATOR_CHUNK_SIZE`, `LOOKUP_SEP` (`__`). |
| `expressions.py` | `Expression`, `F`, `Value`, `Func`, `Case/When`, `Subquery`, `Exists`, `OuterRef`, `OrderBy`, `Window`, `RawSQL`, `Col`, `Combinable`. |
| `lookups.py` | `Lookup`, `Transform`, `BuiltinLookup`, `Exact`, `In`, `Contains`, `Range`, `IsNull`, etc.; registered on fields via `RegisterLookupMixin` (in `query_utils.py`). |
| `query_utils.py` | `Q`, `DeferredAttribute`, `RegisterLookupMixin`, `FilteredRelation`, `select_related_descend`, `check_rel_lookup_compatibility`. |
| `aggregates.py`, `functions/` | `Aggregate`, `Avg/Count/Max/Min/StdDev/Sum/Variance`; DB functions (`text`, `math`, `datetime`, `comparison`, `window`). |
| `deletion.py` | On-delete handlers and `Collector` (see §3). |
| `indexes.py`, `constraints.py` | `Index`, `BaseConstraint`, `CheckConstraint`, `UniqueConstraint`. |
| `enums.py`, `signals.py`, `utils.py`, `constants.py` | `Choices`/`TextChoices`/`IntegerChoices`; `pre/post_init/save/delete`, `m2m_changed`, `class_prepared`; `make_model_tuple`, `resolve_callables`; `LOOKUP_SEP`. |

### Who uses it
- Inside: `django/db/migrations` (state/autodetector use `Options`, `deconstruct`), `django/db/backends` (operations/schema editors consume `Query`/fields), `django/core` (serializers, management commands), `django/forms/models.py` (ModelForm via `formfield`, `_meta`).
- Outside: `contrib/admin`, `contrib/auth`, `contrib/contenttypes` (GenericForeignKey, `bulk_related_objects`), and all user apps.

### Behaviour callers rely on
- QuerySets are lazy; evaluation happens on iteration, `len`, `bool`, slicing with step, `list()`, `repr`, and caches in `_result_cache`. Chain methods return clones; the original is never mutated.
- `get()` raises `Model.DoesNotExist` / `MultipleObjectsReturned`. Slicing with negative indices raises `AssertionError`. `filter()` on a sliced queryset raises `AssertionError`. Combining via `|`/`&` requires same model.
- `Model.save()` does UPDATE then INSERT unless `force_insert`/`force_update`; saving with unsaved related objects raises `ValueError`. `Model.delete()` asserts `pk is not None` (ValueError otherwise).
- `Model.__eq__` compares concrete model and pk; unsaved instances (pk None) compare by identity. Hashing unsaved instance raises `TypeError`.
- `Field.deconstruct()` must round-trip (migrations depend on it). Adding a field type needs `get_internal_type()`/`db_type` support in each backend.
- Lookups use `__` (`LOOKUP_SEP`); unknown fields raise `FieldError`.
- `_meta` is the sole introspection API; `apps` registry must be ready before `Options.get_fields()` works on related models.

## 2. `django/contrib/admin/`

| Path | Purpose / main names |
|---|---|
| `__init__.py` | Public API: `ModelAdmin`, `StackedInline`, `TabularInline`, `AdminSite`, `site`, `register` decorator, `autodiscover()`, list filter classes, `ACTION_CHECKBOX_NAME`. |
| `apps.py` | `AdminConfig` (calls `autodiscover()` in `ready()`, `default = True`) and `SimpleAdminConfig` (no autodiscover). |
| `sites.py` | `AdminSite` (`register(model_or_iterable, admin_class=None, **options)`, `unregister`, `get_urls`, `urls`, `admin_view`, `index`, `app_index`, `login`, `logout`, `each_context`, `has_permission`, `_registry`), `DefaultAdminSite`, global `site`, `AlreadyRegistered`, `NotRegistered`. |
| `options.py` | `BaseModelAdmin`, `ModelAdmin` (views `changelist_view`, `add_view`, `change_view`, `delete_view`, `history_view`; hooks `get_queryset`, `get_form`, `save_model`, `save_related`, `delete_model`, `has_*_permission`, `get_list_display`, `get_search_results`, `get_actions`, …), `InlineModelAdmin`, `StackedInline`, `TabularInline`, `IncorrectLookupParameters`, `get_content_type_for_model`, `HORIZONTAL/VERTICAL`. |
| `views/main.py` | `ChangeList` (builds the list queryset from GET params: filters, search, ordering, pagination), `ChangeListSearchForm`; constants `ALL_VAR`, `ORDER_VAR`, `PAGE_VAR`, `SEARCH_VAR`, `IS_POPUP_VAR`, `TO_FIELD_VAR`, `ERROR_FLAG`. |
| `views/autocomplete.py` | `AutocompleteJsonView` (Select2 backend; needs target admin with `search_fields`). |
| `views/decorators.py` | `staff_member_required`. |
| `filters.py` | `ListFilter`, `SimpleListFilter`, `FieldListFilter` (registry via `register`), `BooleanFieldListFilter`, `ChoicesFieldListFilter`, `DateFieldListFilter`, `RelatedFieldListFilter`, `AllValuesFieldListFilter`, `EmptyFieldListFilter`-style variants. |
| `helpers.py` | `AdminForm`, `Fieldset`, `Fieldline`, `AdminField`, `AdminReadonlyField`, `InlineAdminFormSet`, `InlineAdminForm`, `ActionForm`, `AdminErrorList`. |
| `utils.py` | `NestedObjects`, `get_deleted_objects`, `quote`/`unquote`, `lookup_field`, `label_for_field`, `display_for_field`, `flatten_fieldsets`, `construct_change_message`, `get_fields_from_path`, `reverse_field_path`, `lookup_needs_distinct`. |
| `checks.py` | `ModelAdminChecks`, `InlineModelAdminChecks`, `BaseModelAdminChecks`; system checks `admin.E###`/`W###`, run from `AdminSite.check` via `check_admin_app`/`check_dependencies`. |
| `actions.py` | `delete_selected` (the default bulk action). |
| `forms.py`, `widgets.py` | `AdminAuthenticationForm`, `AdminPasswordChangeForm`; widgets (`AdminDateWidget`, `ForeignKeyRawIdWidget`, `FilteredSelectMultiple`, `AutocompleteSelect`, `RelatedFieldWidgetWrapper`, …). |
| `models.py` | `LogEntry` (+ `LogEntryManager.log_action`), flags `ADDITION=1`, `CHANGE=2`, `DELETION=3`. |
| `decorators.py` | `register`, `display`-style helpers. |
| `exceptions.py` | `SuspiciousOperation` subclasses: `DisallowedModelAdminLookup`, `DisallowedModelAdminToField`. |
| `templatetags/`, `templates/`, `static/`, `locale/`, `migrations/`, `bin/` | Template tags (`admin_list`, `admin_modify`, `admin_urls`, `log`, `base`), HTML/JS/CSS, translations, `LogEntry` migrations. `tests.py` holds Selenium base `AdminSeleniumTestCase`. |

### Wiring and callers
- Users call `admin.site.register(Model, ModelAdmin)`; `AdminSite.get_urls()` creates per-model URLs from `ModelAdmin.get_urls()`, wrapped by `admin_view` (permission, CSRF, never-cache). Mounted by `path('admin/', admin.site.urls)`, which returns `(urls, 'admin', name)`.
- `ModelAdmin` builds ModelForms via `django.forms.models` factories, uses `_meta` and `QuerySet` heavily, `LogEntry` for history, `contrib.auth` permissions (`app_label.add/change/delete/view_model`), and `contenttypes`.
- Delete confirmation: `get_deleted_objects()` → `NestedObjects(using=...)` (a `Collector` subclass) → `collector.collect(objs)`; returns `(to_delete, model_count, perms_needed, protected)`.
- Depends on installed apps `auth`, `contenttypes`, `messages`, `sessions` and template context processors (checked in `checks.check_dependencies`).

### Behaviour callers rely on
- `register` raises `AlreadyRegistered` for duplicates, `ImproperlyConfigured` for abstract models; `unregister` raises `NotRegistered`. Swapped models are skipped.
- Missing/unauthorised permissions → `PermissionDenied` (403); unknown object → redirect to admin index with message; bad filter params → `IncorrectLookupParameters` → redirect with `?e=1`; disallowed lookups → `DisallowedModelAdminLookup` (400).
- `ModelAdmin` defaults: `list_per_page=100`, `list_max_show_all=200`, `actions_on_top=True`, `save_on_top=False`, `empty_value_display='-'` (site-level), `paginator=Paginator`, `show_full_result_count=True`.
- `NestedObjects.can_fast_delete` always returns False so every related object is loaded for display; `ProtectedError`s are caught into `.protected`. `NestedObjects.related_objects` adds `select_related(field)`.
- `delete_selected` requires delete permission; objects it cannot delete (missing perms or protected) block the action.
- `quote`/`unquote` escape characters in primary keys used in URLs and must be inverse.
- `LogEntry.object_repr` truncated to 200 chars; `change_message` may be JSON (`construct_change_message`).
- Checks run at startup (`manage.py check`) and report misconfigured `list_display`, `fields`, `inlines`, etc.

## 3. Deletion (`db/models/deletion.py`) in detail

- Handlers `CASCADE, PROTECT, SET(value), SET_NULL, SET_DEFAULT, DO_NOTHING` have signature `(collector, field, sub_objs, using)`. `PROTECT` raises `ProtectedError(msg, protected_objects)` (an `IntegrityError`). `SET_NULL`/`SET_DEFAULT` raise `ValueError` on non-null / default-less field.
- `Collector(using)` state: `data {model: instances}`, `field_updates`, `fast_deletes` (list of querysets), `dependencies`.
- `collect(objs, source, nullable, collect_related, source_attr, reverse_dependency, keep_parents)`: if `can_fast_delete(objs)`, queues the queryset in `fast_deletes`; otherwise adds instances, recursively collects parents (unless `keep_parents`), follows reverse relations (skipping `DO_NOTHING`; batched by `get_del_batches` using `ops.bulk_batch_size`), and generic relations via `bulk_related_objects`.
- `can_fast_delete(objs, from_field=None)`: False if `from_field` is not CASCADE, or the model has pre/post_delete listeners, or has parents (other than `from_field`), or any non-DO_NOTHING reverse relation, or a private field with `bulk_related_objects`.
- `delete()`: sorts instances by pk, orders models by `dependencies` (`sort()` leaves order unchanged if cyclic), single-instance fast path, otherwise one `transaction.atomic(savepoint=False)`: `pre_delete` signals → fast deletes via `_raw_delete` → field updates → delete instances in reverse order with `post_delete`. Afterwards pks are set to `None` and updated fields set in memory. Returns `(total, {label: count})`; the counter includes fast-deleted rows.
- Callers: `Model.delete()` (`base.py`), `QuerySet.delete()` (`query.py`; refuses sliced querysets and `distinct` with fields), and admin `NestedObjects`. Note `QuerySet.delete()` calls `del_query._for_write = True` and `collector.collect(del_query)`.

## 4. Tests

Django's own runner, from the repo root:

```
./t python tests/runtests.py --settings=test_sqlite <labels> [-v 2] [--parallel 1]
```

- ORM: `tests/delete`, `tests/delete_regress`, `tests/queries`, `tests/model_fields`, `tests/model_inheritance`, `tests/basic`, `tests/expressions`, `tests/lookup`, `tests/aggregation`, `tests/model_forms`, `tests/migrations`, `tests/prefetch_related`, `tests/select_related`, `tests/many_to_many`, `tests/custom_managers`, `tests/constraints`, `tests/indexes`.
- Admin: `tests/admin_views`, `admin_changelist`, `admin_checks`, `admin_filters`, `admin_inlines`, `admin_utils`, `admin_widgets`, `admin_registration`, `admin_ordering`, `admin_scripts`, `admin_docs`, `admin_custom_urls`, `admin_autodiscover`, `modeladmin`, `generic_inline_admin`, `auth_tests`.
- Single test: `./t python tests/runtests.py delete.tests.OnDeleteTests.test_auto`. Selenium tests (`--selenium=chrome`) are skipped by default. Tests live in `tests/<app>/models.py` + `tests.py`; the runner builds a test database per run.
