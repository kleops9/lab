# Spec: `django/db/backends/base/`

This package defines the abstract base classes that every Django database backend (`sqlite3`, `postgresql`, `mysql`, `oracle`, `dummy`, and third-party ones) subclasses. The base classes hold the backend-independent logic. They also hold hook methods and default SQL templates that backends override. `__init__.py` is empty.

## Modules

| File | Main class | Purpose |
|---|---|---|
| `base.py` | `BaseDatabaseWrapper`, `timezone_constructor` | Connection, cursor, transaction and savepoint lifecycle |
| `operations.py` | `BaseDatabaseOperations` | SQL fragments, value adaptation and backend quirks |
| `features.py` | `BaseDatabaseFeatures` | Capability flags |
| `schema.py` | `BaseDatabaseSchemaEditor` | DDL generation and execution |
| `introspection.py` | `BaseDatabaseIntrospection` | Reading the live database schema |
| `creation.py` | `BaseDatabaseCreation` | Creating, cloning and destroying test databases |
| `client.py` | `BaseDatabaseClient` | Launching the CLI shell (`dbshell`) |
| `validation.py` | `BaseDatabaseValidation` | System checks for fields |

### base.py: `BaseDatabaseWrapper(settings_dict, alias=DEFAULT_DB_ALIAS)`

A subclass is named `DatabaseWrapper` and lives in `<backend>/base.py`. It sets these class attributes:
- `vendor`, `display_name`
- `data_types`, `data_types_suffix`, `data_type_check_constraints`
- `SchemaEditorClass`
- `client_class`, `creation_class`, `features_class`, `introspection_class`, `ops_class`. All five default to `None`, so `__init__` fails if a subclass omits one.
- `validation_class`, which defaults to `BaseDatabaseValidation`.

`__init__` instantiates the five helpers as `self.client`, `.creation`, `.features`, `.introspection` and `.ops`. It also instantiates `self.validation`. Each helper takes the wrapper as its only argument.

Hooks a backend must implement (the base raises `NotImplementedError`):
- `get_connection_params`
- `get_new_connection`
- `create_cursor`
- `_set_autocommit`
- `get_database_version`

Optional hooks:
- `init_connection_state`. The base version runs `check_database_version_supported` once per alias, tracked in the module global `RAN_DB_VERSION_CHECK`. It raises `NotSupportedError` if the version is below `features.minimum_database_version`.
- `is_usable`
- `disable_constraint_checking` and `enable_constraint_checking`
- `check_constraints`
- `prepare_database`
- `chunked_cursor`
- `_start_transaction_under_autocommit`. It is looked up with `hasattr`, and sqlite uses it.

Connection flow:
1. `cursor()` is `@async_unsafe`. It calls `_cursor()`.
2. `_cursor()` runs `close_if_health_check_failed`, then `ensure_connection`, then `create_cursor`.
3. The result is wrapped by `_prepare_cursor`, which calls `validate_thread_sharing` and then wraps with `CursorDebugWrapper` if `queries_logged` is true, otherwise `CursorWrapper`.
4. `queries_logged` is `force_debug_cursor or settings.DEBUG`.
5. `queries_log` is a `deque` bounded by `queries_limit` (9000).

`connect()` does the following:
- It calls `check_settings`. This raises `ImproperlyConfigured` if `TIME_ZONE` is set while `USE_TZ` is False.
- It resets the transaction state: `in_atomic_block`, `savepoint_ids`, `atomic_blocks`, `needs_rollback`.
- It computes `close_at` from `CONN_MAX_AGE`, where `None` means never. It reads `CONN_HEALTH_CHECKS`.
- It opens the connection, calls `set_autocommit(settings_dict["AUTOCOMMIT"])` and `init_connection_state`, and sends the `connection_created` signal.
- It clears `run_on_commit`.

All driver exceptions are translated by `wrap_database_errors`, which is a `DatabaseErrorWrapper`.

Transactions:
- `commit` and `rollback` call `validate_thread_sharing` and `validate_no_atomic_block`. This raises `TransactionManagementError` inside `atomic`.
- `set_autocommit` also raises inside `atomic`. If `autocommit` is True and `run_commit_hooks_on_set_autocommit_on` is set, it runs the `on_commit` hooks.
- `get_rollback` and `set_rollback` raise `TransactionManagementError` outside `atomic`.
- `validate_no_broken_transaction` raises if `needs_rollback` is set.

Savepoints:
- `savepoint`, `savepoint_rollback` and `savepoint_commit` silently do nothing unless `features.uses_savepoints` is true and autocommit is off. `savepoint` then returns `None`.
- Ids look like `s<thread>_x<N>`.
- `savepoint_rollback` drops `on_commit` callbacks that were registered under that savepoint.

`on_commit(func)`:
- It raises `TypeError` if `func` is not callable.
- Inside `atomic`, it queues `(set(savepoint_ids), func)`.
- In autocommit mode outside `atomic`, it runs `func` immediately.
- In manual transaction management (autocommit off, not in `atomic`), it raises `TransactionManagementError`.

`close()`:
- It always clears `run_on_commit`.
- If called inside `atomic`, it sets `closed_in_transaction` and `needs_rollback`, and keeps `self.connection`.
- It does not call `validate_no_atomic_block`.

`close_if_unusable_or_obsolete` closes the connection in three cases:
- autocommit differs from the settings value;
- `errors_occurred` is set and `is_usable()` is false;
- `close_at` has passed.

Thread safety:
- A wrapper is bound to its creating thread.
- `validate_thread_sharing` raises `DatabaseError` from any other thread unless `inc_thread_sharing()` was called.
- `dec_thread_sharing` raises `RuntimeError` if the count is already zero.

Other members:
- `temporary_connection` closes the connection only if it opened it.
- `_nodb_cursor` opens a second wrapper with `NAME=None` and alias `NO_DB_ALIAS`.
- `schema_editor(*a, **kw)` returns `SchemaEditorClass(self, ...)`. It raises `NotImplementedError` if that is `None`.
- `execute_wrapper` pushes onto the `execute_wrappers` stack. `copy(alias=None)` returns a deep copy.

### operations.py: `BaseDatabaseOperations(connection)`

- It builds the SQL pieces that the ORM compiler and expressions use.
- Many methods raise `NotImplementedError` and must be overridden by a backend. Examples: `date_extract_sql`, `date_trunc_sql`, `datetime_*_sql`, `time_*_sql`, `quote_name`, `sql_flush`, `set_time_zone_sql`, `subtract_temporals`, `explain_query_prefix`.
- The `adapt_*_value` methods convert Python values to database parameters:
  - They return `None` for `None` or `""` on dates and times.
  - They raise `ValueError` for timezone-aware datetimes or times when `USE_TZ` is false or the backend lacks tz support.
- `compiler(name)` imports `compiler_module` lazily.
- `sql_flush` builds the statements that `execute_sql_flush` runs inside `transaction.atomic`.

### features.py: `BaseDatabaseFeatures(connection)`

- It holds plain class-attribute booleans and values with conservative defaults. Backends override them. Examples: `minimum_database_version`, `can_rollback_ddl`, `supports_foreign_keys`, `uses_savepoints`, `supports_transactions`, `has_native_*`.
- There are also `django_test_skips` and `django_test_expected_failures` (dicts of `{reason: {test dotted names}}`). `creation.mark_expected_failures_and_skips` consumes them.

### schema.py: `BaseDatabaseSchemaEditor(connection, collect_sql=False, atomic=True)`

- It is a context manager. `__enter__` creates `deferred_sql` and opens `atomic(alias)` if `connection.features.can_rollback_ddl and atomic`. `__exit__` runs `deferred_sql` only if no exception occurred.
- `execute(sql, params=())`:
  - It raises `TransactionManagementError` if the connection is in an atomic block and `can_rollback_ddl` is false, unless `collect_sql` is set.
  - With `collect_sql`, it appends the interpolated SQL to `collected_sql` (a list of strings ending in `;`) instead of running it.
- Per-backend SQL is built from the class-level `sql_*` templates, which use `%(name)s` placeholders. Subclasses override the templates.
- Public operations used by migrations and tests:
  - `create_model`, `delete_model`
  - `add_field`, `remove_field`, `alter_field(model, old_field, new_field, strict=False)`
  - `alter_unique_together`, `alter_index_together`, `alter_db_table`, `alter_db_tablespace`
  - `add_index`, `remove_index`, `rename_index`, `add_constraint`, `remove_constraint`
  - `remove_procedure`
- `alter_field` returns early if `_field_should_be_altered` is false. It then dispatches:
  - Both types `None` and both auto-created `through` models: `_alter_many_to_many`.
  - Both types `None` and both have explicit `through` models: no-op.
  - Otherwise it raises `ValueError`. This covers a field with no `db_type` and incompatible M2M changes.
  - Normal columns go to `_alter_field`.
  - `strict=True` raises `ValueError` when the number of introspected constraints for the old column is not exactly one.
- `table_sql` and `column_sql` build definitions. Foreign keys, `unique_together` and some indexes are pushed to `deferred_sql`.
- Helpers: `quote_value` (abstract), `effective_default`, `prepare_default`, `_constraint_names` (introspects), and `_create_*_sql`/`_delete_*_sql` (use `ddl_references`).
- Module helpers `_is_relevant_relation`, `_all_related_fields` and `_related_non_m2m_objects` find relations to rewrite when altering referenced fields.

### introspection.py: `BaseDatabaseIntrospection(connection)`

- Concrete helpers:
  - `table_names`
  - `django_table_names(only_existing=False, include_views=True)`
  - `installed_models`
  - `get_migratable_models`
  - `sequence_list`
- Backend hooks that raise `NotImplementedError` in the base:
  - `get_table_list`
  - `get_table_description`
  - `get_sequences`
  - `get_relations`
  - `get_constraints`
  - `get_primary_key_column`. This one has a default that goes via `get_constraints`.
- `data_types_reverse` maps driver type codes to Field names. `get_field_type` looks them up.
- `identifier_converter` is the identity in the base.
- `TableInfo` and `FieldInfo` are namedtuples.
- `get_constraints` returns `{name: {columns, primary_key, unique, foreign_key, check, index, ...}}`. Schema editors depend on it.

### creation.py: `BaseDatabaseCreation(connection)`

- `create_test_db(verbosity=1, autoclobber=False, serialize=True, keepdb=False)`:
  - It calls `_create_test_db`, which uses `sql_table_creation_suffix`.
  - It closes the connection and rewrites `settings.DATABASES[alias]["NAME"]` and `settings_dict["NAME"]` to the test name.
  - It runs `migrate` with `run_syncdb=True`. If `TEST["MIGRATE"]` is False, it temporarily sets `MIGRATION_MODULES` to `None` for all apps.
  - If `serialize` is true, it serializes the data into `connection._test_serialized_contents`.
  - It then runs `createcachetable`.
  - It returns the test DB name.
- `destroy_test_db`, `clone_test_db(suffix, ...)` (parallel tests) and `get_test_db_clone_settings`.
- `serialize_db_to_string` and `deserialize_db_from_string` handle migrated models only. `TransactionTestCase` uses them to restore data.
- `set_as_test_mirror` implements `TEST["MIRROR"]`.
- `test_db_signature` returns the tuple identifying a distinct test database.
- `_clone_test_db` raises `NotImplementedError` in the base.
- `mark_expected_failures_and_skips` runs only when `RUNNING_DJANGOS_TEST_SUITE=true`.

### client.py and validation.py

- `BaseDatabaseClient.settings_to_cmd_args_env(settings_dict, parameters)` is a classmethod. The base raises `NotImplementedError`. `runshell(parameters)` runs `subprocess.run(args, env=env, check=True)`. `env` is merged into `os.environ`, and `None` means inherit. `executable_name` is a class attribute.
- `BaseDatabaseValidation.check(**kwargs)` returns `[]`. `check_field(field, **kwargs)` returns `[]`. Backends add warnings, for example about `max_length`. `Field.check` calls it through `connection.validation`.

## Callers

Inside `django/db/backends/*`, each backend subclasses these classes. Backends override the SQL templates, features and hooks, and call `super()`.

Outside `django/db/backends/*`:
- `django/db/utils.py` creates wrappers through `ConnectionHandler` (`connections[alias]`).
- `django/db/transaction.py` drives `in_atomic_block`, `savepoint*` and `needs_rollback`.
- `django/db/models` uses `connection.ops`, `.features` and `.validation`.
- `django/db/migrations` uses `schema_editor()` and `introspection`.
- Management commands: `migrate`, `flush`, `sqlflush`, `dbshell`, `loaddata`, `testserver`.
- `django/test/utils.py` and `testcases.py` use `creation`.

## Invariants and gotchas

- `connection.connection is None` means closed. Almost every operation goes through `ensure_connection`.
- DDL should go through `SchemaEditor.execute`, so that `collect_sql` and the atomic check apply.
- Backends depend on the `sql_*` template names and their placeholders.

## Tests

Run from the repo root using `./t`:

```
./t python tests/runtests.py backends.base --parallel=1
./t python tests/runtests.py backends schema dbshell test_runner migrations
```

- `backends.base` runs 71 tests (6 skipped) on sqlite.
- The unit tests are in `tests/backends/base/` (`test_base.py`, `test_operations.py`, `test_creation.py`, `test_schema.py`, `test_introspection.py`, `test_features.py`, `test_client.py`).
- `tests/schema/` is the main DDL test suite. It exercises `SchemaEditor` through sqlite, and tests marked `skipUnlessDBFeature` only run where supported.
- Also: `tests/dbshell/` (client), `tests/test_runner/`.
- Per-backend suites are in `tests/backends/{sqlite,postgresql,mysql,oracle}/`. Non-sqlite ones need `--settings=`.
