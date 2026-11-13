# Spec: DB backends (base, oracle, sqlite3) and model fields

Covers `django/db/backends/{base,oracle,sqlite3}/` and `django/db/models/fields/`.

## 1. How the pieces fit

A backend package (`django.db.backends.<name>`) exposes `base.DatabaseWrapper`.
`django/db/utils.py:ConnectionHandler` imports it by the `ENGINE` setting and
instantiates `DatabaseWrapper(settings_dict, alias)`. `django.db.connections[alias]`
returns it. The wrapper owns the DB-API connection and creates helper objects as
attributes (class attributes on the wrapper name the classes):

| Attribute | Class (base) | Purpose |
|---|---|---|
| `features` | `BaseDatabaseFeatures` | Capability flags (`can_rollback_ddl`, `supports_*`, `has_*`); tests and ORM branch on them. |
| `ops` | `BaseDatabaseOperations` | SQL fragments and value conversion (`quote_name`, `date_trunc_sql`, `limit_offset_sql`, `bulk_batch_size`, `get_db_converters`, `adapt_*_value`, `sql_flush`, `max_name_length`). |
| `introspection` | `BaseDatabaseIntrospection` | `table_names`, `get_table_description`, `get_relations`, `get_constraints`, `get_sequences`; used by `inspectdb` and schema editors. |
| `creation` | `BaseDatabaseCreation` | `create_test_db`, `destroy_test_db`, `serialize_db_to_string`, `clone_test_db`. |
| `client` | `BaseDatabaseClient` | `dbshell` runner. |
| `validation` | `BaseDatabaseValidation` | `check()` and `check_field()` for system checks (e.g. `max_length`). |
| `schema_editor()` | `BaseDatabaseSchemaEditor` | DDL generation (see §3). |

Backends subclass each of these. Subclasses override only differences; base
methods raise `NotImplementedError` or hold standard-SQL defaults.

**Callers outside:** `django/db/models/sql/compiler.py` and `query.py` (use `ops`, `features`, `connection.cursor()`), `django/db/models/query.py`, `django/db/migrations/` (executor and operations use `schema_editor`; autodetector uses field `deconstruct()`), `django/db/transaction.py` (uses wrapper `atomic`/savepoint API), `django/core/management/commands/{migrate,inspectdb,flush,dbshell,sqlmigrate}`, `django/core/checks/database.py`, `django/test/` (runner and `TestCase` use `creation`, `features`, `check_constraints`), `django/contrib/gis` and `postgres` (subclass these classes).

Fields are used by `django/db/models/base.py` (`Model`, `Options` call `contribute_to_class`, `get_default`, `pre_save`, `attname`/`column`), `models/lookups.py` and `expressions.py` (`output_field`, `get_db_prep_value`), `django/forms` (`formfield`), `django/core/serializers`, and `django/contrib/admin`.

## 2. `django/db/backends/base/`

- `base.py` — `BaseDatabaseWrapper`. Holds `settings_dict`, `alias`, lazily-created `connection`, `queries_log` (deque, maxlen 9000), transaction state (`autocommit`, `in_atomic_block`, `savepoint_ids`, `needs_rollback`, `run_on_commit`, `commit_on_exit`), `execute_wrappers`.
  - Template methods to implement: `get_connection_params`, `get_new_connection`, `init_connection_state`, `create_cursor`, `_set_autocommit`, `is_usable`, `get_database_version`.
  - `connect()` resets state and applies `AUTOCOMMIT`, `TIME_ZONE`; `ensure_connection()` connects if needed. `cursor()` returns a debug-wrapped cursor when `DEBUG`/`force_debug_cursor`. Connections are per-thread: use from another thread raises `DatabaseError` unless `allow_thread_sharing`.
  - `commit`/`rollback`/`savepoint*` validate thread and refuse inside a broken atomic block (`TransactionManagementError`). `validate_no_atomic_block`, `validate_no_broken_transaction` raise `TransactionManagementError`. `on_commit(func)` runs immediately in autocommit, else queued; raises if `needs_rollback`.
  - `close_if_unusable_or_obsolete` honours `CONN_MAX_AGE` and `CONN_HEALTH_CHECKS`.  - `wrap_database_errors` maps driver exceptions to `django.db.utils` exceptions via `DatabaseErrorWrapper`.
  - `timezone_constructor`, `timezone` / `timezone_name` properties follow `USE_TZ` and `TIME_ZONE`.
- `features.py` — `BaseDatabaseFeatures`: ~150 class-level flags with defaults (e.g. `supports_transactions` is a cached property that probes the DB; `can_rollback_ddl=False`; `max_query_params=None`); `django_test_skips` and `django_test_expected_failures` dicts keyed by dotted test paths.
- `operations.py` — `BaseDatabaseOperations`. Holds `compiler(name)` (imports `compiler_module`, default `django.db.models.sql.compiler`), `integer_field_ranges`, `cast_data_types`, `set_operators`, `explain_prefix`. Value adaptation: `adapt_datefield_value` etc. return `None` for `None`, else `str(value)`/ISO. `bulk_batch_size` default returns `len(objs)`. `sql_flush` is abstract; `execute_sql_flush` runs it atomically. Unimplemented hooks raise `NotImplementedError`.
- `schema.py` — see §3.
- `introspection.py` — `BaseDatabaseIntrospection`, plus `TableInfo` and `FieldInfo` namedtuples. `identifier_converter` normalises names; `django_table_names(only_existing, include_views)` and `installed_models` filter by managed models. Abstract methods raise `NotImplementedError`.
- `creation.py` — `BaseDatabaseCreation`. `create_test_db` makes the test DB (name from `TEST["NAME"]` or `test_<NAME>`), runs `migrate` (unless `TEST["MIGRATE"]` is False), serialises data when `serialize=True`, and returns the name. `_create_test_db` and `_destroy_test_db` do the SQL. `clone_test_db` for parallel tests needs `_clone_test_db`.
- `client.py`, `validation.py` — thin; `runshell` is abstract, `check_field` returns `[]`.

## 3. Schema editor (`base/schema.py`)

`BaseDatabaseSchemaEditor(connection, collect_sql=False, atomic=True)` is a context manager. `__enter__` begins `atomic` (only if `features.can_rollback_ddl` and `atomic`) and resets `deferred_sql`; a clean `__exit__` runs deferred SQL (FK and index creation). With `collect_sql=True` statements go to `collected_sql` instead of being run (used by `sqlmigrate`).

Public API: `create_model`, `delete_model`, `add_field`, `remove_field`, `alter_field(model, old, new, strict=False)`, `alter_db_table`, `alter_db_tablespace`, `alter_unique_together`, `alter_index_together`, `add_index`/`remove_index`, `add_constraint`/`remove_constraint`, `add_/remove_/rename_index`, `execute`, `quote_value` (abstract), `column_sql`, `skip_default`, `prepare_default`.

Behaviour callers rely on:
- SQL is built from `sql_*` class templates (e.g. `sql_create_table`); subclasses replace the templates.
- `alter_field` validates: both fields need a `db_type` (or both be auto-created M2M with a through); otherwise `ValueError`. If `_field_should_be_altered` is false it is a no-op.
- Column definitions come from `field.db_parameters(connection)` (`type`, `check`).
- Field defaults are only emitted as `DEFAULT` for the add, then dropped (`effective_default`), unless `skip_default`.
- `_constraint_names` introspects the real DB to find constraint names; `strict=True` raises `ValueError` if the count isn't exactly one.
- `_alter_field` drops and recreates FK constraints around type/unique changes.

## 4. SQLite (`sqlite3/`)

- `base.py` — `DatabaseWrapper` (vendor `sqlite`). `data_types`, `data_types_suffix`, `operators`, `pattern_ops`. `get_connection_params` requires `NAME` (`ImproperlyConfigured`) and sets `detect_types` and `check_same_thread=False` and `uri=True`; `get_new_connection` registers adapters/converters and the Python functions in `_functions.register`, enables `PRAGMA foreign_keys`. `disable_constraint_checking()` returns `True` only if FKs are off after the pragma; `check_constraints` runs `PRAGMA foreign_key_check` and raises `IntegrityError` listing violations. `SQLiteCursorWrapper` converts `%s` to `?` and rejects `%` misuse.- `_functions.py` — Python implementations registered as SQL functions (date/time trunc/extract with tz conversion, `REGEXP`, math, hashes, `django_format_dtdelta`, aggregates `STDDEV_*`/`VAR_*` via `ListAggregate`).- `features.py` — flags (`can_rollback_ddl=True`, `max_query_params=999`), `django_test_skips`, and cached properties probing the SQLite version/build (`supports_json_field`).
- `operations.py` — `DatabaseOperations`: `bulk_batch_size` respects the 999-variable limit; `quote_name` wraps in `"…"` unless already quoted; `sql_flush` uses `DELETE FROM`; `check_expression_support` rejects unsupported aggregates (e.g. `Sum` on date/time fields → `NotSupportedError`); `get_db_converters` per internal type; `combine_duration_expression` goes through `django_format_dtdelta`.
- `schema.py` — `DatabaseSchemaEditor`. `__enter__` raises `NotSupportedError` if foreign key checking can't be disabled (i.e. inside an atomic block). `__exit__` runs `check_constraints` then re-enables FK enforcement. `quote_value` emulates literal quoting (bool→int, bytes→`X'hex'`, other types `ValueError`). Most `alter_field` calls rebuild the table via `_remake_table` (create `new__<table>`, copy rows, drop, rename). Direct `ALTER TABLE` is used only for simple renames, adds of nullable columns, and drops where safe. Renaming a column referenced by an FK inside an atomic block raises `NotSupportedError`.
- `introspection.py` — type mapping via `FlexibleFieldLookupDict`; parses `sqlite_master` SQL for constraints. `creation.py` — in-memory test DBs use a shared-cache URI (`file:memorydb_<alias>?mode=memory&cache=shared`); an existing file needs `autoclobber`. `client.py` — runs `sqlite3 <NAME>`.

## 5. Oracle (`oracle/`)

Needs `cx_Oracle` (`ImproperlyConfigured` otherwise); `base.py:_setup_environment` forces `NLS_*`.
- `base.py` — `DatabaseWrapper` (vendor `oracle`): `data_types` (`NUMBER(11)`, `NVARCHAR2`, `NCLOB`, `BLOB` ...), `data_type_check_constraints`, `operators` (lazy via `_UninitializedOperatorsDescriptor`, depends on `_standard_operators` vs `_likec_operators`), `pattern_ops`. `get_connection_params` uses `utils.dsn`. `init_connection_state` sets session NLS formats. `check_constraints`, `is_usable` (`SELECT 1 FROM DUAL`). `FormatStylePlaceholderCursor` converts `%s` to `:arg0…`, strips trailing `;`, wraps params in `OracleParam` (empty strings become NULL, bool→int, str→`NCLOB` when long) and `VariableWrapper`; `wrap_oracle_errors` rewrites ORA-02091/02290 style errors into `IntegrityError`.
- `features.py` — `interprets_empty_strings_as_nulls=True`, `has_select_for_update_skip_locked`, `supports_sequence_reset=False`, `max_query_params=2**16-1`, `supports_transactions=True`, `can_rollback_ddl=False`.
- `operations.py` — `DatabaseOperations`: `quote_name` upper-cases and truncates to `max_name_length()` (30) via `truncate_name`, and escapes `%`; `limit_offset_sql` uses `OFFSET … FETCH`; `bulk_insert_sql` uses `UNION ALL`/`INSERT ALL`; `sql_flush` uses `DELETE` plus sequence reset PL/SQL; `convert_*_value` converters map `""`-as-NULL back for text; `last_insert_id`, `fetch_returned_insert_columns` use `RETURNING INTO` with `InsertVar`.
- `schema.py` — `DatabaseSchemaEditor`: `alter_field` catches `ORA-22858`/`ORA-22859` and runs `_alter_field_type_workaround` (add temp column, copy, drop, rename); NULL/NOT NULL changes ignore ORA-01451/01442; `prepare_default`/`quote_value` escape strings; `_generate_temp_name` hashes long identifiers.
- `introspection.py` — queries `user_tab_cols`, `user_constraints`. `creation.py` — creates test tablespaces and user; prompts unless `autoclobber`. `utils.py` — `dsn`, `InsertVar`, `Oracle_datetime`, `BulkInsertMapper`. `validation.py` — `check_field` warns `fields.W162` for `db_index` on LOB types; `client.py` runs `sqlplus`.

## 6. Model fields (`django/db/models/fields/`)

- `__init__.py` — `Field` (base; `creation_counter`, `auto_creation_counter`, `empty_strings_allowed`, `empty_values`, `default_validators`, `default_error_messages`) and concrete types (`AutoField`, `BigAutoField`, `BooleanField`, `CharField`, `DateField`, `DateTimeField`, `DecimalField`, `DurationField`, `EmailField`, `FilePathField`, `FloatField`, `IntegerField`, `GenericIPAddressField`, `SlugField`, `TextField`, `TimeField`, `URLField`, `BinaryField`, `UUIDField`, positive-integer variants). `NOT_PROVIDED` is the "no default" sentinel.
- `files.py` — `FileField`, `ImageField`, `FieldFile`. `json.py` — `JSONField`, `KeyTransform` and lookups. `related.py` — `ForeignKey`, `OneToOneField`, `ManyToManyField`, `ForeignObject`, `RelatedField`. `reverse_related.py` — `*Rel` classes. `related_descriptors.py` — descriptors and related managers. `related_lookups.py` — `Related*` lookups. `mixins.py` — `FieldCacheMixin`, `CheckFieldDefaultMixin`. `proxy.py` — `OrderWrt`.

Contracts:
- `Field.__init__` defaults: `null=False`, `blank=False`, `default=NOT_PROVIDED`, `editable=True`, `serialize=True`, `unique=False`, `db_index=False`; `primary_key=True` is stored but `null` stays False. Fields compare/hash by `creation_counter` (and model once bound).
- `deconstruct()` returns `(name, path, args, kwargs)` listing only non-default kwargs; `clone()` rebuilds from it. Migrations depend on this, so a new constructor argument must be reflected in `deconstruct`.
- `contribute_to_class` sets `name`, `attname`, `column`, `model`, registers in `_meta`, adds `get_FOO_display` for choices.
- `get_default()` calls a callable default, else returns the value; with no default returns `None` if `null` or empty strings aren't allowed/are DB-nulled, else `""`.
- `to_python` raises `ValidationError` (codes such as `invalid`) on bad values. `clean = to_python + validate + run_validators`. `validate` raises `invalid_choice`, `null`, `blank`. `get_prep_value` → Python value for lookups; `get_db_prep_value` → backend-adapted (via `connection.ops`); `get_db_prep_save` for writes. `from_db_value` is optional and applied after DB converters.
- `db_type(connection)` formats `connection.data_types[get_internal_type()]` with `self.__dict__`, returns `None` for virtual fields; `rel_db_type` is used by FKs (positive and auto fields map to their integer equivalents).
- `check()` returns a list of `checks.Error`/`Warning` with ids `fields.E…`/`W…`: e.g. `CharField` without a positive int `max_length` is `fields.E120`; `DecimalField` requires `max_digits`/`decimal_places`; `null=True` on `ManyToManyField` is `fields.W340`.
- `ForeignKey` defaults: `db_constraint=True`, `on_delete` is required (TypeError if missing), `to_field` defaults to target PK, `related_name="+"` hides the reverse accessor; `ManyToManyField` auto-creates the through model via `create_many_to_many_intermediary_model` using `lazy_related_operation` once both models are loaded; string `to` values resolve lazily via `resolve_relation`.
- `JSONField`: encoder/decoder optional; stores `None` as SQL NULL, but `Value(None)` is JSON `null`; requires `features.supports_json_field` (else `fields.E180`). `FileField` stores a path string (default `max_length=100`) and saves in `pre_save`; `ImageField` needs Pillow.

## 7. Tests

Run from the repo root with `./t`:

- Whole areas: `./t python tests/runtests.py backends model_fields schema introspection inspectdb invalid_models_tests --parallel 1`
- A single test: `./t python tests/runtests.py model_fields.test_charfield.TestCharField.test_max_length_passed_to_formfield`
- Backend tests: `tests/backends/{base,sqlite,oracle}/`. Default settings are `tests/test_sqlite.py` (in-memory SQLite), so Oracle tests are skipped unless you pass an Oracle `--settings=<module>`.
- Also relevant: `field_deconstruction`, `foreign_object`, `many_to_many`, `migrations`.
