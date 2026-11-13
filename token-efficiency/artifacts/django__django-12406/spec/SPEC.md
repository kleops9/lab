# Spec: `django/db/models/fields/` and `django/forms/`

Describes Django 3.1 (alpha) as checked out. Two layers: **model fields** (database-side column definitions, relations, Python<->DB conversion) and **forms** (HTML input, validation, cleaning). They meet at `Field.formfield()` and `django/forms/models.py`.

## 1. `django/db/models/fields/`

| File | Contents |
|---|---|
| `__init__.py` | `Field` (base, extends `RegisterLookupMixin`), `NOT_PROVIDED`, and all concrete scalar fields: `AutoField`/`BigAutoField`/`SmallAutoField` (via `AutoFieldMixin`, `AutoFieldMeta` makes `isinstance(x, AutoField)` true for the Big/Small variants), `BooleanField`, `NullBooleanField`, `CharField`, `TextField`, `SlugField`, `EmailField`, `URLField`, `CommaSeparatedIntegerField`, `IntegerField` + Big/Small/Positive* variants, `FloatField`, `DecimalField`, `DateField`/`DateTimeField`/`TimeField` (`DateTimeCheckMixin`), `DurationField`, `UUIDField`, `BinaryField`, `FilePathField`, `IPAddressField`, `GenericIPAddressField`. |
| `related.py` | `RelatedField`, `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, `create_many_to_many_intermediary_model`, `resolve_relation`, `lazy_related_operation` (defers work until related models are loaded). |
| `reverse_related.py` | `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`: the `field.remote_field` objects (also the reverse side exposed via `_meta`). |
| `related_descriptors.py` | Attribute descriptors installed on model classes: forward/reverse many-to-one, one-to-one, many-to-many, plus `create_reverse_many_to_one_manager` / `create_forward_many_to_many_manager`. |
| `related_lookups.py` | `RelatedExact`, `RelatedIn`, `RelatedLessThan`, etc. (normalise model instances to target values in lookups). |
| `files.py` | `FieldFile`, `FileDescriptor`, `FileField`, `ImageField`, `ImageFileDescriptor`, `ImageFieldFile`. Storage-backed files; `ImageField` updates width/height fields. |
| `mixins.py` | `FieldCacheMixin` (per-instance related-object cache: `get_cache_name`, `is_cached`, `get_cached_value`, `set_cached_value`, `delete_cached_value`), `CheckFieldDefaultMixin`. |
| `proxy.py` | `OrderWrt`, the hidden `_order` field for `order_with_respect_to`. |

### Behaviour callers rely on (model fields)
- `Field.__init__(verbose_name, name, primary_key=False, max_length, unique, blank=False, null=False, db_index=False, rel, default=NOT_PROVIDED, editable=True, serialize=True, unique_for_*, choices, help_text, db_column, db_tablespace, auto_created, validators, error_messages)`. Each instance gets an increasing `creation_counter` that defines field order. Instances are hashable/comparable by `creation_counter` (and model, in this version).
- `contribute_to_class(cls, name)` sets `attname`, `column`, `model`, registers with `cls._meta.add_field`, and adds `get_FOO_display` when `choices` is set. Subclasses (`DateField`, `FileField`, relations) extend it to add descriptors/`get_next_by_*`.
- `deconstruct()` returns `(name, path, args, kwargs)` containing only non-default kwargs; the migration autodetector depends on it. New `__init__` kwargs must be reflected there. Paths in `django.db.models.fields.*` are shortened to `django.db.models.*`.
- Conversion pipeline: `to_python` (deserialise / clean; raises `ValidationError`), `get_prep_value`, `get_db_prep_value` / `get_db_prep_save`, `from_db_value` (optional hook), `value_to_string` (serialisation). `get_internal_type()` selects the backend column type via `db_type`/`cast_db_type`.
- `get_default()` returns the callable's result or the value; with no default it returns `None` when `null`/empty-allowed (`empty_strings_allowed` fields give `""`).
- `validate()` enforces choices, `null`, `blank`; `run_validators` collects errors; `clean()` = `to_python` + `validate` + `run_validators`. Error messages come from `default_error_messages` merged up the MRO plus `error_messages`.
- `check()` returns system-check messages (`fields.E***`/`W***`): e.g. `CharField` requires `max_length`; `DecimalField` requires `max_digits` and `decimal_places`; `primary_key` with `null`; bad `choices`; `auto_now` with `default`.
- `formfield(form_class=None, choices_form_class=None, **kwargs)` builds a `django.forms` field: `required = not blank`, label from `verbose_name`, `help_text`, initial from default (callable defaults are passed as callable `initial`, `show_hidden_initial=True`). With `choices` it returns `TypedChoiceField` (`empty_value=None` if `null`) with `blank_choice` prepended unless a default exists. Subclasses pick a form class and map args (e.g. `CharField` -> `max_length`, `empty_value=None` when `null`; `DecimalField` -> `max_digits`, `decimal_places`). `AutoField.formfield()` returns `None`.
- Relations: `ForeignKey(to, on_delete, related_name, related_query_name, limit_choices_to, parent_link, to_field, db_constraint)`. `on_delete` is required. `to` may be a model, `"app.Model"`, `"Model"`, or `"self"`; strings resolve lazily via `lazy_related_operation`. `ForeignKey.formfield()` returns `forms.ModelChoiceField` (`queryset=remote_model._default_manager`, `to_field_name`); `ManyToManyField.formfield()` returns `ModelMultipleChoiceField`. `OneToOneField` is a unique `ForeignKey`. M2M with `through=None` auto-creates an intermediary model; `symmetrical`, `through_fields`, and `db_table` are supported. `ManyToManyField` cannot be `null` or have `unique` (check warnings/errors).
- `FileField(upload_to, storage)`: value is a `FieldFile`; saving happens in `pre_save`. Assigning a string/`File` goes through `FileDescriptor`. `ImageField` needs Pillow.
- `NullBooleanField` is `BooleanField(null=True)` and its `blank` is forced to `True`; `BooleanField` with `null` is allowed and checked.

### Callers
`django/db/models/base.py` (`Model.__init__`, `save`, `clean_fields`), `options.py`, `query.py`, `sql/query.py`, `lookups.py`, `db/migrations` (`state.py`, `deconstruct`), serializers, `contrib/admin`, `contrib/contenttypes/fields.py` (`GenericForeignKey`), `contrib/postgres/fields`, `contrib/gis`. All fields are re-exported from `django/db/models/__init__.py`.

## 2. `django/forms/`

| File | Contents |
|---|---|
| `__init__.py` | Star-imports `boundfield`, `fields`, `forms`, `formsets`, `models`, `widgets`, plus `ValidationError`. `__all__` in each module defines the public API. |
| `fields.py` | Form `Field` base and `CharField`, `IntegerField`, `FloatField`, `DecimalField`, `DateField`, `TimeField`, `DateTimeField`, `DurationField`, `RegexField`, `EmailField`, `FileField`, `ImageField`, `URLField`, `BooleanField`, `NullBooleanField`, `ChoiceField`, `TypedChoiceField`, `MultipleChoiceField`, `TypedMultipleChoiceField`, `ComboField`, `MultiValueField`, `FilePathField`, `SplitDateTimeField`, `GenericIPAddressField`, `SlugField`, `UUIDField`. |
| `widgets.py` | `Widget` and subclasses (`Input` family, `Textarea`, `CheckboxInput`, `Select`, `SelectMultiple`, `RadioSelect`, `CheckboxSelectMultiple`, `FileInput`, `ClearableFileInput`, `MultiWidget`, `SplitDateTimeWidget`, `SelectDateWidget`, ...), `Media`, `MediaDefiningClass`. |
| `forms.py` | `BaseForm`, `Form`, `DeclarativeFieldsMetaclass`. |
| `boundfield.py` | `BoundField` (a field bound to form data, returned by `form["name"]`), `BoundWidget`. |
| `formsets.py` | `BaseFormSet`, `ManagementForm`, `formset_factory`, `all_valid`. `DEFAULT_MIN_NUM=0`, `DEFAULT_MAX_NUM=1000`. |
| `models.py` | `ModelForm`, `BaseModelForm`, `ModelFormMetaclass`, `modelform_factory`, `fields_for_model`, `model_to_dict`, `construct_instance`, `BaseModelFormSet`, `BaseInlineFormSet`, `modelformset_factory`, `inlineformset_factory`, `ModelChoiceField`, `ModelMultipleChoiceField`, `ModelChoiceIterator`, `InlineForeignKeyField`. |
| `renderers.py` | `BaseRenderer`, `DjangoTemplates`, `Jinja2`, `TemplatesSetting`, `get_default_renderer()` (from `settings.FORM_RENDERER`, cached). |
| `utils.py` | `ErrorList`, `ErrorDict`, `flatatt`, `pretty_name`, `from_current_timezone`, `to_current_timezone`. |
| `templates/`, `jinja2/` | Widget and form HTML templates (not Python). |

### Behaviour callers rely on (forms)
- **Field cleaning**: `Field.clean(value)` = `to_python` -> `validate` -> `run_validators`, raising `ValidationError`. Defaults: `required=True`, `widget` from `widget` class attr, `label=None`, `initial=None`, `help_text=""`, `disabled=False`, `localize=False`. Messages: `required`, `invalid`, etc. Empty values are `validators.EMPTY_VALUES` and the validators are skipped for them. `CharField.to_python` returns `empty_value` (`""`) for empties and strips by default (`strip=True`). `has_changed` compares initial vs data. Disabled fields use initial, ignoring submitted data.
- **Form lifecycle**: `Form(data=None, files=None, auto_id='id_%s', prefix, initial, error_class, label_suffix, empty_permitted, field_order, use_required_attribute, renderer)`. `is_bound` is `data is not None or files is not None`; unbound forms are never valid. `errors` triggers `full_clean()` once: `_clean_fields()` (per-field `clean`, then `clean_<name>()`), `_clean_form()` (`clean()`, whose result replaces `cleaned_data` if not `None`), `_post_clean()`. Fields that fail are removed from `cleaned_data`. `add_error(field, error)` accepts `None` for non-field errors (`NON_FIELD_ERRORS`, `"__all__"`). `empty_permitted` and unchanged `has_changed()` skip validation. Fields are deep-copied per instance (`base_fields` -> `fields`), so per-instance mutation is safe. Declared fields are collected in order by `DeclarativeFieldsMetaclass`, inherited from bases; setting an attribute to `None` removes an inherited field.
- **Formsets**: need a management form (`TOTAL_FORMS`, `INITIAL_FORMS`, `MIN_NUM_FORMS`, `MAX_NUM_FORMS`, with `prefix` default `"form"`); missing or invalid management data raises `ValidationError` ("ManagementForm data is missing or has been tampered with"). `formset_factory(form, extra=1, can_order, can_delete, max_num, min_num, validate_max, validate_min)`. The absolute max is `max_num + DEFAULT_MAX_NUM`. Deleted forms are excluded from validation; `non_form_errors()` holds the formset-level errors.
- **ModelForm**: `Meta.model`, `fields`, `exclude`, `widgets`, `labels`, `help_texts`, `error_messages`, `field_classes`, `localized_fields`. Without `fields` or `exclude`, a model `Meta` raises `ImproperlyConfigured`. `fields = '__all__'` is allowed. Only editable model fields are used; fields come from `Field.formfield()` (via `formfield_callback`) and are applied `limit_choices_to`. `_post_clean` runs `construct_instance` (copies `cleaned_data` to the instance, skipping fields absent from the submitted data that have defaults, and non-editable/AutoField fields), then `instance.full_clean(exclude=..., validate_unique=False)` and `validate_unique()`. `save(commit=True)` raises `ValueError` if the form has errors; with `commit=False` it sets `save_m2m`. `model_to_dict` gives initial values; many-to-many gives a list of instances.
- **ModelChoiceField**: `queryset`, `empty_label="---------"` (it is `None` when required with an initial value, and removed when `empty_label=None`), `to_field_name`. `clean` returns a model instance (or `None`) and raises `invalid_choice` if no match or a bad value type. `ModelMultipleChoiceField` returns a queryset (`.none()` if empty and not required), raises `invalid_list`/`invalid_pk_value`.
- **Model formsets / inline**: `BaseModelFormSet` returns `queryset` ordered by pk (when unordered), validates uniqueness across forms (`validate_unique`), and `save()` returns the changed objects; `BaseInlineFormSet` auto-adds an `InlineForeignKeyField` for the parent FK.
- **Widgets**: `render(name, value, attrs, renderer)`, `value_from_datadict(data, files, name)`, `value_omitted_from_data`, `format_value`, `use_required_attribute`, `is_hidden`, `needs_multipart_form`. `Media` objects combine with `+` and warn on ordering conflicts (`MediaOrderConflictWarning`). `MultiWidget.decompress` must be implemented by subclasses.

### Callers
Internal: `db/models/fields/*.formfield` imports `django.forms`. `django/forms/models.py` uses model `_meta`, `Field.formfield`, and `validate_unique`. Outside: `contrib/admin` (`options.py`, `helpers.py`, `checks.py`, `widgets.py`), `contrib/auth/forms.py`, `contrib/contenttypes/forms.py`, `contrib/postgres/forms`, `contrib/gis/forms`, `views/generic/edit.py` (`ModelFormMixin`), `django/test/testcases.py` (`assertFormError`), and templates that render forms.

## 3. Tests

Run from the repository root using the Django runner (not pytest); the `./t` wrapper provides the environment:

```
./t python tests/runtests.py forms_tests model_forms model_formsets inline_formsets
./t python tests/runtests.py model_fields field_deconstruction field_defaults field_subclassing
./t python tests/runtests.py model_forms.tests.ModelChoiceFieldTests   # one class
./t python tests/runtests.py --parallel 1 -v 2 model_fields.test_charfield
```

Relevant suites: `tests/forms_tests` (fields, widgets, forms, formsets, `tests.py`), `tests/model_forms`, `tests/model_formsets`, `tests/model_formsets_regress`, `tests/inline_formsets`, `tests/model_fields`, `tests/field_deconstruction`, `tests/field_defaults`, `tests/field_subclassing`, `tests/model_meta`, plus `tests/invalid_models_tests` for field checks, `tests/migrations` for `deconstruct`, and `tests/admin_widgets` for widgets. Image tests need Pillow and are skipped without it.
