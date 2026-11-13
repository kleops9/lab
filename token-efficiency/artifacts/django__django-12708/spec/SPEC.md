# Spec: `django/db/backends/base/`

The abstract database-backend layer. Concrete backends (`sqlite3`, `postgresql`, `mysql`, `oracle`, `dummy`, and GIS backends under `django/contrib/gis/db/backends/`) subclass these classes and override hooks. `__init__.py` is empty.

## Modules

| File | Main class | Purpose |
|---|---|---|
| `base.py` | `BaseDatabaseWrapper`, `NO_DB_ALIAS` | One database connection: lifecycle, cursors, transactions, savepoints, on-commit hooks, thread checks |
| `operations.py` | `BaseDatabaseOperations` | SQL-generation and value-adaptation differences (about 75 methods) |
| `features.py` | `BaseDatabaseFeatures` | Capability flags (`supports_*`, `can_*`, `has_*`) and a few `cached_property` probes |
| `schema.py` | `BaseDatabaseSchemaEditor` | DDL: create, alter and delete models, fields, indexes and constraints |
| `introspection.py` | `BaseDatabaseIntrospection`, `FieldInfo`, `TableInfo` | Reads the live schema |
| `creation.py` | `BaseDatabaseCreation` | Test database create, clone, destroy, serialize |
| `client.py` | `BaseDatabaseClient` | `runshell(parameters)` for `dbshell` |
| `validation.py` | `BaseDatabaseValidation` | System checks for backend-specific field problems |

## How they fit together

A backend's `DatabaseWrapper(BaseDatabaseWrapper)` sets the class attributes `client_class`, `creation_class`, `features_class`, `introspection_class`, `ops_class` and `SchemaEditorClass`. It may also set `validation_class`, which defaults to `BaseDatabaseValidation`. It also sets `vendor`, `display_name`, `data_types`, `data_types_suffix` and `data_type_check_constraints`.

`BaseDatabaseWrapper.__init__(settings_dict, alias=DEFAULT_DB_ALIAS)` instantiates each helper with the wrapper as its only argument. It exposes them as `.client`, `.creation`, `.features`, `.introspection`, `.ops` and `.validation`. `schema_editor(*args, **kwargs)` builds `SchemaEditorClass(self, ...)` and raises `NotImplementedError` if that class is `None`.

Helpers call back into the wrapper. Examples:
- Savepoints use `ops.savepoint_*_sql`.
- The schema editor uses `introspection.get_constraints`, `features.can_rollback_ddl` and `connection.cursor()`.
- Creation uses `_nodb_cursor`.

**Callers outside this directory**
- `django/db/__init__.py` and `django/db/utils.py` (`ConnectionHandler`) load `<engine>.base.DatabaseWrapper`.
- `django/db/transaction.py` (`atomic`) drives the savepoint, autocommit and rollback-flag API.
- `django/db/models/*` use `connection.ops`, `.features`, `.introspection` and `.schema_editor()`. This covers `sql/compiler.py`, `sql/query.py`, `fields/*`, `expressions.py`, `functions/*`, `lookups.py`, `query.py` and `base.py`.
- `django/db/migrations/` (executor, operations, recorder) uses `schema_editor()` and `introspection`.
- Management commands call these helpers:
  - `migrate`, `flush`, `sqlflush` and `sqlmigrate` use the schema editor and `ops.sql_flush`.
  - `dbshell` uses `client.runshell`.
  - `inspectdb` uses `introspection`.
  - `createcachetable` uses `schema_editor()` and `ops`.
- `django/test/runner.py` and `django/test/utils.py` use `creation`.
- `django/test/testcases.py` uses `features`, `ops` and `creation`.
- `django/core/checks/database.py` and `django/db/models/fields/__init__.py` use `validation`.
- `django/contrib/postgres/signals.py` imports `NO_DB_ALIAS`.

## `base.py` — `BaseDatabaseWrapper`

**Hooks backends must implement.** The base versions raise `NotImplementedError`:
- `get_connection_params`, `get_new_connection`, `init_connection_state`, `create_cursor`.
- `_set_autocommit`, `is_usable`.
- `_commit` and `_rollback` have defaults that call `self.connection.commit()` and `.rollback()` under `wrap_database_errors`. `_close` has a similar default.

**Connection**
- `connect()` is lazy. `ensure_connection()` connects if `self.connection is None`.
- `connect()` resets the transaction state (`in_atomic_block`, `savepoint_ids`, `needs_rollback` and so on). It computes `close_at` from `settings_dict['CONN_MAX_AGE']`. It sets autocommit from `settings_dict['AUTOCOMMIT']` and runs `init_connection_state`.
- `cursor()` returns a debug-wrapped cursor if `queries_logged` is true (`force_debug_cursor or settings.DEBUG`). Otherwise it returns a plain wrapped cursor. Cursors are wrapped in `utils.CursorWrapper` or `CursorDebugWrapper`.
- Cursor creation runs `validate_thread_sharing` and `ensure_connection`.
- `queries_log` is a `deque(maxlen=queries_limit)`, and the limit is 9000.
- `close()` cannot happen mid-transaction:
  - It calls `validate_thread_sharing`.
  - It clears `run_on_commit`.
  - If `in_atomic_block` is true, it sets `closed_in_transaction = True` and `needs_rollback = True`. Otherwise it closes the connection.
- `close_if_unusable_or_obsolete()` closes in three cases:
  - Autocommit differs from `settings_dict['AUTOCOMMIT']`.
  - `errors_occurred` is true and `is_usable()` is false.
  - `close_at` has passed.
- The `timezone` and `timezone_name` properties reflect `settings.USE_TZ` and `TIME_ZONE`. `check_settings` validates `TIME_ZONE`.
- `temporary_connection()` closes the connection afterwards only if it opened it.
- `_nodb_cursor()` makes a throwaway connection with `NAME=None` and alias `NO_DB_ALIAS`.
- `copy(alias=None)` builds a new wrapper from a deep copy of the settings.

**Transactions**
- `set_autocommit` raises `TransactionManagementError` inside an atomic block (`validate_no_atomic_block`). It then updates `self.autocommit`. When it switches autocommit on and `run_commit_hooks_on_set_autocommit_on` is set, it runs the commit hooks.
- `commit` and `rollback` call `validate_thread_sharing` and `validate_no_atomic_block`. They then reset `needs_rollback`, `run_on_commit` and `run_commit_hooks_on_set_autocommit_on`, and run the hooks after a successful commit. Rollback clears the hooks.
- `savepoint()` returns `None` if `_savepoint_allowed()` is false. That happens when `features.uses_savepoints` is false or autocommit is on. Otherwise it returns an id of the form `s<thread>_x<n>`.
- `savepoint_rollback(sid)` also drops hooks registered since that savepoint. `savepoint_commit(sid)` releases it. `clean_savepoints()` resets the counter.
- `get_rollback` and `set_rollback` read and write the `needs_rollback` flag. They raise `TransactionManagementError` outside an atomic block.
- `validate_no_broken_transaction()` raises if `needs_rollback` is true.
- `on_commit(func)` behaves in three ways:
  - Inside atomic: appends `(set(savepoint_ids), func)`.
  - In autocommit: runs `func` immediately.
  - In manual transaction mode: raises `TransactionManagementError`.
- `constraint_checks_disabled()` is a context manager. It calls `disable_constraint_checking()`, which returns a bool, and re-enables on exit only if that bool was true. `check_constraints` is a backend hook.

**Threads**
- `validate_thread_sharing()` raises `DatabaseError` if the current thread is not the creating thread and `allow_thread_sharing` is false. The count is changed with `inc_thread_sharing` and `dec_thread_sharing`.
- `@async_unsafe` guards `connect`, `cursor`, `commit`, `rollback`, `close` and the savepoint methods. In an async context it raises `SynchronousOnlyOperation`.

**Other**
- `execute_wrapper(wrapper)` is a context manager that pushes onto `execute_wrappers`. The wrapper is called as `wrapper(execute, sql, params, many, context)`.
- `prepare_database()` is a no-op hook.

## `operations.py`

`BaseDatabaseOperations(connection)`.
- **Class attributes:**
  - `integer_field_ranges`
  - `set_operators`
  - `cast_data_types`
  - `cast_char_field_without_max_length`
  - `PRECEDING`, `FOLLOWING`, `UNBOUNDED_*` and `CURRENT_ROW`
  - `explain_prefix`
  - `compiler_module`
- **Methods that raise `NotImplementedError`:** the date and time SQL builders (`date_extract_sql`, `date_trunc_sql`, `datetime_*`, `time_*`), `quote_name`, `regex_lookup`, `last_executed_query` (partly) and `sql_flush`.
- **Behaviour:** `compiler(name)` imports `compiler_module` lazily and caches. `integer_field_range(internal_type)` returns `(min, max)` from the table. `adapt_*_value` helpers convert Python values to DB parameters. `None` stays `None`, and `adapt_datetimefield_value` raises `ValueError` for aware datetimes when `USE_TZ` is false. `sql_flush` and `execute_sql_flush` implement `flush`. `savepoint_*_sql` produce `SAVEPOINT`, `RELEASE SAVEPOINT` and `ROLLBACK TO SAVEPOINT`. `check_expression_support` and `conditional_expression_supported_in_where_clause` are hooks. `window_frame_*` raise `NotSupportedError` for bad frames. `insert_statement` and `ignore_conflicts_suffix_sql` are used by bulk inserts.

## `features.py`

`BaseDatabaseFeatures(connection)` is mostly class-level booleans that backends override. Examples are `can_rollback_ddl`, `uses_savepoints`, `supports_transactions`, `supports_foreign_keys`, `supports_column_check_constraints`, `has_select_for_update*`, `supports_partial_indexes`, `supports_expression_indexes`-style flags, `allows_group_by_*`, `supports_timezones`, `interprets_empty_strings_as_nulls`, `can_return_columns_from_insert`, `supports_over_clause`, `django_test_skips` and `django_test_expected_failures`.

- `supports_transactions` is a `cached_property`. It probes by creating and rolling back a table.
- `supports_explaining_query_execution` and similar are `cached_property`.
- `check` code reads the flags with `getattr(features, name, False)` so unknown features default to unsupported.
- Test-only flags such as `test_db_allows_multiple_connections` and `supports_unspecified_pk` live here too.

## `schema.py` — `BaseDatabaseSchemaEditor`

Subclasses override the `sql_*` template strings (`sql_create_table`, `sql_alter_column_type`, `sql_create_index` and others).

**Usage and flags**
- Use it as a context manager. `__enter__` creates `deferred_sql`. If `atomic_migration` is true, it also enters `atomic`. `atomic_migration` is `features.can_rollback_ddl and atomic`. `__exit__` runs the deferred SQL only if there was no exception.
- `collect_sql=True` appends statements to `collected_sql`, with `quote_value`-substituted params, instead of executing them. That is how `sqlmigrate` works.
- `execute(sql, params=())` raises `TransactionManagementError` if called inside an atomic block on a backend that can't roll back DDL, unless `collect_sql` is set. It logs to the `django.db.backends.schema` logger.

**Public API**
- `create_model`, `delete_model`
- `add_field`, `remove_field`, `alter_field(model, old_field, new_field, strict=False)`
- `add_index`, `remove_index`, `add_constraint`, `remove_constraint`
- `alter_unique_together`, `alter_index_together`
- `alter_db_table`, `alter_db_tablespace`
- `remove_procedure`

**Behaviour**
- `alter_field` raises `ValueError` if either side has no `db_type` and isn't an M2M relation. It also raises if you swap between M2M and non-M2M, or add or remove `through=`. If both have custom `through` models it does nothing. If both have auto-created `through` models it calls `_alter_many_to_many`. Otherwise it calls `_alter_field`.
- `alter_*_together` take doubly nested iterables. They diff old and new as sets of tuples. `_delete_composed_index` raises `ValueError` unless **exactly one** matching constraint is found. Constraints and indexes declared in `Meta.constraints` and `Meta.indexes` are excluded from the match.
- `_constraint_names` introspects the live table with `introspection.get_constraints`. It filters on `unique`, `primary_key`, `index`, `check`, `foreign_key`, `type_` and `exclude`, and compares column lists after `identifier_converter`.
- `_create_index_name` makes names from table, columns and suffix. It truncates with a hash when longer than `ops.max_name_length()`.
- `_effective_default` and `effective_default` pick the default for column adds. It is `field.get_default()` or a blank-string or auto-now value when appropriate. `skip_default` lets backends omit it.
- FK creation is deferred to `deferred_sql` for model creation when `connection.features.supports_foreign_keys` is true.
- `_alter_field` is the large core. It drops and recreates FK, unique, index and check constraints, alters type, null and default, and renames columns and tables. Backends such as sqlite3 remake the table instead.

## `introspection.py`

`BaseDatabaseIntrospection(connection)` has a `data_types_reverse` dict and `get_field_type`. The `FieldInfo` namedtuple has these fields: name, type_code, display_size, internal_size, precision, scale, null_ok, default, collation. `TableInfo` is `(name, type)`, where type is `'t'` or `'v'`.

- **Working methods:** `table_names(cursor=None, include_views=False)`, `django_table_names(only_existing=False, include_views=True)`, `installed_models(tables)`, `sequence_list()` and `get_migratable_models()`.
- **Methods that raise `NotImplementedError`:** `get_table_list`, `get_table_description`, `get_sequences`, `get_relations`, `get_key_columns` and `get_constraints`.
- `get_primary_key_column` is built on `get_constraints`.
- `identifier_converter` is identity by default. Oracle overrides it to lowercase names.
- `get_constraints` must return `{name: {columns, primary_key, unique, foreign_key, check, index, orders, type, options}}`.

## `creation.py`

`BaseDatabaseCreation(connection)`.
- `create_test_db(verbosity=1, autoclobber=False, serialize=True, keepdb=False)`:
  - Creates the DB through `_create_test_db`. It closes the connection and rewrites `settings.DATABASES[alias]['NAME']` and `connection.settings_dict['NAME']` to the test name.
  - Runs `migrate` if `TEST['MIGRATE']` is true.
  - Serializes to `connection._test_serialized_contents` if `serialize` is true.
  - Runs `createcachetable` and returns the test DB name.
- `destroy_test_db(old_database_name=None, verbosity=1, keepdb=False, suffix=None)` closes the connection and drops the DB unless `keepdb` is set. It restores `NAME`.
- `clone_test_db(suffix, ...)` supports parallel test runs. `_clone_test_db` raises `NotImplementedError` in the base class.
- `set_as_test_mirror(primary_settings_dict)` sets `NAME` from the primary.
- `serialize_db_to_string` and `deserialize_db_from_string` dump and load all migratable models.
- `_get_test_db_name()` uses `TEST['NAME']` or `'test_' + NAME`.
- `_create_test_db` runs `CREATE DATABASE` through `_nodb_cursor`. If it fails and the DB already exists, it prompts unless `autoclobber` is true, and it re-raises (via `SystemExit`) if the user declines.
- `test_db_signature()` returns a tuple used to detect that two aliases share one test DB.

## `client.py`, `validation.py`

- `BaseDatabaseClient.executable_name` is `None`, and `runshell(parameters)` raises `NotImplementedError`.
- `BaseDatabaseValidation.check(**kwargs)` returns `[]`. `check_field(field, **kwargs)` calls the backend's optional `check_field_type(field, field_type)`. It skips related fields, fields whose model `required_db_features` are unsupported, and non-concrete fields.

## Tests

Run from the repo root via the project wrapper:

```
./t python tests/runtests.py backends.base
./t python tests/runtests.py backends schema introspection transactions transaction_hooks test_runner
./t python tests/runtests.py backends.base.test_base.<Class>.<test> -v 2
```

- `tests/backends/base/` holds `test_base.py`, `test_creation.py`, `test_features.py`, `test_introspection.py`, `test_operations.py` and `test_schema.py`.
- `tests/backends/tests.py` and `tests/backends/test_utils.py` hold more tests, and `tests/backends/test_ddl_references.py` holds DDL-reference tests.
- Other relevant suites are `tests/schema`, `tests/introspection`, `tests/transactions`, `tests/transaction_hooks`, `tests/test_runner`, `tests/delete_regress` and `tests/migrations`.
- The default test settings use SQLite, so vendor-specific tests are skipped.
