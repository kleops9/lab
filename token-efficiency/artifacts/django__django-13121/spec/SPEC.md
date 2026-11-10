# SPEC: Django DB backends (base, mysql, sqlite3) and ORM (`django/db/models/`)

Version: Django 3.2 alpha. Paths are relative to the repo root.

## 1. Layering

```
user code / contrib / admin / migrations
  → django/db/models/      Model, fields, QuerySet, Manager, Options
  → django/db/models/sql/  Query (state) → SQLCompiler (SQL text + params)
  → django/db/backends/base/  abstract interface; mysql/ and sqlite3/ implement it
  → DB-API driver (MySQLdb, sqlite3)
```

Connections are looked up via `django.db.connections` (`django/db/utils.py`, outside scope). `django/db/transaction.py` (`atomic`) calls the wrapper's savepoint and autocommit methods. `django/db/migrations` drives `schema_editor`. `contrib/postgres`, `gis`, `admin`, `auth` and `contenttypes` import `django.db.models` heavily. Forms, serializers and system checks introspect `Options` and fields.

The ORM never imports a concrete backend. It uses only `connection.ops`, `.features`, `.vendor` and `.schema_editor()`. Vendor-specific SQL goes in `ops` or `as_<vendor>` methods on expressions and lookups.

## 2. `django/db/backends/base/`

A backend package's `base.py` defines `DatabaseWrapper`, which names its collaborators via `features_class`, `ops_class`, `introspection_class`, `creation_class`, `client_class`, `validation_class` and `SchemaEditorClass`. They are instantiated as `.features`, `.ops`, `.introspection`, `.creation`, `.client` and `.validation`.

- `base.py`: `BaseDatabaseWrapper(settings_dict, alias)`, one connection per thread.
  - Backend hooks: `get_connection_params`, `get_new_connection`, `init_connection_state`, `create_cursor`, `_set_autocommit`, `is_usable`.
  - `ensure_connection()` connects lazily. `cursor()` returns a `CursorWrapper`, or `CursorDebugWrapper` when `DEBUG` or `force_debug_cursor` is set. `queries_log` is capped at 9000 entries.
  - Using a connection from another thread raises `DatabaseError` unless `inc_thread_sharing()` was called.
  - Transactions: `commit`, `rollback`, `close`, `savepoint*`, `set_autocommit`, `set_rollback`, `validate_no_atomic_block`, `validate_no_broken_transaction`, and `on_commit(func)`. `on_commit` runs `func` at once in autocommit mode, otherwise queues it. It raises `TransactionManagementError` if the transaction is marked for rollback.
  - Also: `execute_wrapper` (query interceptors), `close_if_unusable_or_obsolete` (`CONN_MAX_AGE`), `constraint_checks_disabled`, `check_constraints` (abstract), and `schema_editor()`.
- `features.py`: `BaseDatabaseFeatures`, capability flags read as `connection.features.X`. Examples: `supports_transactions`, `can_rollback_ddl` (False by default), `can_return_columns_from_insert`, `supports_over_clause`, `has_native_json_field`. Backends override them. `django_test_skips` and `django_test_expected_failures` are used by the test runner.
- `operations.py`: `BaseDatabaseOperations`. It holds SQL fragments and value adaptation: `quote_name` (abstract), `limit_offset_sql`, `bulk_batch_size`, `bulk_insert_sql`, `date_extract_sql` and `datetime_trunc_sql` (abstract, raising `NotImplementedError`), `adapt_*_value`, `get_db_converters`, `sql_flush`, `sequence_reset_sql`, `combine_expression`, `check_expression_support`, `compiler(name)` (imports `compiler_module`, default `django.db.models.sql.compiler`). `adapt_datetimefield_value` and `adapt_timefield_value` are the aware-datetime handlers.
- `schema.py`: `BaseDatabaseSchemaEditor` is a context manager. It wraps its body in `atomic` if `connection.features.can_rollback_ddl`. Deferred SQL (FKs, indexes) runs in `__exit__`. With `collect_sql=True` it only fills `collected_sql`. Methods: `create_model`, `delete_model`, `add_field`, `remove_field`, `alter_field`, `alter_db_table`, `alter_unique_together`, `alter_index_together`, `add_index`, `add_constraint`, `column_sql`, `execute`. SQL templates (`sql_create_table` etc.) are class attributes that backends override. `alter_field` raises `ValueError` for unsupported type changes. With `strict=True` it also raises `ValueError` if the matching constraint count is not exactly one.
- `introspection.py`: `BaseDatabaseIntrospection` (`table_names`, `django_table_names`, `get_table_list`, `get_table_description`, `get_sequences`, `get_relations`, `get_constraints`, `TableInfo`).
- `creation.py`: `BaseDatabaseCreation`. `create_test_db` creates the DB, runs `migrate` with `run_syncdb=True`, and can serialize data. It swaps `settings_dict['NAME']` and returns the test DB name. That name is `TEST['NAME']`, or `test_` + `NAME`. Also `destroy_test_db`, `clone_test_db`, `serialize_db_to_string`.
- `client.py`: `runshell` (used by `dbshell`). `validation.py`: `check()` for system checks.

## 3. `django/db/backends/mysql/`

Requires `mysqlclient >= 1.4.0`, else `ImproperlyConfigured` at import.

- `base.py`: `DatabaseWrapper` (vendor `mysql`) and `CursorWrapper`.
  - `CursorWrapper` re-raises `OperationalError`/`DataError` as `IntegrityError` when the code is in `codes_for_integrityerror` (1048, 1690, 3819, 4025).
  - `data_types`, `operators` and `pattern_ops` map fields and lookups.
  - Connection defaults: charset `utf8`, autocommit on, isolation `read committed`. The `isolation_level` option is validated and an invalid value raises `ImproperlyConfigured`.
  - Version properties: `mysql_version`, `mysql_is_mariadb`, `sql_mode`.
- `features.py`: `DatabaseFeatures`. Many flags are cached properties keyed on server version or MariaDB (`supports_over_clause`, `has_select_for_update_skip_locked`, and so on).
- `operations.py`: backtick `quote_name`, `CONVERT_TZ` time-zone handling, `regex_lookup`, `bulk_insert_sql`, `sql_flush` (`TRUNCATE` with FK checks off), `insert_statement` (`INSERT IGNORE` when `ignore_conflicts`), `get_db_converters`.
- `compiler.py`: `SQLCompiler` and subclasses. `SQLDeleteCompiler` and `SQLUpdateCompiler` use MySQL-specific forms.
- `schema.py`: `DatabaseSchemaEditor`. It emulates defaults on BLOB/TEXT/JSON columns and handles FK/index drop ordering. DDL is not transactional.
- `introspection.py`, `creation.py` (`CREATE DATABASE`, clones via `mysqldump`), `client.py`, `validation.py` (strict-mode and `CharField` length checks).

## 4. `django/db/backends/sqlite3/`

Needs SQLite >= 3.8.3 (`check_sqlite_version` raises `ImproperlyConfigured`).

- `base.py`: `DatabaseWrapper` (vendor `sqlite`). An empty `NAME` raises `ImproperlyConfigured`.
  - `get_new_connection` registers Python SQL functions (`django_date_trunc`, `django_datetime_extract`, `REGEXP`, `LPAD`, `RPAD`, `django_timestamp_diff`) and type converters.
  - `SQLiteCursorWrapper.execute` rewrites `%s` to `?`.
  - `check_constraints` uses `PRAGMA foreign_key_check`. `disable_constraint_checking` and `enable_constraint_checking` toggle `PRAGMA foreign_keys`.
  - Also `is_in_memory_db` and `_start_transaction_under_autocommit` (explicit `BEGIN`).
- `features.py`: `DatabaseFeatures`. Examples: `has_select_for_update = False`, and `supports_atomic_references_rename` is true only for SQLite >= 3.26. It also holds `django_test_skips`.
- `operations.py`: `bulk_batch_size` respects the 999-variable limit. `quote_name` leaves already-quoted names alone. `sql_flush` uses `DELETE FROM`. `check_expression_support` raises `NotSupportedError` for `Sum`/`Avg`/`Variance`/`StdDev` over date, time or duration fields. Also has `convert_*_value` converters.
- `schema.py`: `DatabaseSchemaEditor`. SQLite lacks most `ALTER TABLE`, so `_remake_table` creates a new table, copies rows, drops the old one and renames. `__enter__` raises `NotSupportedError` if FK checks cannot be disabled inside an atomic block. `alter_field` raises `NotSupportedError` for column renames referenced by FKs where that is unsafe.
- `introspection.py` parses `sqlite_master` and PRAGMAs. `creation.py` uses a shared-cache URI for in-memory test DBs and deletes a file DB only with `autoclobber` or confirmation. `keepdb` keeps it. `client.py` runs `sqlite3`.

## 5. `django/db/models/`

- `__init__.py`: re-exports the public API.
- `base.py`: `ModelBase` (metaclass) and `Model`.
  - `ModelBase` builds `_meta`, `DoesNotExist` and `MultipleObjectsReturned`, adds the auto `id` pk, and registers the model in `apps`.
  - `Model.__init__` takes args or kwargs. An unknown kwarg raises `TypeError`.
  - `save(force_insert, force_update, using, update_fields)`: `force_insert` with `force_update` raises `ValueError`. Empty `update_fields` is a no-op. Unknown `update_fields` raise `ValueError`. An unsaved related object raises `ValueError`. `pre_save`/`post_save` are sent.
  - Also `delete`, `refresh_from_db`, `full_clean`, `validate_unique`, `check`, `from_db`.
  - Equality is by concrete model and pk. `hash()` raises `TypeError` when pk is None.
- `options.py`: `Options` (`Model._meta`). Provides `get_fields`, `get_field` (raises `FieldDoesNotExist`), `pk`, `concrete_fields`, `many_to_many`, `related_objects`, `db_table`, `ordering`, `unique_together` (via `normalize_together`), `indexes`, `constraints`, `swappable`. Cached properties are cleared by `_expire_cache`.
- `fields/__init__.py`: `Field` and the concrete fields, plus `NOT_PROVIDED`. Key methods: `get_prep_value`, `get_db_prep_value`, `from_db_value`, `to_python` (raises `ValidationError`), `formfield`, `deconstruct`, `db_type`, `get_default`, `contribute_to_class`, `check`. Also `related.py` (`ForeignKey`, `OneToOneField`, `ManyToManyField`), `related_descriptors.py`, `reverse_related.py`, `related_lookups.py`, `files.py`, `json.py` (`JSONField`), `mixins.py` and `proxy.py`.
- `query.py`: `QuerySet`, lazy and chainable. Each chain method clones `self.query`. The result is cached after evaluation. Evaluation goes through `_iterable_class` (`ModelIterable`, `ValuesIterable`, `ValuesListIterable`, `NamedValuesListIterable`, `FlatValuesListIterable`).
  - `get()` raises `DoesNotExist` or `MultipleObjectsReturned`. `first()` and `last()` return `None` when empty.
  - `bulk_create` and `bulk_update` validate their inputs. `bulk_update` needs pks and non-empty `fields`, and `batch_size` must be positive.
  - `update()` and `delete()` on a sliced queryset raise `AssertionError`/`TypeError`. `filter()` after slicing does too.
  - `select_for_update` outside a transaction raises `TransactionManagementError`.
  - Other methods: `create`, `get_or_create`, `update_or_create`, `in_bulk`, `count`, `exists`, `aggregate`, `annotate`, `values`, `values_list`, `select_related`, `prefetch_related`, set operations, `raw`, `using`, `explain`.
  - Also holds `RawQuerySet`, `Prefetch`, `prefetch_related_objects` and `RelatedPopulator`.
- `manager.py`: `BaseManager`, `Manager`, `ManagerDescriptor`, `EmptyManager`. `from_queryset` copies public QuerySet methods. Accessing a manager from an instance raises `AttributeError`.
- `query_utils.py`: `Q` (boolean tree with `&`, `|`, `~`), `DeferredAttribute`, `RegisterLookupMixin`, `FilteredRelation`, `select_related_descend`.
- `expressions.py`: `Expression`, `F`, `Value`, `Func`, `Case`/`When`, `Subquery`, `Exists`, `OuterRef`, `OrderBy`, `Window`, `ExpressionWrapper`, `RawSQL`, `Col`. The protocol is `resolve_expression` and `as_sql(compiler, connection)`. `as_<vendor>` overrides win when present. Mixed output types raise `FieldError`.
- `lookups.py`: `Lookup`, `Transform`, `Exact`, `In`, `Range`, `IsNull`, `Contains`, `Regex` and so on. The default lookup is `exact`.
- `aggregates.py` (`Avg`, `Count`, `Max`, `Min`, `StdDev`, `Sum`, `Variance`) and `functions/` (database functions).
- `deletion.py`: `Collector` handles fast-delete, signals and the `on_delete` handlers `CASCADE`, `PROTECT`, `RESTRICT`, `SET`, `SET_NULL`, `SET_DEFAULT`, `DO_NOTHING`. `ProtectedError` and `RestrictedError` subclass `IntegrityError`. `delete()` returns `(total, {label: count})`.
- `constraints.py`: `CheckConstraint`, `UniqueConstraint`, `Deferrable`. `indexes.py`: `Index` needs `fields`, and its name must be at most 30 characters (`max_name_length`). `enums.py`: `Choices`, `IntegerChoices`, `TextChoices`. `signals.py`: model signals. `constants.py`: `LOOKUP_SEP = '__'`.
- `sql/`: `query.py` (`Query`: `where`, `alias_map`, `annotations`, `setup_joins`, `build_filter`, `add_q`, `combine`, `clone`, `get_compiler`), `compiler.py` (`SQLCompiler.as_sql`/`execute_sql`/`results_iter`, `SQLInsertCompiler`, `SQLUpdateCompiler`, `SQLDeleteCompiler`, `SQLAggregateCompiler`), `where.py` (`WhereNode`), `subqueries.py` (`DeleteQuery`, `UpdateQuery`, `InsertQuery`, `AggregateQuery`), `datastructures.py` (`Join`, `BaseTable`), `constants.py` (`GET_ITERATOR_CHUNK_SIZE = 100`, `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`).

## 6. Invariants

- Params are passed separately from SQL, with `%s` placeholders that each backend converts.
- `EmptyResultSet` (`django.core.exceptions`) raised during compilation means "no rows". The compiler catches it.
- `Model._meta` is built at class creation. Adding fields later needs `_expire_cache`.
- When adding a backend capability, add the flag to `BaseDatabaseFeatures` with a conservative default and override it per backend.

## 7. Running tests

Run from the repo root with the sqlite settings (`tests/test_sqlite.py`):

```
./t python tests/runtests.py --settings=test_sqlite queries
./t python tests/runtests.py --settings=test_sqlite backends.sqlite backends.base
./t python tests/runtests.py --settings=test_sqlite basic.tests.ModelTest --parallel=1
```

Relevant packages: `queries`, `basic`, `model_fields`, `expressions`, `aggregation`, `lookup`, `delete`, `schema`, `migrations`, `backends`, `db_functions`, `constraints`, `indexes`, `transactions`, `select_related`, `prefetch_related`, `custom_managers`. The `backends.mysql` tests need a MySQL server, `mysqlclient` and a settings module with the `django.db.backends.mysql` engine. Otherwise they are skipped. `--keepdb` reuses the test DB.
