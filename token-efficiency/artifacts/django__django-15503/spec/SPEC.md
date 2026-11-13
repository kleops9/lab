# Spec: `django/db/models/fields/`

This package defines model field classes, the relation machinery (FK, O2O, M2M), file/image fields, `JSONField` and the related-lookup classes. Fields are declared on `Model` classes and drive column types, validation, value conversion, forms, migrations and query lookups.

## Modules

### `__init__.py` (scalar fields)
- `Field(RegisterLookupMixin)` is the base class. `NOT_PROVIDED` is the "no default" sentinel. `Empty`, `_load_field` and `_empty` support pickling and cloning.
- Concrete fields:
  - Booleans and numbers: `BooleanField`, `NullBooleanField` (removed, so it only reports a check error), `IntegerField`, `BigIntegerField`, `SmallIntegerField`, `PositiveIntegerField`, `PositiveBigIntegerField`, `PositiveSmallIntegerField`, `FloatField`, `DecimalField`.
  - Text: `CharField`, `TextField`, `SlugField`, `EmailField`, `URLField`.
  - Date and time: `DateField`, `DateTimeField`, `TimeField`, `DurationField`.
  - Other: `FilePathField`, `GenericIPAddressField`, `BinaryField`, `UUIDField`.
  - Removed: `CommaSeparatedIntegerField` and `IPAddressField` are removed and only produce a check error.
  - Auto keys: `AutoField`, `BigAutoField`, `SmallAutoField`. They share `AutoFieldMixin`, and `AutoFieldMeta` makes `isinstance` and `issubclass` treat the Big/Small variants as `AutoField` subclasses.
- Mixins: `DateTimeCheckMixin` (checks for `auto_now`/`auto_now_add`/`default` conflicts and fixed defaults) and `PositiveIntegerRelDbTypeMixin`.

### `related.py`
- `RelatedField(FieldCacheMixin, Field)` is the base for relations. It handles lazy resolution of string or `"self"` targets through `resolve_relation` and `lazy_related_operation`, which wait for the app registry. It also checks related names and clashes, and validates `limit_choices_to`.
- `ForeignObject` is the multi-column base. It uses `from_fields` and `to_fields`, and provides `get_joining_columns` and `get_extra_restriction`.
- `ForeignKey(ForeignObject)`:
  - `on_delete` is required.
  - `to_field` defaults to the target's pk.
  - `db_constraint=True`.
  - `related_name="+"` or a trailing `+` hides the reverse accessor.
- `OneToOneField(ForeignKey)` forces `unique=True`.
- `ManyToManyField` takes `through`, `through_fields`, `db_table` and `symmetrical`. `create_many_to_many_intermediary_model` builds the auto-created through model.
- Related fields register the related lookups and install the descriptors in `contribute_to_class` and `contribute_to_related_class`.

### `reverse_related.py`
- `ForeignObjectRel(FieldCacheMixin)` is the reverse side of a relation. It is returned by `Model._meta.get_fields()` and is not a real `Field`.
- Subclasses: `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`.
- Important members: `related_model`, `get_accessor_name`, `get_path_info`, `get_lookup`, `remote_field`, `.field`.

### `related_descriptors.py`
- Descriptors installed on model classes:
  - `ForwardManyToOneDescriptor` and `ForwardOneToOneDescriptor`.
  - `ReverseOneToOneDescriptor`.
  - `ReverseManyToOneDescriptor`.
  - `ManyToManyDescriptor`.
- Related manager factories: `create_reverse_many_to_one_manager` (provides `add`, `create`, `remove` and `clear`) and `create_forward_many_to_many_manager`. They build subclasses of the target model's default manager.
- `ForeignKeyDeferredAttribute` handles `attname` assignment, and clears the cached related object when the id changes.

### `related_lookups.py`
- `RelatedExact`, `RelatedIn`, `RelatedLessThan` and similar classes, plus `RelatedIsNull`, normalise model instances or tuples into target-field values.
- `MultiColSource` and `get_normalized_value` support multi-column keys.

### `files.py`
- `FieldFile` wraps a stored file and provides `save`, `delete`, `url`, `path` and `size`.
- `FileDescriptor` returns a `FieldFile` on attribute access.
- `FileField` takes `upload_to` (str with strftime, or a callable) and `storage` (or a callable returning one). It sets `max_length=100` by default, and `get_prep_value` stores the name as a str.
- `ImageField` takes `width_field` and `height_field`, and `ImageFileDescriptor` updates them. `ImageField` requires Pillow, otherwise check `fields.E210` is reported.

### `json.py`
- `JSONField` takes `encoder` and `decoder`. It stores JSON text and loads it back with `json.loads` through a db converter.
- Key lookups use `KeyTransform` (`field__key__sub`, and integer keys for arrays). `KeyTextTransform` is its text variant, and `KeyTransformFactory` builds transforms.
- Lookups: `DataContains`, `ContainedBy`, `HasKey`, `HasKeys`, `HasAnyKeys`, `JSONExact` and `KeyTransform*` variants (`exact`, `iexact`, `in`, `isnull`, `lt/gt`, `startswith`, `regex`).
- They emit per-backend SQL, with vendor-specific methods such as `as_oracle`, `as_sqlite` and `as_mysql`.
- `compile_json_path` builds the path string.
- JSON `null` and SQL `NULL` are distinct. `Value(None, JSONField())` stores JSON `null`.

### `mixins.py`
- `FieldCacheMixin` provides the `get_cache_name`, `get_cached_value`, `set_cached_value`, `is_cached` and `delete_cached_value` API used for cached related objects.
- `CheckFieldDefaultMixin` warns (`fields.E010`/`W` family) for a mutable default such as `{}` or `[]` instead of a callable.

### `proxy.py`
- `OrderWrt` is the pseudo-field `_order` used for `order_with_respect_to`.

## How it fits together
- `django/db/models/__init__.py` re-exports the fields. Names are accessed as `models.CharField`.
- `Options` (`django/db/models/options.py`) collects fields through `Model._meta.add_field`. It calls `Field.contribute_to_class`, which sets `name`, `attname`, `column`, `model`, the descriptor (`descriptor_class`), and `get_FOO_display` for fields with choices. The class itself reads `creation_counter` for ordering.
- Callers that rely on the field API:
  - `Model.save`/`__init__` and `Model._do_insert` use `pre_save`, `get_db_prep_save` and `get_default`.
  - The SQL compiler and `query.py` use `get_col`, `get_lookup`, `get_transform`, `get_db_converters` and `select_format`.
  - `lookups.py` uses `get_prep_value` and `get_db_prep_value`.
  - Schema editors in `django/db/backends/*/schema.py` use `db_parameters`, `db_type`, `rel_db_type`, `cast_db_type`, `db_check` and `remote_field`.
  - `django/db/migrations` uses `deconstruct` and `clone`. `FieldFile` and similar are not deconstructed, so `deconstruct` must be accurate for round trips.
  - `django/forms` uses `formfield` (`ModelChoiceField` for relations).
  - `django/core/serializers` uses `value_to_string`, `value_from_object` and `serialize`.
  - `django/contrib/contenttypes` (GenericForeignKey, `GenericRelation`, which subclasses `ForeignObject`) and `django/contrib/postgres` fields subclass these classes.
- Related lookups are registered by `RelatedField` for the `exact`, `in`, `lt`, `gt`, `gte`, `lte` and `isnull` names.

## Behaviour callers rely on

### `Field`
- Arguments are keyword-style. `verbose_name` defaults to the name with underscores replaced by spaces. `null=False`, `blank=False`, `editable=True`, `db_index=False`.
- `get_default()` order: explicit `default` (a callable is called), otherwise `None` if `null` is allowed or the field does not allow empty strings, otherwise `""`.
- `clean(value, instance)` runs `to_python`, `validate` and `run_validators`, and returns the cleaned value. It raises `ValidationError` with codes such as `invalid_choice`, `null`, `blank` and `invalid`.
- `validate` skips an editable-only check when `editable=False`. `blank=True` allows values in `empty_values`.
- `check()` returns a list of `checks.Error`/`Warning` objects, with ids such as `fields.E001`. Fields never raise during checks, and checks run through `manage.py check` and `Model.check`.
- Equality and hash use `creation_counter` and `model`, so fields on different models compare unequal even when cloned from one abstract base.
- `deconstruct()` returns `(name, path, args, kwargs)` and only includes non-default kwargs. The path is shortened to `django.db.models.X` for built-in fields.
- `db_type` returns `None` for fields with no column, such as M2M. `unique` is true if `unique=True` or `primary_key=True`.

### Scalar fields
- `CharField` requires `max_length` (error `fields.E120`), except on backends with `supports_unlimited_charfield`.
- `DecimalField` requires `max_digits` and `decimal_places`.
- `DateField` and `TimeField`: `auto_now` and `auto_now_add` set `editable=False` and `blank=True`, and are mutually exclusive with each other and with `default`. `DateTimeField` returns an aware or naive value according to `USE_TZ`, with a warning for naive values.
- `BooleanField` `to_python` accepts `"t"`, `"True"`, `"1"`, and so on. With `null=True` it also accepts `None`.
- `AutoField` is always `blank=True` and must be the primary key (`fields.E100`). `DEFAULT_AUTO_FIELD` / `AppConfig.default_auto_field` choose the type.
- `choices` accepts a flat list, grouped lists, or an enum `Choices` class. Validation of values happens in `validate`.

### Relations
- A string `to` must be `"app_label.Model"`, `"Model"` (resolved against the current app), or `"self"`. An unresolved model is reported by checks (`fields.E300`) until the app registry is ready.
- A `ForeignKey` stores the target value in the `<name>_id` attname. Assigning an instance of the wrong model raises `ValueError`. Assigning an unsaved instance is checked at `save`. `on_delete=SET_NULL` requires `null=True` (`fields.E320`), and `SET_DEFAULT` requires a default (`fields.E321`).
- Access to a missing forward target raises `RelatedObjectDoesNotExist`, a subclass of both `DoesNotExist` and `AttributeError`. Reverse O2O raises it too. With `null=True` a forward access returns `None`.
- A related manager on an unsaved instance raises `ValueError`. M2M `add`/`set` need both sides saved, and `through` models with extra fields need `through_defaults`. `create`/`add` on a non-auto `through` model is allowed.
- `ManyToManyField` ignores `null` (warning `fields.W340`), and `unique` is invalid. A symmetrical M2M to `"self"` has no reverse accessor.
- Reverse accessor clashes are reported by checks `fields.E302`–`E305`.
- `limit_choices_to` is applied in forms and not on assignment.

### Files and JSON
- `FileField` assigns `str` or `File`. It saves the file on `pre_save` if not committed. `delete()` on a `FieldFile` clears the name. Deleting the model instance does not delete the file.
- `FileField` cannot be `primary_key` (`fields.E201`), and `upload_to` must not be absolute.
- `JSONField` raises `ValidationError` (`invalid`) for values that are not serialisable. `default` must be callable (the check warns, `fields.E010`). Backends without JSON support (`supports_json_field`) raise a check error `fields.E180`.

## Tests

Run from the repository root with the project environment:

```
./t python tests/runtests.py model_fields
./t python tests/runtests.py model_fields.test_jsonfield --parallel 1
./t python tests/runtests.py many_to_one many_to_many one_to_one foreign_object
```

Relevant test labels:
- `model_fields`, `field_deconstruction`, `field_defaults`, `field_subclassing`, `invalid_models_tests`, `check_framework`
- `many_to_one`, `many_to_many`, `one_to_one`, `many_to_one_null`, `foreign_object`, `generic_relations`, `prefetch_related`
- `file_storage`, `custom_lookups`, `lookup`, `schema`, `model_forms`, `migrations`

A single test can be named as `model_fields.tests.BasicFieldTests.test_name`. Suites use the SQLite settings in `tests/test_sqlite.py`, and tests tagged for other backends are skipped.
