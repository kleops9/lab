# SPEC: `django/contrib/admin/` and `django/db/models/fields/`

Django 3.0 alpha. Paths are relative to the repo root.

## Part 1: `django/db/models/fields/` (model field types)

### Modules
- `__init__.py`: `Field` (base, subclasses `RegisterLookupMixin`), plus all concrete scalar fields: `AutoField`, `BigAutoField`, `SmallAutoField`, `BooleanField`, `NullBooleanField`, `CharField`, `TextField`, `SlugField`, `EmailField`, `URLField`, `CommaSeparatedIntegerField`, `DateField`, `DateTimeField`, `TimeField`, `DurationField`, `DecimalField`, `FloatField`, `IntegerField`, `BigIntegerField`, `SmallIntegerField`, `PositiveIntegerField`, `PositiveSmallIntegerField`, `IPAddressField`, `GenericIPAddressField`, `FilePathField`, `BinaryField`, `UUIDField`. Also the sentinel `NOT_PROVIDED` and `Empty`. Mixins: `DateTimeCheckMixin`, `PositiveIntegerRelDbTypeMixin`.
- `files.py`: `FileField`, `ImageField`, `FieldFile`, `ImageFieldFile`, and the descriptors `FileDescriptor` and `ImageFileDescriptor`.
- `related.py`: `RelatedField`, `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`. Helpers: `resolve_relation`, `lazy_related_operation`, `create_many_to_many_intermediary_model`.
- `reverse_related.py`: the reverse-side descriptors of a relation: `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`. These are what `field.remote_field` points to, and they are not `Field` subclasses.
- `related_descriptors.py`: the attribute descriptors installed on models: forward and reverse many-to-one and one-to-one, and many-to-many managers (`create_forward_many_to_many_manager` and similar).
- `related_lookups.py`: `RelatedExact`, `RelatedIn`, `RelatedLessThan` and similar, plus `get_normalized_value` and `MultiColSource`. They are registered on related fields for lookups.
- `mixins.py`: `FieldCacheMixin`, which caches related objects per instance (`get_cache_name`, `is_cached`, `get_cached_value`, `set_cached_value`, `delete_cached_value`).
- `proxy.py`: `OrderWrt`, the hidden `_order` field used by `order_with_respect_to`.

### How it fits together
- `django.db.models.__init__` re-exports these. `ModelBase` and `Options` (`django/db/models/base.py`, `options.py`) call `contribute_to_class(cls, name)` on each field. This sets `name`, `attname`, `column`, `model`, adds the field to `_meta`, and installs a descriptor on the class.
- Relation fields resolve string or lazy targets through `lazy_related_operation`, using `apps.lazy_model_operation`. `related_model` is only valid once the target model is loaded.
- Query code calls `get_lookup`, `get_transform`, `get_db_prep_value`, `get_db_prep_save`, `get_prep_value` and `get_col`.
- Schema editors and migrations call `db_type`, `db_parameters`, `deconstruct` and `clone`. `deconstruct()` returns `(name, path, args, kwargs)` and must reconstruct an equal field. The default `path` is shortened to `django.db.models.X`.
- Forms and serializers call `formfield()`, `value_from_object`, `value_to_string` and `to_python`. The admin calls `formfield()` through `formfield_for_dbfield`.

### Behaviour callers rely on
- `Field.__init__(verbose_name, name, primary_key, max_length, unique, blank, null, db_index, rel, default=NOT_PROVIDED, editable=True, serialize=True, ..., choices, help_text='', db_column, db_tablespace, auto_created, validators=(), error_messages)`.
  - `blank=False` and `null=False` by default.
  - Fields order by `creation_counter` (`auto_creation_counter` for implicit fields, which counts negatively). Equality and hash use `creation_counter`.
  - `has_default()` is true unless the default is `NOT_PROVIDED`. `get_default()` returns a callable's result, otherwise the value. With no default it returns `None` for null/non-string fields, and `''` when `empty_strings_allowed` is true and the backend does not interpret empty strings as NULL.
- `check()` returns a list of `checks.Error`/`Warning` objects (ids such as `fields.E***`). It does not raise. `clean()` and `validate()` raise `ValidationError`. A blank value skips validation when `blank=True`. A null value raises `null` when `null=False`, and `choices` are enforced.
- `AutoField` forces `blank=True`, and its check requires `primary_key=True`. `CharField` requires a positive integer `max_length` (check `fields.E120`). `DecimalField` requires `max_digits` and `decimal_places`. `DateField` with `auto_now` or `auto_now_add` sets `editable=False, blank=True`, and these options are mutually exclusive with `default`.
- `NullBooleanField` forces `null=True, blank=True`, and `BooleanField` forces `blank=True`.
- `ForeignKey`:
  - `on_delete` is required. `to_field` defaults to the target's pk. Its db column is `<name>_id`.
  - It always creates an index unless `db_constraint` or `db_index` says otherwise, and `related_name='+'` hides the reverse accessor.
  - `OneToOneField` is a `ForeignKey` with `unique=True`.
- `ManyToManyField` auto-creates a through model unless `through=` is given. It rejects `null`, and `unique` and `validators` are ignored with a warning. It cannot be saved before the instance has a pk (`ValueError`).
- `FileField` stores a name (a `CharField`-like column, default `max_length=100`) via `upload_to`, which is a string or callable, and `storage`. Access returns a `FieldFile`. Assigning a `File` saves it on `Model.save()` through `pre_save`. `ImageField` needs Pillow and updates `width_field`/`height_field`.
- Descriptors raise `RelatedObjectDoesNotExist` (subclass of `DoesNotExist` and `AttributeError`) when a non-null relation is empty.

## Part 2: `django/contrib/admin/`

### Modules
- `__init__.py`: public API (`site`, `register`, `autodiscover`, `ModelAdmin`, inlines, filters). `autodiscover()` imports each installed app's `admin` module. `apps.py` has `SimpleAdminConfig` (registers the checks in `ready()`) and `AdminConfig`, its subclass, which also calls `autodiscover()`.
- `sites.py`: `AdminSite`, the registry and the URL root. `site` is a `DefaultAdminSite` lazy object. `AlreadyRegistered` and `NotRegistered` are the registry errors.
  - Key methods: `register(model_or_iterable, admin_class=None, **options)`, `unregister`, `get_urls`, `admin_view(view, cacheable=False)` (permission check, CSRF and cache-control wrapper), `has_permission`, `each_context`, `login`, `logout`, `index`, `app_index`, `get_app_list`, `urls` property (returns `(urlpatterns, 'admin', self.name)`).
- `options.py`: `BaseModelAdmin`, `ModelAdmin`, `InlineModelAdmin`, `StackedInline` and `TabularInline`.
  - `ModelAdmin` holds the config attributes (`list_display`, `list_filter`, `search_fields`, `fields`, `fieldsets`, `readonly_fields`, `raw_id_fields`, `autocomplete_fields`, `inlines`, `actions`, and so on).
  - It also has the views: `changelist_view`, `add_view`, `change_view`, `delete_view`, `history_view`, and `changeform_view`, which wraps `_changeform_view` in a transaction.
  - The hooks include `get_queryset`, `get_form`, `save_model`, `save_formset`, `has_*_permission`, `message_user`, `log_addition`, `log_change` and `log_deletion`.
  - `formfield_for_dbfield` maps model fields to admin widgets through `FORMFIELD_FOR_DBFIELD_DEFAULTS`.
  - `get_content_type_for_model` is also here.
  - `IncorrectLookupParameters` is raised for bad lookups, and the changelist redirects to `?e=1`.
- `checks.py`: `ModelAdminChecks`, `InlineModelAdminChecks`, `BaseModelAdminChecks`, `check_admin_app` and `check_dependencies` (the `admin.E***` system checks). `AdminSite.check()` and `ModelAdmin.check()` run them. They are registered in `apps.py`.
- `views/main.py`: `ChangeList` builds the changelist queryset from `request.GET`, covering filters, search, ordering and pagination. Constants such as `ALL_VAR`, `ORDER_VAR` and `SEARCH_VAR` are defined here. `views/autocomplete.py` has `AutocompleteJsonView`. `views/decorators.py` has `staff_member_required`.
- `filters.py`: `ListFilter` and `SimpleListFilter` (user-defined). `FieldListFilter` is the base for field filters, and it has a class registry. `FieldListFilter.create` picks the first matching filter. Implementations: `RelatedFieldListFilter`, `RelatedOnlyFieldListFilter`, `BooleanFieldListFilter`, `ChoicesFieldListFilter`, `DateFieldListFilter` and `AllValuesFieldListFilter`.
- `helpers.py`: form rendering wrappers: `AdminForm`, `Fieldset`, `Fieldline`, `AdminField`, `AdminReadonlyField`, `InlineAdminFormSet`, `InlineAdminForm`, `AdminErrorList` and `ActionForm`.
- `utils.py`: `lookup_field`, `label_for_field`, `display_for_field`, `display_for_value`, `get_fields_from_path`, `reverse_field_path`, `lookup_needs_distinct`, `prepare_lookup_value`, `quote` and `unquote` (escape `/`, `_`, `:` and similar characters in pks for URLs), `flatten_fieldsets`, `get_deleted_objects`, `NestedObjects` (a `Collector`) and `construct_change_message`.
- `widgets.py`: admin widgets (`AdminDateWidget`, `AdminSplitDateTime`, `FilteredSelectMultiple`, `ForeignKeyRawIdWidget`, `ManyToManyRawIdWidget`, `RelatedFieldWidgetWrapper`, `AutocompleteSelect` and `AutocompleteSelectMultiple` via `AutocompleteMixin`, and others).
- `models.py`: `LogEntry` (table `django_admin_log`) and `LogEntryManager.log_action`. Action flags are `ADDITION`, `CHANGE` and `DELETION`. `get_change_message()` decodes the JSON `change_message`.
- `actions.py` has `delete_selected`, the default bulk action. `decorators.py` has `register` (used as `@admin.register(Model, site=...)`). `forms.py` has the admin login and password-change forms. `exceptions.py` has `DisallowedModelAdminLookup`, `DisallowedModelAdminToField`. Also `templatetags/` (`admin_list`, `admin_modify`, `admin_urls`, `log`, `base`), `templates/`, `static/`, `migrations/` and `locale/`.

### How it fits together
- A project's `urls.py` includes `admin.site.urls`. `AdminSite.get_urls` creates the URLs for each registered `ModelAdmin` (`model_admin.urls`), and wraps views in `admin_view`.
- `ModelAdmin` builds ModelForms (`django.forms.models`) and uses `ChangeList`, `helpers` and the templatetags to render. Related-field widgets are wrapped by `RelatedFieldWidgetWrapper`. Field info comes from `_meta`, so the admin depends on the `fields/` API (`remote_field`, `get_path_info`, `choices`, `flatchoices`).
- Other code that uses it inside Django: `contrib/auth/admin.py`, `contenttypes/admin.py`, `flatpages`, `redirects`, `sites`, `gis/admin` (subclasses `ModelAdmin`), `admindocs`, `auth/urls.py`, and `django/apps` (autodiscovery config).

### Behaviour callers rely on
- `register()` accepts a model or iterable. It raises `AlreadyRegistered` for duplicates and `ImproperlyConfigured` for abstract models. If `admin_class` is `None`, `ModelAdmin` is used. Extra `**options` build a subclass. `unregister()` raises `NotRegistered`.
- Permissions are checked per action (`has_add/change/delete/view_permission`). Views return 403 (`PermissionDenied`) or a redirect to login. A missing object redirects to the admin index with a message. `get_object` returns `None` for an invalid pk.
- Unknown filter or ordering lookups raise `IncorrectLookupParameters`, `DisallowedModelAdminLookup` or `DisallowedModelAdminToField` (400, `SuspiciousOperation`).
- Defaults: `list_per_page=100`, `list_max_show_all=200`, `empty_value_display='-'`, `save_on_top=False`. The `ordering` fallback always appends `-pk`.
- `LogEntry.object_id` is text, so `quote` and `unquote` encode pks in URLs.
- System checks run at `manage.py check`. Misconfiguration produces `admin.E*` errors and `admin.W*` warnings, never exceptions at import time.

## Running tests

Run from the repo root with `./t`, from `tests/`:

```
./t bash -c 'cd tests && python runtests.py admin_views admin_changelist admin_filters admin_inlines admin_widgets admin_checks admin_utils modeladmin admin_registration --parallel=1'
./t bash -c 'cd tests && python runtests.py model_fields field_deconstruction field_defaults many_to_many many_to_one one_to_one foreign_object'
```

The admin tests are in `tests/admin_*` and `tests/modeladmin`, and `tests/admin_views` is the biggest. The field tests are in `tests/model_fields`, `field_deconstruction`, `field_defaults`, `invalid_models_tests` and the relation test apps above. Selenium tests are skipped unless `--selenium` is passed. A single test can be run as `python runtests.py admin_views.tests.AdminViewBasicTest.test_x`.
