# Spec: `django/db/models/sql/`

This package is the SQL-generation layer of the ORM. `QuerySet` (`django/db/models/query.py`) builds a `Query` object that describes a statement abstractly. A `SQLCompiler` turns it into SQL text plus params and executes it. There are no subdirectories.

## Modules

### `__init__.py`
Re-exports `Query` (and everything from `query` and `subqueries` via `*`), `AND`, `OR` and `EmptyResultSet`. Callers use `sql.Query`, `sql.DeleteQuery`, `sql.UpdateQuery`, `sql.InsertQuery` and `sql.AggregateQuery`.

### `constants.py`
- `GET_ITERATOR_CHUNK_SIZE = 100`.
- Result-type flags for `execute_sql`: `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`.
- `ORDER_PATTERN`, a regex that validates `order_by` strings.
- `ORDER_DIR`, which maps `'ASC'` and `'DESC'` to (direction, reverse direction).
- Join types `INNER` and `LOUTER`.

### `query.py` (about 2300 lines, the core)
- `Query(BaseExpression)` is the mutable, abstract representation of a statement.
  - State: `model`, `alias_map` (alias → `Join`/`BaseTable`), `alias_refcount`, `table_map`, `where` (a `WhereNode`), `select`, `annotations`, `extra`, `order_by`, `group_by`, `distinct`, `low_mark`/`high_mark`, `select_related`, deferred loading, `combinator`/`combined_queries`, and others.
  - `get_compiler(using=None, connection=None)` picks the connection and asks `connection.ops.compiler(self.compiler)` for the class named in `Query.compiler` (`'SQLCompiler'` by default).
  - Cloning: `clone()` and `chain(klass=None)`. `chain` clones and optionally changes the class, and resets the used-alias set. Clones copy the mutable containers, so mutating a clone must not affect the original.
  - Filtering: `add_q`, `add_filter`, `build_where`, `_add_q`, `build_filter` and `build_lookup`. `build_filter` returns `(clause, needed_inner)`. `solve_lookup_type`, `names_to_path`, `setup_joins` and `trim_joins` resolve `a__b__lookup` names. `split_exclude` builds the subquery for multi-valued negated filters. `add_filtered_relation` and `build_filtered_relation_q` handle `FilteredRelation`.
  - Joins: `join`, `table_alias`, `ref_alias`, `unref_alias`, `promote_joins`, `demote_joins`, `change_aliases`, `bump_prefix` (used when a query becomes a subquery), `combine` (for `&` and `|`), `trim_start` and `join_parent_model`.
  - Selection and ordering: `add_fields`, `set_select`, `add_ordering`, `clear_ordering`, `add_distinct_fields`, `set_group_by`, `add_select_related`, `add_extra`, `set_values`, `set_limits`, `clear_limits`, `set_empty` and `is_empty`.
  - Deferred loading: `add_deferred_loading`, `add_immediate_loading`, `deferred_to_data`, `get_loaded_field_names`.
  - Annotation and extra masks: `set_annotation_mask`, `append_annotation_mask`, `set_extra_mask`.
  - Aggregation and checks: `get_aggregation` (wraps in `AggregateQuery` when needed), `get_count`, `has_results`, `exists`-style checks, `explain`.
  - `resolve_expression` and `as_sql` let a `Query` be used as a subquery expression.
- `RawQuery` backs `Manager.raw()`. It is iterable, and `params_type` depends on the backend.
- `JoinPromoter` votes on whether joins in AND/OR/negated trees should be `INNER` or `LOUTER`.
- Helpers: `get_order_dir`, `add_to_dict`, `is_reverse_o2o`, `get_field_names_from_opts`, `get_children_from_q`.

### `where.py`
- `WhereNode(tree.Node)` is a tree of lookups with connector `AND` or `OR` and a `negated` flag.
  - `as_sql(compiler, connection)` counts empty and full children. An AND with any child raising `EmptyResultSet` is empty, an OR is empty only if all children are, and negation flips this. An empty node raises `EmptyResultSet` to the caller. A non-negated AND that is full, or a negated empty node, compiles to an empty string.
  - `split_having` separates aggregate-containing parts (HAVING) from the rest (WHERE).
  - `relabel_aliases` and `clone`, `contains_aggregate`, `resolve_expression`.
- `NothingNode` always raises `EmptyResultSet`. `ExtraWhere` holds raw `extra(where=...)` SQL. `SubqueryConstraint` is used by related lookups.
- Constants `AND` and `OR`.

### `datastructures.py`
- `Join` describes one JOIN. It holds the table, parent alias, join type, `join_field` and `join_cols`. It has `as_sql`, `relabeled_clone`, `equals` and `demote`/`promote`, and `filtered_relation` conditions.
- `BaseTable` is the FROM table with no join.
- `MultiJoin` is an exception raised by `names_to_path` when a multi-valued relation is crossed and `allow_many=False`.
- `Empty` is a bare class used by `Join`/`Query` cloning.

### `subqueries.py`
Specialised `Query` subclasses. Each one names its compiler in a `compiler` attribute.
- `DeleteQuery` (`SQLDeleteCompiler`): `delete_batch(pk_list, using)` deletes in chunks of 100 pks. `delete_qs(query, using)` either reuses the where clause (single table), uses `pk__in` with a subquery, or, if the backend has `update_can_self_select` False, fetches the pks and calls `delete_batch`. Both return the number of rows deleted.
- `UpdateQuery` (`SQLUpdateCompiler`): `add_update_values`, `add_update_fields`, `add_related_update` and `get_related_updates`. Updates to parent-model tables are run as separate related queries.
- `InsertQuery` (`SQLInsertCompiler`): takes `ignore_conflicts`, `insert_values(fields, objs, raw=False)`.
- `AggregateQuery` (`SQLAggregateCompiler`): wraps an inner query as a subquery, with `add_subquery`.

### `compiler.py`
- `SQLCompiler(query, connection, using)` is the base compiler.
  - `as_sql(with_limits=True, with_col_aliases=False)` returns `(sql, params)`. It calls `pre_sql_setup` (`setup_query`, `get_order_by`, `get_extra_select`, `get_group_by`), then `get_select`, `get_distinct`, `get_from_clause` and `compile(self.where)`/having. It restores `alias_refcount` afterwards. It raises `NotSupportedError` for unsupported combinators or features. Combined queries go through `get_combinator_sql`.
  - `execute_sql(result_type=MULTI, chunked_fetch=False, chunk_size=...)`: `MULTI` returns an iterator of row chunks, `SINGLE` returns one row or None, `CURSOR` returns the cursor, and `NO_RESULTS` returns None. `EmptyResultSet` is caught: it returns an empty iterator for `MULTI` and None otherwise.
  - `results_iter`, `has_results`, `get_converters` and `apply_converters` convert rows.
  - `get_select_for_update_of_arguments`, `get_related_selections`, `get_default_columns`, `find_ordering_name`, `quote_name_unless_alias` and `as_subquery_condition` are further internals.
  - `compile(node)` uses a backend `vendor`-specific `as_<vendor>` method if one exists.
  - `klass_info` and `annotation_col_map` are how `ModelIterable` builds instances.
- `SQLInsertCompiler`: `as_sql` returns a list of (sql, params) statements. `execute_sql(return_id=False)`.
- `SQLDeleteCompiler` and `SQLUpdateCompiler` (`pre_sql_setup` may turn multi-table updates into pk subqueries; `execute_sql` returns the row count).
- `SQLAggregateCompiler`.
- `cursor_iter` yields fetchmany chunks and closes the cursor.

## How it fits together
- Inbound: `QuerySet` (`django/db/models/query.py`) owns a `Query`, and its methods call `Query` methods. `django/db/models/deletion.py` uses `DeleteQuery` and `UpdateQuery`. `lookups.py`, `constraints.py`, `indexes.py`, `fields/related_lookups.py`, `aggregates.py`, `expressions.py` and `contrib/gis` import `Query` or `where` (some lazily to avoid import cycles). `query.py` imports `GET_ITERATOR_CHUNK_SIZE` and `CURSOR` from `constants.py`.
- Backend hook: `BaseDatabaseOperations.compiler(name)` imports `compiler_module`, which defaults to `django.db.models.sql.compiler`. Backends such as mysql, oracle and gis subclass these compilers.
- Inside the package: `Query` creates `WhereNode`, `Join` and `BaseTable`. The compiler reads `Query` attributes and calls `compile()` on expressions, `where` and joins.

## Invariants and gotchas
- A `Query` is mutable. `QuerySet` clones before every change, so always `clone()` or `chain()` first.
- Once a query has been sliced, `can_filter()` is False and filters raise `AssertionError`. `set_limits` uses `low_mark` and `high_mark`.
- `alias_refcount` of 0 means the alias is unused, and the compiler omits unreferenced joins. Alias prefixes (default `T`) and `bump_prefix` avoid clashes between subqueries.
- Join type: filters on multi-valued relations or negation require care. `promote_joins` turns INNER into LOUTER and never demotes without a `demote_joins` call.
- `set_empty()` adds a `NothingNode`, so the compiler gets `EmptyResultSet`.
- `order_by` strings must match `ORDER_PATTERN`, otherwise `FieldError` is raised. Unknown fields raise `FieldError` with the list of choices.
- `get_aggregation` on queries with limits, distinct, or existing aggregates uses a subquery and `AggregateQuery`.
- Combinators (`union`, `intersection`, `difference`) hold `combined_queries`. They allow only restricted operations.

## Tests
Run from the repository root with the Django test runner (the `./t` wrapper runs commands in the project environment):

```
./t python tests/runtests.py queries expressions delete update
./t python tests/runtests.py queries.test_query --settings=test_sqlite
```

Relevant test apps: `queries`, `expressions`, `expressions_case`, `expressions_window`, `aggregation`, `annotations`, `delete`, `delete_regress`, `update`, `select_related`, `select_for_update`, `raw_query`, `lookup`, `many_to_many`, `null_queries`, `defer`, `ordering`, `basic`. Use `--debug-sql` to print the executed SQL.
