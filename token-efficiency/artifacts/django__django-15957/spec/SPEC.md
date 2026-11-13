# Spec: `django/db/models/fields/`

Model field definitions, relation fields, their descriptors, and lookups.
Public names are re-exported from `django.db.models` (`django/db/models/__init__.py`).

## Modules

### `__init__.py` – scalar fields
- `Field(RegisterLookupMixin)`: base class. Tracks `creation_counter` (ordering; implicit fields use negative `auto_creation_counter`). Key hooks: `check()` (system checks, ids `fields.E…`/`W…`), `deconstruct()` / `clone()` (migration serialisation: returns `(name, path, args, kwargs)` with only non-default kwargs), `contribute_to_class()` (sets `attname`/`column`, registers in `cls._meta`, adds `get_FOO_display` for choices, installs `descriptor_class`), `get_attname_column()`, `get_prep_value` → `get_db_prep_value` → `get_db_prep_save` (Python → DB), `from_db_value` (optional converter), `to_python`, `validate`, `run_validators`, `clean`, `formfield()`, `db_type()`/`rel_db_type()`/`db_parameters()`, `get_default()`, `has_default()`, `get_choices()`, `flatchoices`.
- `NOT_PROVIDED` sentinel (default "no default"); `Empty`, `_load_field` (unpickle helper).
- Concrete fields: `BooleanField`, `CharField` (requires `max_length`, check E120), `CommaSeparatedIntegerField` (removed; E901), `DateField`/`DateTimeField`/`TimeField` (with `DateTimeCheckMixin`; `auto_now`/`auto_now_add` force `editable=False, blank=True` and are mutually exclusive with `default`), `DecimalField` (needs `max_digits`, `decimal_places`), `DurationField`, `EmailField`, `FilePathField`, `FloatField`, `IntegerField` family (`BigIntegerField`, `SmallIntegerField`, `Positive*Field` using `PositiveIntegerRelDbTypeMixin`), `IPAddressField` (removed; E900), `GenericIPAddressField`, `NullBooleanField` (removed; E903), `SlugField`, `TextField`, `URLField`, `BinaryField`, `UUIDField`.
- Auto PKs: `AutoFieldMixin` (forces `blank=True`; check E100 requires `primary_key=True`; `db_returning=True`; `validate` is a no-op), `AutoField`, `BigAutoField`, `SmallAutoField`. `AutoFieldMeta` makes `isinstance/issubclass(x, AutoField)` true for Big/Small variants and `_subclasses` is used by `DEFAULT_AUTO_FIELD` validation (in `options.py`).

### `mixins.py`
- `FieldCacheMixin`: per-instance related-object cache in `instance._state.fields_cache` (`get_cache_name`, `is_cached`, `get_cached_value`, `set_cached_value`, `delete_cached_value`). Used by `RelatedField` and `ForeignObjectRel`.
- `CheckFieldDefaultMixin`: warns (`fields.E010`) if a mutable non-callable default is used (used by `JSONField`).

### `proxy.py`
- `OrderWrt(IntegerField)`: pseudo-field `_order` for `Meta.order_with_respect_to`; `editable=False`; caches in `_state.fields_cache`.

### `related.py` – relation fields
- `resolve_relation(scope_model, relation)`: turns `"self"`, `"Model"`, `"app.Model"` into model class or `(app_label, name)`; `lazy_related_operation(fn, model, *related_models)` defers until models are registered in the app registry (`apps.lazy_model_operation`).
- `RelatedField(FieldCacheMixin, Field)`: handles lazy resolution (`contribute_to_class` → `do_related_class`), `related_name`/`related_query_name` validation (E300–E307, `+` hidden relations, `%(class)s`/`%(app_label)s` interpolation), clash checks (E302–E305), `related_model`, `get_forward_related_filter`, `get_reverse_related_filter`.
- `ForeignObject(RelatedField)`: multi-column FK via `from_fields`/`to_fields`; `related_fields`, `local_related_fields`, `foreign_related_fields`, `get_joining_columns`, `get_extra_restriction`, `get_path_info`/`get_reverse_path_info` (used by the ORM join machinery), registers `RelatedIn/Exact/…` lookups.
- `ForeignKey(ForeignObject)`: single column; `on_delete` is **required** and must be callable (`TypeError` otherwise); `to_field` defaults to target PK; `db_constraint=True`; checks: E320 (`SET_NULL` without `null=True`), E321 (`SET_DEFAULT` without default), W342 (`unique=True`); `attname` is `<name>_id`; `validate` checks existence using `remote_field.model._base_manager` (honours `limit_choices_to`); `get_db_prep_save` maps `None`/`""` to `None`; `db_type` delegates to target's `rel_db_type`; `formfield` → `ModelChoiceField`. Descriptor: `ForwardManyToOneDescriptor`.
- `OneToOneField(ForeignKey)`: forces `unique=True`; `deconstruct` drops it; reverse side is `OneToOneRel`; `parent_link` for multi-table inheritance.
- `create_many_to_many_intermediary_model(field, klass)`: builds the auto `through` model (`from_`/`to` FKs, or `from_x`/`to_x` for self-referential, `unique_together`).
- `ManyToManyField(RelatedField)`: `through`, `through_fields`, `symmetrical` (default True only for `"self"`), `db_table`, `db_constraint`. `unique=True` is an error (E330); `null` and `validators` only warn (W340, W341); `related_name` on a symmetrical relation warns (W345); `through` with `db_table` is an error (E331). Does not create a column (`db_type` returns `None`); `save_form_data`/`value_from_object` use the manager. Descriptor: `ManyToManyDescriptor`.

### `reverse_related.py`
`ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`: the `field.remote_field` objects (and the reverse "fields" in `_meta.get_fields()`). Hold `model` (target), `related_name`, `related_query_name`, `limit_choices_to`, `on_delete`, `through`, `symmetrical`, etc. Provide `related_model`, `get_accessor_name()`, `get_cache_name()`, `get_path_info()`, `get_extra_restriction()`, `get_choices()`, `identity` (hashable; used for equality and `ModelState`). They quack like fields (`concrete=False`, `auto_created=True`, `is_relation=True`).

### `related_descriptors.py`
Attribute access on model classes/instances:
- `ForwardManyToOneDescriptor` / `ForwardOneToOneDescriptor` (`instance.fk`; get queries once and caches; set updates FK attname values and cache; `RelatedObjectDoesNotExist` raised for null non-nullable access; `ValueError` for unsaved/wrong-db/wrong-type assignments), `ForeignKeyDeferredAttribute` (clears cached object when `<fk>_id` changes).
- `ReverseOneToOneDescriptor` (raises `RelatedObjectDoesNotExist`, subclass of both `DoesNotExist` and `AttributeError`).
- `ReverseManyToOneDescriptor` + `create_reverse_many_to_one_manager` (`add/create/get_or_create/update_or_create/remove/clear/set`; `remove`/`clear` only exist when FK is nullable; direct assignment via `set()`; `bulk=` and `through_defaults`).
- `ManyToManyDescriptor` + `create_forward_many_to_many_manager` (`add/remove/clear/set/create/...`, prefetch support, `through_defaults`; auto-created-`through` only: direct assignment otherwise raises `AttributeError`). Unsaved instances raise `ValueError` on use; `add()` on symmetrical relations writes both directions. Managers also expose `_apply_rel_filters`, `get_prefetch_queryset`.

### `related_lookups.py`
`RelatedIn`, `RelatedExact`, `RelatedLessThan`, `RelatedGreaterThan(OrEqual)`, `RelatedLessThanOrEqual`, `RelatedIsNull` (via `RelatedLookupMixin`): normalise model instances / tuples to target field values (`get_normalized_value`), expand to multi-column conditions using `MultiColSource`. Registered on `ForeignObject`.

### `files.py`
- `FieldFile(File)` wraps a stored file (`name`, `storage`, `save`, `delete`, `path`, `url`, `size`, falsy when no name; pickling support).
- `FileDescriptor`: converts str/`File`/`FieldFile` attributes to `FieldFile` lazily.
- `FileField(Field)`: `upload_to` (str with strftime, or callable `(instance, filename)`), `storage` (or callable returning one, validated), `max_length` default 100; `pre_save` commits uncommitted files; `get_prep_value` returns `str` or `None`; `generate_filename`; check errors for absolute `upload_to`, `primary_key`. `deconstruct` omits default storage.
- `ImageField(FileField)`: `width_field`/`height_field`; `ImageFileDescriptor`/`ImageFieldFile`; `update_dimension_fields` after assignment; requires Pillow (E210).

### `json.py`
- `JSONField(CheckFieldDefaultMixin, Field)`: `encoder`/`decoder` (must be classes, checks), requires DB feature `supports_json_field` (E180); `from_db_value` decodes (returns raw on `JSONDecodeError`), `get_prep_value` dumps; `validate` ensures serialisability; `None` stores SQL NULL only if `null=True` (use `Value(None, JSONField())` for JSON null).
- `KeyTransform` (+`KeyTextTransform`, factory via `get_transform`) implements `field__key__sub` and `field__0` paths with per-backend SQL; lookups `DataContains`, `ContainedBy`, `HasKey`, `HasKeys`, `HasAnyKeys`, `JSONExact`, `JSONIContains`, `KeyTransform{Exact,IExact,IsNull,In,Lt,…,Regex,…}`. Backend‑specific operators come from `PostgresOperatorLookup`.

## Relationships
- `Options` (`django/db/models/options.py`) collects fields via `contribute_to_class`; `Model.__init__`/`save` (`base.py`) use `attname`, `pre_save`, `get_db_prep_save`, `get_default`; `Model.check` invokes `Field.check`.
- `query.py`, `sql/query.py`, `lookups.py` use `get_lookup/get_transform`, `get_path_info`, `get_db_converters`/`from_db_value`; deletion (`deletion.py`) uses `remote_field.on_delete`.
- Schema editors (`db/backends/base/schema.py`) use `db_type`, `db_parameters`, `remote_field`, `db_constraint`; migrations (`autodetector`, `state`, `serializer`) use `deconstruct`/`clone` and `RECURSIVE_RELATIONSHIP_CONSTANT` (`"self"`).
- Outside: `forms/models.py` (`formfield`), `contrib/contenttypes/fields.py` (GenericForeignKey subclasses `FieldCacheMixin`; `GenericRelation` subclasses `ForeignObject`), `contrib/admin`, `contrib/postgres` (array/range/hstore fields subclass `Field`), `contrib/gis` fields, `core/serializers`, `db/backends/*/introspection` and `operations` (`data_types`, `get_db_converters`, `*_range`).

## Behaviour callers rely on
- Field kwargs: `null=False`, `blank=False`, `default=NOT_PROVIDED`, `editable=True`, `db_index=False`, `unique=False`, `choices=None`, `validators=()`, `error_messages`, `db_column`, `db_tablespace`, no `db_comment` in this version. `Field.__init__` is positional‑order stable (`verbose_name, name, primary_key, max_length, …`); changing it breaks migrations.
- `get_default()` calls callables; if no default, returns `None` if `empty_strings_allowed` is False or the field is `null` (unless the backend maps empty strings to NULL), otherwise `""`; `BinaryField` returns `b""`.
- `clean()` = `to_python` → `validate` → `run_validators`; raises `ValidationError` (codes `invalid`, `null`, `blank`, `invalid_choice`).
- `deconstruct()` must round-trip via `clone()`; new constructor kwargs must be added to `deconstruct`.
- Field equality/hash use `creation_counter` and model; ordering uses `creation_counter`.
- Related fields resolve lazily: `remote_field.model` may be a string until the target model is registered; never touch `related_model` before app loading finishes.
- Reverse accessor name is `<model>_set` (or `related_name`); query name is `related_query_name`, else `related_name`, else model name; `related_name` ending in `+` hides the reverse.
- Deprecated/removed: `NullBooleanField`, `IPAddressField` raise check errors (E903, E900, E901).

## Tests
Run from repo root:
```
./t python tests/runtests.py model_fields
./t python tests/runtests.py field_deconstruction invalid_models_tests many_to_many many_to_one one_to_one foreign_object
./t python tests/runtests.py model_fields.test_jsonfield file_storage
```
Relevant suites: `model_fields`, `field_deconstruction`, `field_defaults`, `field_subclassing`, `invalid_models_tests`, `many_to_many`, `many_to_one`, `many_to_one_null`, `one_to_one`, `foreign_object`, `reverse_lookup`, `lookup`, `custom_lookups`, `model_forms`, `schema`, `migrations`, `file_storage`, `model_inheritance`, `prefetch_related`, `model_meta`. A single test: `./t python tests/runtests.py model_fields.tests.BasicFieldTests.test_name`. `runtests.py` accepts `--parallel 1`, `-k`, `--settings`.
