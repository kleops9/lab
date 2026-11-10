# Spec: `django/contrib/contenttypes/` and `django/db/models/fields/`

## 1. `django/contrib/contenttypes/`

An installable app (`ContentTypesConfig`, `apps.py`) that stores one `ContentType` row per model and provides generic (any-model) relations.

| File | Purpose / main names |
|---|---|
| `models.py` | `ContentType` (`app_label`, `model`; unique together; `natural_key()` = `(app_label, model)`) and `ContentTypeManager`. |
| `fields.py` | `GenericForeignKey`, `GenericRelation`, `GenericRel`, `ReverseGenericManyToOneDescriptor`, `create_generic_related_manager()`. |
| `management/__init__.py` | `create_contenttypes()` (post_migrate), `get_contenttypes_and_models()`, `RenameContentType` (a `RunPython`), `inject_rename_contenttypes_operations()` (pre_migrate). |
| `checks.py` | `check_generic_foreign_keys` (runs `GenericForeignKey.check()`: fields.E001, contenttypes.E001–E003 for a bad `ct_field`/`fk_field`), `check_model_name_lengths` (E005, model name > 100 chars). |
| `admin.py` | `GenericInlineModelAdmin`, `GenericStackedInline`, `GenericTabularInline`, `GenericInlineModelAdminChecks`. |
| `forms.py` | `BaseGenericInlineFormSet`, `generic_inlineformset_factory()`. |
| `views.py` | `shortcut(request, content_type_id, object_id)`: the "view on site" redirect. |
| `migrations/` | `0001_initial`, `0002_remove_content_type_name`. |

### ContentTypeManager (`models.py`)
- `use_in_migrations = True`. It keeps a per-instance cache `_cache[db_alias]`, which holds each row under two keys: `(app_label, model)` and `id`.
- `get_for_model(model, for_concrete_model=True)` accepts a model class or an instance. It uses the concrete (non-proxy) model by default, and `for_concrete_model=False` gives proxies their own row. It checks the cache, then does `get()` on the router's read DB, then `get_or_create()`. So it **creates the row if missing**.
- `get_for_models(*models, for_concrete_models=True)` returns `{model: ct}`. It does one query for all uncached models and creates the missing rows.
- `get_for_id(id)` and `get_by_natural_key(app_label, model)` use the cache and then `get()`. They raise `ContentType.DoesNotExist` and never create rows.
- `clear_cache()` empties the cache. Callers must use it after rows are deleted or renamed (the test framework and `flush` do this). A stale row can have `model_class()` return `None`.

### ContentType instance
- `model_class()` returns the model class, or `None` if the model is no longer installed.
- `get_object_for_this_type(**kw)` does `model_class()._base_manager.using(self._state.db).get(**kw)`. `DoesNotExist` propagates. If `model_class()` is `None`, it raises `AttributeError`.
- `get_all_objects_for_this_type(**kw)` is the same but returns a filtered queryset.
- `app_labeled_name` falls back to the bare `model` string if there is no model class.

### GenericForeignKey (`fields.py`)
- It is not a `Field` subclass. It is a private, non-concrete field (`concrete=False`, `editable=False`, `column=None`) that also acts as a descriptor on the model. Its defaults are `ct_field="content_type"`, `fk_field="object_id"` and `for_concrete_model=True`.
- `__get__` returns the cached object if the cached object's content type and pk still match the current `ct_field` and `fk_field` values. Otherwise it looks the object up through `ContentType.get_object_for_this_type(pk=...)`. A missing object, or a `None` content type, gives `None` (the `None` is cached).
- `__set__(None)` sets both fields to `None`. Otherwise it sets `ct_field` to `get_for_model(value)` and `fk_field` to `value.pk`, and caches the value.
- Prefetching: `get_prefetch_queryset` raises `ValueError` if a custom queryset is passed. It does one query per content type and skips rows where the ct or the id is `None`.
- It cannot be used in `filter()` or `order_by()`. Use `GenericRelation` for query-side access.
- `GenericForeignKey` also calls `ContentType.objects.get_for_*` internally (`get_content_type`).

### GenericRelation
- It is a `ForeignObject` subclass using `GenericRel`. Parameters are `to`, `object_id_field="object_id"`, `content_type_field="content_type"`, `for_concrete_model=True`, `related_query_name=None` and `limit_choices_to=None`.
- It forces `null=True`, `blank=True` and `editable=False`. It has no DB column and `serialize=False`.
- It adds the `ReverseGenericManyToOneDescriptor`. The manager from `create_generic_related_manager` has `add`, `remove`, `clear`, `set`, `create`, `get_or_create` and `update_or_create`. They all fill in the content type and object id automatically. `add()` accepts only instances (with `bulk=True`), and raises `TypeError` for non-model arguments.
- Deleting the owner cascades to the related objects. The cascade is implemented through `bulk_related_objects`, which the deletion Collector calls.
- It supports `related_query_name` for reverse filtering. Its check reports contenttypes.E004 if the target model has no matching GFK.

### Management
- `create_contenttypes(app_config, ...)` runs on `post_migrate`. It creates rows for models of that app that are missing, and does nothing if `ContentType` is not migrated or the DB is not allowed by the router. It uses `bulk_create`, and rows are not deleted automatically; the `remove_stale_contenttypes` command (`management/commands/`) does that. `RenameContentType` renames rows when a model is renamed in a migration.

### Admin, forms, view
- A generic inline needs `ct_field` and `ct_fk_field` (defaults `content_type`, `object_id`) that match a GFK on the inline model. `get_formset` builds a form set with `generic_inlineformset_factory`.
- `shortcut` returns a redirect. It raises `Http404` if the content type has no model, the object does not exist, the id is invalid (`ValueError`), or there is no `get_absolute_url`. An absolute URL is used as is. Otherwise the domain comes from a related `Site` (if `django.contrib.sites` is installed) or from the current site.

### Callers outside
`contrib.admin` (`LogEntry.content_type`, the shortcut URL, `options.py`, `sites.py`), `contrib.auth` (`Permission.content_type`, permission creation, and the migration that updates proxy permissions), `contrib.sites`, `contrib.sitemaps`, `django.test` (clears the cache), and `django.core.management.commands.flush` and `dumpdata`.

## 2. `django/db/models/fields/`

Defines how model attributes map to columns, to Python values, and to relations. `django/db/models/__init__.py` re-exports everything.

| File | Contents |
|---|---|
| `__init__.py` | `Field` base (`RegisterLookupMixin`), `NOT_PROVIDED`, `BooleanField`, `CharField`, `DateField`, `DateTimeField`, `DecimalField`, `DurationField`, `EmailField`, `FilePathField`, `FloatField`, `IntegerField` and its `Big`/`Small`/`Positive*` variants, `GenericIPAddressField`, `SlugField`, `TextField`, `TimeField`, `URLField`, `BinaryField`, `UUIDField`, `AutoField`/`BigAutoField`/`SmallAutoField` (via `AutoFieldMixin`, `AutoFieldMeta`). |
| `related.py` | `RelatedField`, `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, `create_many_to_many_intermediary_model`, `resolve_relation`, `lazy_related_operation`. |
| `related_descriptors.py` | Attribute descriptors and managers: `ForwardManyToOneDescriptor`, `ForwardOneToOneDescriptor`, `ReverseOneToOneDescriptor`, `ReverseManyToOneDescriptor`, `ManyToManyDescriptor`, `create_reverse_many_to_one_manager`, `create_forward_many_to_many_manager`. |
| `reverse_related.py` | `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`: the `field.remote_field` objects and the `_meta` reverse fields. |
| `related_lookups.py` | `RelatedExact`, `RelatedIn`, `RelatedLessThan` and similar; `get_normalized_value`; `MultiColSource`. |
| `files.py` | `FieldFile`, `FileDescriptor`, `FileField`, `ImageField`, `ImageFieldFile`, `ImageFileDescriptor`. |
| `json.py` | `JSONField`, `KeyTransform`, `KeyTextTransform`, `HasKey`, `HasKeys`, `HasAnyKeys`, `DataContains`, `ContainedBy`, and `KeyTransform*` lookups. |
| `mixins.py` | `FieldCacheMixin` (get, set and delete cached values; `cache_name`), `CheckFieldDefaultMixin`. |
| `proxy.py` | `OrderWrt`: the `_order` field used for `order_with_respect_to`. |

### Contracts
- **Field lifecycle.**
  - `Field.__init__` takes `verbose_name`, `null`, `blank`, `choices`, `default`, `db_index`, `unique`, `primary_key`, `editable`, `validators`, `db_column` and others. Each instance gets an increasing `creation_counter`, which sets the order of fields.
  - `contribute_to_class(cls, name)` sets `name`, `attname` and `column` and registers the field in `cls._meta`. It also adds `get_FOO_display` if there are choices.
  - `deconstruct()` returns `(name, path, args, kwargs)` with only non-default kwargs. The migration autodetector relies on it. A new field option must be handled there.
  - `check()` returns a list of `checks.Error` or `Warning`. Examples are `fields.E…` and `fields.W…`.
  - Cloning, copying and pickling go through `clone()` and `__reduce__`.
- **Value conversion.** `to_python` (strings or inputs to Python, raises `ValidationError`), `get_prep_value` (Python to query parameter), `get_db_prep_value` / `get_db_prep_save` (adds the connection), `from_db_value` (optional), `value_to_string` (serialization), `formfield()` (to forms). `validate()` and `run_validators()` implement `clean()`. `blank` and `null` handling: `empty_strings_allowed` and `empty_values`.
- **Defaults.** `get_default()` uses `default` (called if it is callable), else `None` if the field is nullable or the backend interprets an empty string as null, else `""` for fields that allow empty strings.
- **`db_type` and `rel_db_type`.** Column types come from `connection.data_types`. Related fields use the target's `rel_db_type`.
- **ForeignKey.** `to` is a model, a string (`"app.Model"`, `"self"`) or a lazy reference. `on_delete` is required. `to_field` defaults to the target pk. The column is `<name>_id`. `related_name` ending in `+` hides the reverse accessor. `db_constraint=True` by default.
- **OneToOneField.** It is a `ForeignKey` with `unique=True`.
- **ManyToManyField.** It auto-creates the `through` model unless one is given. `symmetrical` defaults to `True` for `"self"`. `through_fields` is required when the through model has an ambiguous foreign key. `null` and `validators` have no effect. `unique` is not supported.
- **FileField / ImageField.** `upload_to` can be a string (with `strftime` codes) or a callable. `storage` can be a callable. `FieldFile.save()` writes through the storage, and `delete()` removes the file. Assigning a `str` wraps it in a `FieldFile`. `ImageField` needs Pillow, and updates `width_field` and `height_field`.
- **JSONField.** `encoder` and `decoder` options. Key transforms are reached by lookups such as `data__key__subkey`. `None` is stored as JSON `null`; use `Value(None, JSONField())` / `isnull` to distinguish SQL NULL.
- **AutoField.** It is always `blank=True`, `primary_key` is required, and `AutoFieldMeta` makes `isinstance(x, AutoField)` true for Big and Small variants.

### Callers
- Inside: `django/db/models/base.py` (`Model.__init__`, `save`), `options.py` (`Options.add_field` and `get_fields`), `query.py`, `sql/*`, `deletion.py`, `lookups.py`, `django/db/migrations` (`deconstruct`, schema editor), the serializers, and `django/forms/models.py`.
- Outside: `django.contrib.*` models, and user models.

## 3. Running the tests

From the repository root, through `./t`:

```
./t python tests/runtests.py contenttypes_tests generic_relations generic_relations_regress generic_inline_admin
./t python tests/runtests.py model_fields field_deconstruction field_defaults field_subclassing
./t python tests/runtests.py model_fields.test_jsonfield --parallel 1
./t bash -c 'python tests/runtests.py contenttypes_tests 2>&1 | tail -20'
```

Related fields are mainly tested in `many_to_one`, `many_to_many`, `one_to_one`, `foreign_object`, `m2m_through`, `invalid_models_tests`, `prefetch_related`, `file_storage` and `model_forms`. Tests use SQLite by default (`tests/test_sqlite.py`).
