# Spec: `django/db/backends/base/` and `django/db/models/fields/`

`backends/base` defines the abstract database-backend API that concrete backends (`sqlite3`, `postgresql`, `mysql`, `oracle`, `dummy`) subclass. `models/fields` defines model fields, relations, descriptors and their lookups. Fields ask the connection how to store and convert values.

## 1. `django/db/backends/base/`

| File | Class | Purpose |
|---|---|---|
| `base.py` | `BaseDatabaseWrapper` | One connection per alias and thread (`django.db.connections[alias]`). |
| `features.py` | `BaseDatabaseFeatures` | Capability flags (`supports_*`, `can_*`, `has_*`), `minimum_database_version`, test skip tables. |
| `operations.py` | `BaseDatabaseOperations` | SQL fragments and value adaptation: `quote_name`, `limit_offset_sql`, `date_trunc_sql`, `bulk_insert_sql`, `sql_flush`, `adapt_*_value`, `get_db_converters`, `cast_data_types`, `integer_field_range`. |
| `schema.py` | `BaseDatabaseSchemaEditor` | DDL: models, fields, indexes, constraints. |
| `introspection.py` | `BaseDatabaseIntrospection` | Reads the live schema: `table_names`, `get_table_description`, `get_relations`, `get_constraints`, `sequence_list`. |
| `creation.py` | `BaseDatabaseCreation` | `create_test_db`, `clone_test_db`, `destroy_test_db`, DB serialization. |
| `client.py` | `BaseDatabaseClient` | `dbshell` (`runshell`, `settings_to_cmd_args_env`). |
| `validation.py` | `BaseDatabaseValidation` | Backend-specific field checks (`check`, `check_field`). |

Each backend has `DatabaseWrapper(BaseDatabaseWrapper)` in its own `base.py`. It sets `client_class`, `creation_class`, `features_class`, `introspection_class`, `ops_class` and `validation_class`; `__init__` instantiates them as `.client`, `.creation`, `.features`, `.introspection`, `.ops`, `.validation`. Class-level dicts `data_types`, `data_types_suffix` and `data_type_check_constraints` are keyed by a field's `get_internal_type()`. Backends also define `operators`, `pattern_ops`, `SchemaEditorClass`, `Database`, `vendor`.

### BaseDatabaseWrapper
- `__init__(settings_dict, alias)` is lazy: `connection` stays `None` until `ensure_connection()`, `cursor()` or `connect()`.
- Backends must implement `get_connection_params`, `get_new_connection`, `create_cursor`, `init_connection_state`, `_set_autocommit`, `is_usable`, `get_database_version`. The base versions raise `NotImplementedError`.
- `connect()` resets transaction state, computes `close_at` from `CONN_MAX_AGE`, applies `AUTOCOMMIT`, and sends `connection_created`.
- `cursor()` wraps driver exceptions into `django.db.utils` exceptions. It returns a logging cursor when `settings.DEBUG` or `force_debug_cursor` is set (`queries_log` is a deque capped at `queries_limit`, 9000).
- `set_autocommit` raises `TransactionManagementError` inside an atomic block. `commit`/`rollback` validate thread sharing and no-atomic-block, and clear savepoints and `run_on_commit`.
- `savepoint()` returns an id, or `None` if savepoints are unsupported or not in a transaction. `needs_rollback`/`set_rollback` implement the broken-transaction state; `validate_no_broken_transaction` raises `TransactionManagementError`.
- Connections are thread-bound; cross-thread use raises `DatabaseError` unless `inc_thread_sharing()` was called.
- `on_commit(func)` runs `func` at once outside a transaction. Inside one it queues it, and rollbacks discard it. `TestCase` runs hooks only under `captureOnCommitCallbacks(execute=True)`.
- `schema_editor()` raises `NotImplementedError` if `SchemaEditorClass` is `None`. `check_database_version_supported` raises `NotSupportedError` below `features.minimum_database_version`.
- `temporary_connection()`, `_nodb_cursor()` and `copy(alias=None)` are helpers for creation and tests.

### BaseDatabaseSchemaEditor
- Used as a context manager: `with connection.schema_editor() as editor`. `__init__(connection, collect_sql=False, atomic=True)`; with `collect_sql=True`, statements go to `collected_sql` instead of running.
- `__enter__` opens `atomic` if `atomic_migration` and `features.can_rollback_ddl`. `__exit__` runs `deferred_sql` (FKs, indexes) only if no exception occurred.
- `execute()` raises `TransactionManagementError` if `atomic_migration` is set but the connection is in autocommit.
- `sql_*` class attributes are SQL templates that backends override.
- `create_model` and `delete_model` handle auto-created M2M through tables.
- `add_field` skips the column for M2M and creates the through table for auto-created ones. It adds the column with a default, then drops the default (Django keeps no DB defaults). `_effective_default` is the field default; else `""`/`b""` for blank, non-null fields that allow empty strings; else the current time for `auto_now`/`auto_now_add`; else `None`.
- `alter_field(model, old, new, strict=False)` returns early if `_field_should_be_altered` is false. That check compares `deconstruct()` output minus non-DB attrs (`blank`, `db_column`, `editable`, `error_messages`, `help_text`, `limit_choices_to`, `on_delete`, `related_name`, `related_query_name`, `validators`, `verbose_name`), and the quoted column names. It raises `ValueError` if a non-relational field has a `None` `db_type`, or for M2M-to-non-M2M changes unless both are auto-created M2M. `_alter_field` drops and recreates FKs, indexes and unique/check constraints as needed. With `strict=True`, `_constraint_names` must find exactly one match, else `ValueError`.
- `_create_index_name` truncates and hashes to `ops.max_name_length()`.
- `django/db/backends/ddl_references.py` provides `Table`, `Columns`, `Statement`, which stay rewritable on rename.

## 2. `django/db/models/fields/`

| File | Contents |
|---|---|
| `__init__.py` | `Field`, `NOT_PROVIDED` and all scalar fields: `Boolean`, `Char`, `Text`, `Slug`, `Email`, `URL`, `Integer` (and Big/Small/Positive variants), `Float`, `Decimal`, `Date`, `DateTime`, `Time`, `Duration`, `UUID`, `Binary`, `FilePath`, `GenericIPAddress`, deprecated `NullBooleanField`, `IPAddressField`, `CommaSeparatedIntegerField`. Also `AutoField`, `BigAutoField`, `SmallAutoField` (`AutoFieldMeta` makes the latter two count as `AutoField` subclasses). |
| `mixins.py` | `FieldCacheMixin` (related-object cache in `instance._state.fields_cache`), `CheckFieldDefaultMixin` (warns on mutable defaults). |
| `files.py` | `FileField`, `ImageField`, `FieldFile`, `ImageFieldFile`, `FileDescriptor`, `ImageFileDescriptor`. |
| `json.py` | `JSONField`, `KeyTransform`, key lookups, `HasKey*`, `DataContains`, `ContainedBy`, `JSONExact`. |
| `related.py` | `RelatedField`, `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, `create_many_to_many_intermediary_model`, `resolve_relation`, `lazy_related_operation`. |
| `related_descriptors.py` | `ForwardManyToOneDescriptor`, `ForwardOneToOneDescriptor`, `ReverseOneToOneDescriptor`, `ReverseManyToOneDescriptor`, `ManyToManyDescriptor`, and the manager factories `create_reverse_many_to_one_manager` and `create_forward_many_to_many_manager`. |
| `reverse_related.py` | `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`: the `field.remote_field` objects, also the reverse side in `_meta`. |
| `related_lookups.py` | `RelatedIn`, `RelatedExact`, `RelatedLessThan` and similar, `MultiColSource`. They turn model instances into target-field values. |
| `proxy.py` | `OrderWrt`, the hidden field for `Meta.order_with_respect_to`. |

### Field contract
- Constructor defaults: `default=NOT_PROVIDED`, `null=False`, `blank=False`, `editable=True`, `serialize=True`, `unique=False`, `db_index=False`, `choices=None`, `validators=()`.
- `creation_counter` orders fields; auto-created ones use a negative `auto_creation_counter`. `__eq__`, `__lt__` and `__hash__` use the counter and the model, so fields of different models compare unequal.
- `contribute_to_class(cls, name)` calls `set_attributes_from_name` (`name`, `attname`, `column`, `verbose_name`), registers via `cls._meta.add_field`, installs a `DeferredAttribute`, and adds `get_FOO_display` when `choices` is set.
- `deconstruct()` returns `(name, path, args, kwargs)` with only non-default kwargs. Subclasses with new `__init__` args must override it. Migrations and `_field_should_be_altered` depend on it. `clone()` rebuilds the field from `deconstruct()`.
- Column type: `db_type(connection)` is `connection.data_types[get_internal_type()] % db_type_parameters`, or `None` if the key is missing (no column). `db_check` uses `data_type_check_constraints`. `db_parameters` returns `{"type", "check"}`. `rel_db_type` is what FKs use to match the target; `cast_db_type` and `db_type_suffix` also read backend tables.
- Values: `to_python` converts input and raises `ValidationError`. `get_prep_value` runs before the adapter and resolves lazy values. `get_db_prep_value(value, connection, prepared=False)` calls `get_prep_value` unless `prepared`. `get_db_prep_save` is used for writes. `get_db_converters(connection)` is for reads. `pre_save(instance, add)` is the hook used by `auto_now*` and `FileField`.
- `get_default()` returns the default (calling it if callable). With no default it returns `None` when the field is null and the DB does not treat `""` as NULL, or when `empty_strings_allowed` is false; otherwise `""`.
- `clean` runs `to_python`, `validate`, then `run_validators`. `validate` raises `ValidationError` with codes `invalid_choice`, `null` or `blank`.
- `check()` returns `checks.Error`/`Warning` items (`fields.E*`/`W*`), e.g. `CharField` without `max_length` is `fields.E120`. `_check_backend_specific_checks` calls `connection.validation.check_field`.
- `formfield()` builds the form field, passing `required`, `label`, `help_text`, `initial` and choices.

### Related fields
- Targets may be a class, `"app.Model"` or `"self"`, and are resolved lazily via the app registry (`lazy_related_operation`).
- `ForeignKey(to, on_delete, related_name, related_query_name, limit_choices_to, parent_link, to_field, db_constraint)`: `on_delete` is required. `db_constraint=False` skips the DB FK. The column is `<name>_id`, and its type comes from the target's `rel_db_type`. `OneToOneField` is a `ForeignKey` with `unique=True`.
- `ManyToManyField` has no column. If `through` is unset, an intermediary model is auto-created. `null` has no effect and triggers a warning. `related_name="+"` hides the reverse accessor.
- The forward descriptor caches the object via `FieldCacheMixin`. It raises `RelatedObjectDoesNotExist` (a `DoesNotExist` and `AttributeError`) for a missing non-null target, and `ValueError` for a wrong-class assignment. Reverse and M2M managers expose `add`, `remove`, `clear`, `set`, `create`, `get_or_create`, `update_or_create`.

### FileField / ImageField / JSONField
- `FileField(upload_to="", storage=None)` stores a path (varchar, `max_length=100`). The descriptor returns a `FieldFile`. `pre_save` commits uncommitted files to storage. `ImageField` adds `width_field`/`height_field` and needs Pillow.
- `JSONField(encoder=None, decoder=None)` uses native JSON or text depending on the DB. Check `fields.E180` fires when `features.supports_json_field` is false. `data__key` and `data__0` go through `KeyTransform`, with per-backend `as_sqlite`/`as_postgresql`/`as_mysql`/`as_oracle`. Python `None` is stored as JSON `null`; use `Value(None, JSONField())` for SQL NULL.

## 3. Callers

- **Migrations**: `django/db/migrations/operations/*`, `executor.py`, `recorder.py` and `loader.py` use `schema_editor()` (`create_model`, `add_field`, `alter_field`). Field `deconstruct()` output is serialized into migration files.
- **Management**: `migrate`, `flush` and `inspectdb` use introspection and `ops.sql_flush`.
- **ORM**: `models/sql/compiler.py`, `query.py` and `lookups.py` use `get_db_converters`, `ops.quote_name`, `limit_offset_sql`, `get_db_prep_*` and `connection.operators`. `models/base.py` calls `contribute_to_class`, `pre_save`, `get_db_prep_save`, `check`. `models/constraints.py` and `indexes.py` also use the schema editor.
- **Tests**: `django/test/utils.py` and `runner.py` call `creation.create_test_db`/`clone_test_db`/`destroy_test_db`.
- **Others**: `django/db/utils.py` loads backends and wraps exceptions. Forms and admin call `formfield`, `get_choices` and `value_from_object`. `contrib.postgres` and `contrib.gis` subclass `Field`, schema editors and operations.

## 4. Tests

Run from the repo root with Django's runner (SQLite by default; other-backend tests skip): `./t python tests/runtests.py model_fields --parallel 1`. Single test: `./t python tests/runtests.py schema.tests.SchemaTests.test_add_field`.

Relevant suites in `tests/`: `model_fields`, `field_deconstruction`, `invalid_models_tests`, `schema`, `backends` (including `backends/base`), `introspection`, `many_to_many`, `many_to_one`, `one_to_one`, `foreign_object`, `model_forms`, `migrations`, `inspectdb`, `db_utils`.
