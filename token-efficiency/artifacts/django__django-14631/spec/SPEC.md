# Specification: `django/forms/`

Form handling: declaring fields, validating submitted data, rendering HTML, and binding to models. `django/forms/__init__.py` re-exports `*` from boundfield, fields, forms, formsets, models, widgets, plus `ValidationError`. Public use is `from django import forms`. `renderers.py` and `utils.py` are NOT star-imported (import them by module path).

## Modules

| File | Purpose / main names |
|---|---|
| `fields.py` | `Field` base and all concrete fields. Validation/conversion of raw input to Python values. |
| `widgets.py` | `Widget` hierarchy (HTML rendering and extracting values from submitted data), plus `Media`, `MediaDefiningClass`, `media_property`. |
| `forms.py` | `BaseForm`, `Form`, `DeclarativeFieldsMetaclass`. |
| `boundfield.py` | `BoundField` (field + form + data), `BoundWidget` (one radio/checkbox sub-widget). |
| `formsets.py` | `BaseFormSet`, `ManagementForm`, `formset_factory`, `all_valid`. |
| `models.py` | Model integration: `ModelForm`, `ModelFormMetaclass`, `BaseModelForm`, `modelform_factory`, `fields_for_model`, `model_to_dict`, `construct_instance`, `BaseModelFormSet`, `modelformset_factory`, `BaseInlineFormSet`, `inlineformset_factory`, `ModelChoiceField`, `ModelMultipleChoiceField`, `ModelChoiceIterator`, `InlineForeignKeyField`. |
| `renderers.py` | Template renderers: `get_default_renderer()` (lru_cached, imports `settings.FORM_RENDERER`, default `django.forms.renderers.DjangoTemplates`), `BaseRenderer`, `DjangoTemplates`, `Jinja2`, `TemplatesSetting`. |
| `utils.py` | `ErrorList`, `ErrorDict`, `flatatt`, `pretty_name`, `from_current_timezone`, `to_current_timezone`. |
| `templates/django/forms/widgets/`, `jinja2/django/forms/widgets/` | Built-in widget templates (parallel Django and Jinja2 sets; keep in sync). |

Fields in `fields.py`: Char, Integer, Float, Decimal, Date, Time, DateTime, Duration, Regex, Email, File, Image, URL, Boolean, NullBoolean, Choice, TypedChoice, MultipleChoice, TypedMultipleChoice, Combo, MultiValue, FilePath, SplitDateTime, GenericIPAddress, Slug, UUID, JSON.

## How the pieces fit

- `Form` class creation: `DeclarativeFieldsMetaclass` pops `Field` attributes into `declared_fields`/`base_fields`, collecting along the MRO. Setting a inherited field name to `None` in a subclass removes it. `MediaDefiningClass` adds the `media` property. `ModelFormMetaclass` additionally builds fields from `Meta.model` via `fields_for_model` (which calls each model field's `formfield()`); declared fields override generated ones. It raises `ImproperlyConfigured` if `Meta.model` is set without `fields` or `exclude` (unless `fields='__all__'`), and `FieldError` if `Meta.fields` names unknown fields.
- `BaseForm.__init__` deep-copies `base_fields` into `self.fields` (so per-instance mutation is safe), applies `field_order`, and takes `renderer` (default `get_default_renderer()`). `form['name']` returns a cached `BoundField`; `KeyError` for unknown names. Iterating yields BoundFields.
- A `BoundField` ties `Field.widget` to the form's data/initial/prefix/auto_id; it renders via `Widget.render(name, value, attrs, renderer)`, which renders a template through the renderer.
- A formset builds forms via `_construct_form`, using `ManagementForm` for the `TOTAL_FORMS`/`INITIAL_FORMS`/`MIN_NUM_FORMS`/`MAX_NUM_FORMS` hidden fields. Model formsets and inline formsets subclass it.

## Callers outside `django/forms/`

- `django/db/models/fields/*` (`formfield()` methods return form fields), `django/conf/global_settings.py` (`FORM_RENDERER`), `django/views/generic/edit.py` (`FormMixin`/`ModelFormMixin`), `django/test/{signals,testcases}.py` (renderer cache clearing on setting change; `assertFormError`), `contrib/admin` (options, helpers, widgets, checks, views/main), `contrib/auth/forms.py`, `contrib/contenttypes`, `contrib/flatpages`, `contrib/postgres/forms`, `contrib/gis/forms`.

## Behaviour callers rely on

### Form
- **Bound vs unbound**: `is_bound = data is not None or files is not None`. Unbound forms: `errors` is empty, `is_valid()` is False, and `cleaned_data` is absent.
- **`full_clean()`** (lazy, triggered by `.errors`): sets `_errors = ErrorDict()`; if unbound, returns. Sets `cleaned_data = {}`. If `empty_permitted` and not `has_changed()`, skips validation. Otherwise runs `_clean_fields()`, `_clean_form()`, `_post_clean()` in that order.
- `_clean_fields`: for each field, uses the initial value if `disabled`, otherwise the widget-extracted data (`widget.value_from_datadict`; `FileField` also gets initial). It calls `field.clean`, stores in `cleaned_data`, then calls `clean_<name>()` if present (its return value replaces the stored value). `ValidationError` goes to `add_error(name, e)`.
- `clean()` may return a dict (replaces `cleaned_data`) or `None` (keeps it). A `ValidationError` there becomes a non-field error (key `NON_FIELD_ERRORS`, `'__all__'`).
- `add_error(field, error)`: `field=None` means non-field. A dict error with a non-None `field` raises `TypeError`. Naming an unknown field raises `ValueError`. It removes the field from `cleaned_data`.
- `has_changed()`/`changed_data` compare against initial (form `initial` overrides field `initial`; callable initials are evaluated). `disabled` fields never count as changed.
- `is_valid()` = `is_bound and not errors`. `has_error(field, code=None)`.
- Prefix: `add_prefix(name)` returns `prefix-name`. `auto_id` is `'id_%s'` by default, a string containing `%s`, `True` (uses the field name), or `False`/`None` (no ids).
- Rendering: `as_table/as_ul/as_p` use `_html_output`, so output is built in Python, not templates. Only widgets use the renderer. `hidden_fields()` and `visible_fields()` split by `is_hidden`.
- `is_multipart()` is True if any widget needs multipart. `media` merges widget media.

### Field
- Keyword-only constructor args: `required=True`, `widget`, `label`, `initial`, `help_text`, `error_messages`, `show_hidden_initial`, `validators`, `localize`, `disabled`, `label_suffix`.
- `clean(value)` = `to_python` → `validate` → `run_validators`. Empty values (`None, '', [], (), {}`) fail `validate` with code `required` if `required`. Errors are `ValidationError` with codes such as `required`, `invalid`, `max_length`.
- Fields are `deepcopy`-able (widgets and error messages are copied) because forms copy them per instance.
- `CharField` strips whitespace by default (`strip=True`) and maps empty to `empty_value=''`. Number fields honour `max_value`, `min_value`, `step_size` (if present in this version). `ChoiceField` validates membership, including grouped choices. `FileField.clean(data, initial)` handles clear/keep-initial semantics. `BooleanField` is required only meaning "must be True". `MultiValueField` uses a `MultiWidget` and `compress()` (subclasses implement it).

### Widgets
- `Widget.render(name, value, attrs=None, renderer=None)`; `value_from_datadict(data, files, name)`; `value_omitted_from_data` (used by `construct_instance` so model defaults apply when a key is absent; checkbox always counts as present-capable); `use_required_attribute`; `format_value`; `get_context`.
- `Media` merges lists topologically and emits `MediaOrderConflictWarning` on conflicts.

### Formsets
- Defaults: `extra=1`, `min_num=0`, `max_num=1000`, `absolute_max = max_num + 1000`. `formset_factory` raises `ValueError` if `max_num > absolute_max`. It returns a subclass named `<Form>FormSet`.
- Bound formsets read counts from the management form. The total is capped at `absolute_max` (DoS guard). A missing or invalid management form yields a non-form error with code `missing_management_form` (counts then default to 0). It no longer raises.
- `full_clean`: cleans each form. Forms marked for deletion (`can_delete` + `DELETE` field) are skipped for errors. It enforces `validate_max` (`too_many_forms`) and `validate_min` (`too_few_forms`), then calls `clean()`. Cross-form errors are stored in `non_form_errors()`.
- `is_valid()` requires every non-deleted form to be valid and no non-form errors. `ordered_forms` needs `can_order`. `empty_form` is an unbound prefixed form with `__prefix__`. `all_valid(formsets)` evaluates all formsets (no short circuit).

### Model forms
- `BaseModelForm.__init__(…, instance=None)`: creates `Meta.model()` if no instance. Initial is `model_to_dict(instance)` updated by `initial`.
- `_post_clean`: `construct_instance`, then `instance.full_clean(exclude=…)` (fields that failed or were excluded are skipped) and `validate_unique()`. Validation errors map back onto form fields. `save(commit=True)` raises `ValueError` if the form has errors. With `commit=False` it sets `save_m2m`.
- `construct_instance` skips non-editable fields, `AutoField`s, fields not in `cleaned_data`, and fields with a model default whose value was omitted from the data. It saves file fields last.
- `ModelChoiceField`: `queryset`, `empty_label`, `to_field_name`. An invalid pk gives `invalid_choice`. `ModelMultipleChoiceField` gives `invalid_list`, `invalid_pk_value`.
- Model formsets: `queryset` default is `model._default_manager`, ordered by pk if unordered. The pk hidden field is added by `add_fields`. Inline formsets filter by parent `instance` and use `InlineForeignKeyField`. `inlineformset_factory` raises `ValueError` if no unique FK exists (or if several exist and no `fk_name` is given).

### Renderers
- `render()` returns stripped output. `DjangoTemplates` and `Jinja2` use a private engine searching `django/forms/templates` (or `jinja2`) plus app dirs. `TemplatesSetting` defers to `settings.TEMPLATES`. `get_default_renderer` is cached, so tests that override `FORM_RENDERER` must clear it (done in `django/test/signals.py`).

### Utils
- `ErrorList` is a list of `ValidationError`s (or strings) with `error_class` CSS class (`errorlist`, plus `nonfield` or `nonform`). `as_ul`/`as_text`/`as_json`/`get_json_data`/`as_data`. Its `__str__` is HTML-safe. `ErrorDict` maps field name → `ErrorList`.
- `flatatt` renders attrs; `True` becomes a bare attribute and `False`/`None` are omitted.

## Tests

Tests live in `tests/forms_tests/` (fields, widgets, forms, formsets, templates), `tests/model_forms/`, `tests/model_formsets/`, `tests/model_formsets_regress/`, `tests/inline_formsets/`. Also relevant: `tests/generic_views`, `tests/admin_widgets`.

```
./t python tests/runtests.py forms_tests model_forms model_formsets inline_formsets
./t python tests/runtests.py forms_tests.tests.test_forms.FormsTestCase.test_empty_dict
./t python tests/runtests.py forms_tests.field_tests --parallel 1
```

`runtests.py` takes dotted labels and builds its own test settings (SQLite). Run it from the repo root.
