# Spec: `django/db/backends/{sqlite3,mysql,oracle}`

Each directory is one database backend with the same layout, subclassing `django/db/backends/base/`. Paths below are relative to `django/db/backends/`.

## How the pieces fit

`<backend>/base.py` defines `DatabaseWrapper(BaseDatabaseWrapper)`. `django.db.utils.ConnectionHandler` imports `<ENGINE>.base` and instantiates it with `(settings_dict, alias)`. The wrapper declares its sibling classes as class attributes, and the base `__init__` instantiates them with the wrapper as `self.connection`:

| Attribute | Instance | Class | Module |
|---|---|---|---|
| `client_class` | `.client` | `DatabaseClient` | `client.py` |
| `creation_class` | `.creation` | `DatabaseCreation` | `creation.py` |
| `features_class` | `.features` | `DatabaseFeatures` | `features.py` |
| `introspection_class` | `.introspection` | `DatabaseIntrospection` | `introspection.py` |
| `ops_class` | `.ops` | `DatabaseOperations` | `operations.py` |
| `SchemaEditorClass` | `.schema_editor()` | `DatabaseSchemaEditor` | `schema.py` |
| `validation_class` (MySQL, Oracle) | `.validation` | `DatabaseValidation` | `validation.py` |

The wrapper also holds declarative tables: `data_types` (field internal type to column DDL), `data_type_check_constraints`, `operators` (lookup name to SQL), and `pattern_esc`/`pattern_ops` (pattern lookups whose right-hand side is an expression).

Callers inside Django:
- `django/db/models/sql/compiler.py`, `lookups.py` and `models/fields` use `ops`, `operators`, `data_types`, `ops.adapt_*_value` and `ops.get_db_converters`.
- `django/db/migrations` and the `migrate`, `sqlmigrate`, `inspectdb`, `dbshell` and `flush` commands use `schema_editor`, `introspection`, `client` and `ops.sql_flush`.
- `django/test/runner.py` and `utils.py` use `creation` (`create_test_db`, `clone_test_db`, `destroy_test_db`, `test_db_signature`), which dispatch to `_create_test_db` and similar.
- System checks use `validation`.
- `django/db/models/functions/mixins.py` lazily imports `oracle/functions.py`.
- GIS backends in `django/contrib/gis/db/backends/{spatialite,mysql,oracle}` subclass these modules, so renames or signature changes here break them.

Each `base.py` imports its driver at import time and raises `ImproperlyConfigured` if the driver is missing or too old: stdlib `sqlite3` (3.8.3 or later), `MySQLdb` (1.3.13 or later), `cx_Oracle`. `MySQLdb` and `cx_Oracle` are not installed here, so those two modules cannot be imported.

## SQLite (`sqlite3/`)

- `base.py`
  - `get_connection_params` requires `NAME` (else `ImproperlyConfigured`). It merges `OPTIONS` over the defaults and forces `check_same_thread=False` (a `RuntimeWarning` if the user passed `True`), `uri=True` and `detect_types`.
  - `get_new_connection` registers the Python functions that `operations.py` SQL calls: `django_date_*`, `django_datetime_*`, `django_time_*`, `django_format_dtdelta`, `django_*_diff`, `regexp`, math/string/hash functions and the `STDDEV_*`/`VAR_*` aggregates. It then runs `PRAGMA foreign_keys = ON`. The `_sqlite_*` helpers return `None` for `None` or unparsable input.
  - `SQLiteCursorWrapper` turns `%s` into `?` and `%%` into `%`. With `params=None` the query is passed through unchanged.
  - `close()` is a no-op for in-memory databases. `_savepoint_allowed()` is true only inside `atomic`.
  - `disable_constraint_checking()` returns whether foreign keys are really off, because the PRAGMA is ignored inside a multi-statement transaction.
  - `check_constraints(table_names=None)` raises `IntegrityError` on the first dangling foreign key. It uses `PRAGMA foreign_key_check` on 3.20 or later, else a LEFT JOIN scan.
  - `is_usable()` is always True.
- `creation.py`: the test DB defaults to the shared in-memory `file:memorydb_<alias>?mode=memory&cache=shared`. `is_in_memory_db(name)` checks `:memory:` or `mode=memory`. File test DBs are deleted on create and destroy (prompting unless `autoclobber`, `sys.exit` on failure). Clones are file copies.
- `features.py`: version-gated flags (`supports_pragma_foreign_key_check` 3.20, `can_alter_table_rename_column` 3.25, `supports_atomic_references_rename` 3.26, `supports_over_clause` 3.25), `max_query_params=999`, `supports_timezones=False`.
- `operations.py`
  - `bulk_batch_size`: 500 for one field, else `999 // len(fields)`.
  - `check_expression_support` raises `NotSupportedError` for Sum/Avg/StdDev/Variance over date/time fields and for multi-argument aggregates.
  - `adapt_datetimefield_value` and `adapt_timefield_value` return `str`. Aware datetimes are made naive in the connection time zone if `USE_TZ`, else `ValueError`. Aware times always raise `ValueError`. Expressions and `None` pass through.
  - `get_db_converters` covers datetime, date, time, decimal (rounded to 15 significant digits), UUID and boolean.
  - `sql_flush` emits `DELETE FROM`. With `allow_cascade` it also deletes from tables that reference the flushed ones, found by a regex over `sqlite_master` and cached.
  - `quote_name` is idempotent. `no_limit_value()` is `-1`. `insert_statement(ignore_conflicts=True)` gives `INSERT OR IGNORE INTO`.
- `schema.py`
  - `__enter__` raises `NotSupportedError` unless foreign-key checks can be disabled, so enter it before `atomic()`. `__exit__` runs `check_constraints()` and re-enables checks.
  - `_remake_table` is the core. It builds `new__<table>`, copies the data, drops the old table, renames the new one and restores the indexes. `add_field`, `remove_field`, `_alter_field` and constraint changes use it. Conditional unique constraints use real indexes.
  - A column-only rename uses `RENAME COLUMN` when supported and no FK is involved.
  - Before SQLite 3.26, renaming a referenced table or column inside `atomic` raises `NotSupportedError`.
  - `quote_value` emulates literal quoting and raises `ValueError` for unknown types.
- `introspection.py`: uses PRAGMAs and parses `CREATE TABLE` SQL (`get_constraints`, `get_relations`, `get_key_columns`, `get_primary_key_column`). `FlexibleFieldLookupDict` maps types like `varchar(30)` to field types.
- `client.py`: `runshell` runs the `sqlite3` executable on `NAME`.

## MySQL (`mysql/`)

- `base.py`
  - `get_connection_params` sets `charset='utf8'`, `client_flag=CLIENT.FOUND_ROWS` and `conv` (TIME becomes `datetime.time`). A HOST starting with `/` is a unix socket. `OPTIONS` override the defaults.
  - `OPTIONS['isolation_level']` defaults to `'read committed'`. It is lowercased and validated against `isolation_levels` (else `ImproperlyConfigured`). `None` skips it.
  - `init_connection_state` sets `SQL_AUTO_IS_NULL=0` if needed, plus the isolation level.
  - `CursorWrapper` re-raises `OperationalError` codes 1048 and 1690 as `IntegrityError`.
  - `disable_constraint_checking` returns True. Both it and `enable_constraint_checking` set `foreign_key_checks`.
  - `check_constraints` does the LEFT JOIN scan, skips tables with no primary key, and raises `IntegrityError`.
  - `mysql_server_info`, `mysql_version` and `mysql_is_mariadb` are cached and drive the feature flags.
- `features.py`: static flags plus cached properties queried from the server (storage engine, where MyISAM means no transactions; zoneinfo; table-name case; version-dependent `supports_over_clause` and `skip_locked`). MariaDB is not officially supported.
- `operations.py`
  - `compiler_module` is `mysql.compiler`. `quote_name` uses backticks. `max_name_length` is 64. `no_limit_value` is 2**64-1.
  - `sql_flush` wraps `TRUNCATE` in `SET FOREIGN_KEY_CHECKS` 0 and 1.
  - `validate_autopk_value(0)` raises `ValueError`.
  - `adapt_*_value` behave as in SQLite.
  - `combine_expression` special-cases `^`, `&`, `|`, `<<` and `>>`.
  - `regex_lookup` depends on the server version. `explain_query_prefix` maps `TEXT` to `TRADITIONAL`.
  - `insert_statement(ignore_conflicts=True)` gives `INSERT IGNORE INTO`.
- `compiler.py`: `SQLCompiler` and the Insert/Delete/Update/Aggregate variants, overriding `as_subquery_condition`.
- `creation.py`: `sql_table_creation_suffix` uses `TEST['CHARSET']` and `TEST['COLLATION']`. `_execute_create_test_db` exits the process on any error except 1007 (database exists), which is re-raised. Clones use `mysqldump | mysql`.
- `client.py`: `DatabaseClient.settings_to_cmd_args(settings_dict)` is a classmethod. `OPTIONS` override the top-level settings. A host containing `/` becomes `--socket`. The db name is always the last argument, which `creation._clone_db` relies on.
- `schema.py`: `MODIFY`/`CHANGE` DDL. Limited types (blob, text, json in `_limited_data_types`) get no default and no index, so `add_field` simulates the default with an `UPDATE`. FK indexes are skipped on InnoDB when `db_constraint` is true. `_delete_composed_index` recreates an FK index that MySQL may drop implicitly.
- `validation.py`: `check()` adds `mysql.W002` when strict mode is off. `check_field_type` gives `mysql.E001` (unique varchar over 255) and `fields.W162` (index on a limited type).
- `introspection.py`: `get_table_description`, `get_relations`, `get_key_columns`, `get_storage_engine` and `get_constraints`, via `information_schema`.

## Oracle (`oracle/`)

- `base.py`
  - It sets `NLS_LANG` and `ORA_NCHAR_LITERAL_REPLACE` in `os.environ` at import.
  - `OPTIONS['use_returning_into']` (default True) sets `features.can_return_columns_from_insert` and is stripped from the connect params.
  - `_dsn` defaults an empty HOST to `localhost`. With a PORT it builds a DSN, else `NAME` is the DSN.
  - `init_connection_state` sets NLS formats and `TIME_ZONE='UTC'` when `USE_TZ`. It probes once whether `LIKE TRANSLATE(... USING NCHAR_CS)` works, else falls back to the `LIKEC` operators. `operators` is a lazy descriptor that opens a cursor on first access.
  - `FormatStylePlaceholderCursor` rewrites `%s` to `:argN`, strips a trailing `;` or `/`, and reuses one placeholder for repeated identical values in `execute`. `executemany` with empty params returns None. NUMBER columns come back as `int`, `Decimal` or `float`.
  - `OracleParam` maps `True`/`False` to 1/0 and gives values over 4000 characters a CLOB input size.
  - `wrap_oracle_errors` maps ORA-02091 with ORA-02291 to `IntegrityError`.
  - Savepoint release is faked in the query log. `check_constraints` sets constraints IMMEDIATE then DEFERRED, which raises on violation.
- `operations.py`
  - `quote_name` uppercases and truncates to 30 characters. `max_in_list_size` is 1000. `no_limit_value` is `None`.
  - Limits use `OFFSET .. ROWS FETCH FIRST .. ROWS ONLY`.
  - Autofields are identity columns. Inserted ids come back through `RETURNING INTO`, and `fetch_returned_insert_id` raises `DatabaseError` if none came back.
  - `sql_flush` and `sequence_reset_sql` emit PL/SQL. `bulk_insert_sql` uses `BulkInsertMapper`.
  - `bulk_batch_size` is `65535 // len(fields)`. `set_operators['difference']` is `MINUS`.
- `features.py`: `interprets_empty_strings_as_nulls=True`, `truncates_names=True`, `supports_ignore_conflicts=False`.
- `utils.py` has `Oracle_datetime`, `InsertIdVar` and `BulkInsertMapper`. `functions.py` has `IntervalToSeconds` and `SecondsToInterval`.
- `schema.py`: `alter_field` catches ORA-22858, ORA-22859, ORA-30675 and ORA-30673 and works around them (`_alter_field_type_workaround` adds a temp column, copies, drops and renames). It drops identity columns before removal, and `delete_model` drops the leftover sequence.
- `creation.py`: creates or drops a test tablespace and user (`_create_test_db`, `_create_test_user`) using `TEST` settings. The default user is prefixed `test_`.

## Invariants for changes

- Keep the `%s` and `%%` placeholder conventions. In `pattern_ops`, `%%` is a literal `%`.
- `adapt_*` and `get_db_converters` must stay symmetric so values round-trip.
- Put behaviour flags in `features.py`, not in vendor checks elsewhere.

## Tests

Run from the repository root with `tests/runtests.py`. The SQLite settings module is `tests/test_sqlite.py`.

```
./t python tests/runtests.py backends.sqlite --settings=test_sqlite
./t python tests/runtests.py backends schema introspection dbshell --settings=test_sqlite
```

- Backend-specific tests are in `tests/backends/{sqlite,mysql,oracle}/`, and shell clients are tested in `tests/dbshell/test_{mysql,oracle}.py`. `tests/backends/tests.py` is generic.
- MySQL and Oracle tests need the driver and a live server. Neither driver is installed here, so only SQLite is runnable. For the others, write a settings module with the right `ENGINE` and pass it to `--settings`.
