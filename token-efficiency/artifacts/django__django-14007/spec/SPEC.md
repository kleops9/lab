# Specification: `django/db/models/sql/`

This package is the ORM's SQL layer. `QuerySet` (in `django/db/models/query.py`) builds a `Query` object. A `SQLCompiler` turns that `Query` into SQL and runs it. Nothing here is public API, but `Query` and the compilers are used widely inside Django and by third-party backends.

## Modules

### `__init__.py`
Star-imports `query` and `subqueries`. It exports `Query`, `AND`, `OR` and the subquery classes, so callers write `sql.Query`, `sql.DeleteQuery` and so on.

### `constants.py`
- `GET_ITERATOR_CHUNK_SIZE = 100`. This is the fetchmany size and the batch size for `delete_batch` and `update_batch`.
- Result types for `execute_sql`: `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`.
- `ORDER_DIR`, which maps `ASC` and `DESC` to a (same, reversed) pair.
- Join types `INNER` and `LOUTER`.

### `query.py`
- `Query(BaseExpression)` is the central class. It is a mutable description of one SELECT. Other code can also use it as an expression, for example as a subquery.
  - **State:** `alias_map`, `alias_refcount`, `table_map`, `where` (a `WhereNode`), `select`, `annotations`, `extra`, `group_by`, `order_by`, `distinct`, `low_mark`/`high_mark`, `select_related`, deferred-loading state, `combinator`/`combined_queries`, and `filter_is_sticky`.
  - **Compiler:** the class attribute `compiler` holds the *name* of the compiler class. `get_compiler(using, connection)` looks it up on `connection.ops.compiler()`, so backends can override compilers.
  - **Copying:** `clone()` and `chain(klass=None)` copy the query. `chain` can switch the class, which is how `UpdateQuery` is created from a `QuerySet`'s query. `chain` also resets `filter_is_sticky`. `relabeled_clone` and `change_aliases` rename aliases.
  - **Filtering:** `add_q`, `_add_q` and `build_filter` turn `Q` objects and kwargs into `WhereNode` children. `build_lookup` and `try_transform` resolve lookups and transforms. `solve_lookup_type` splits a lookup string into field path and lookups. `split_exclude` builds subqueries for multi-valued `exclude()`. `add_filtered_relation` handles `FilteredRelation`.
  - **Joins:** `names_to_path` resolves a field path. `setup_joins` and `join` create or reuse aliases. `trim_joins` removes unneeded trailing joins. `promote_joins` and `demote_joins` switch between INNER and LOUTER. `JoinPromoter` votes on promotion for AND/OR branches. `table_alias`, `ref_alias` and `unref_alias` manage alias names and refcounts. `bump_prefix` avoids alias clashes when a query becomes a subquery.
  - **Selection:** `add_fields`, `set_values`, `add_annotation`, the annotation and extra masks, `add_extra`, `add_ordering`, `set_group_by`, `add_select_related`, `add_distinct_fields`, and the deferred-loading functions (`add_deferred_loading`, `add_immediate_loading`, `deferred_to_data`).
  - **Limits and emptiness:** `set_limits(low, high)` is cumulative, because slices apply relative to existing marks. `clear_limits()`, `is_sliced`, `can_filter()` (false once sliced), `set_empty()` and `is_empty()` (a `NothingNode` in `where`).
  - **Execution helpers:** `get_aggregation(using, names)` returns a dict. It wraps the query in an `AggregateQuery` subquery when needed (distinct, sliced, existing group by or aggregate annotations). `get_count`, `exists`, `has_results` and `explain` are also here.
  - **Combining:** `combine(rhs, connector)` implements `QuerySet.__and__` and `__or__`. It asserts both queries share a model, distinct flag and distinct fields, and raises `TypeError` if self is sliced.
- `RawQuery` is for `Manager.raw()`. It iterates results, and `get_columns` returns the column names.
- Helpers: `get_order_dir`, `add_to_dict`, `is_reverse_o2o`, `get_field_names_from_opts`, `get_children_from_q`.

### `where.py`
- `WhereNode(tree.Node)` is the WHERE/HAVING/ON tree. The default connector is `AND`.
  - **Methods:** `as_sql` compiles the node. `split_having` splits the tree into a WHERE part and a HAVING part, because aggregate-containing OR branches and negated AND branches go wholly to HAVING. `relabel_aliases`, `clone`, `resolve_expression`, `contains_aggregate` and `contains_over_clause` are also here.
  - **`as_sql` empty-result rules:** it follows the connector and negation. An empty child raises `EmptyResultSet` only when no result is possible, and a full child is dropped. An empty node renders as `''`, which means "match everything".
- `NothingNode` always raises `EmptyResultSet` when compiled.
- `ExtraWhere` holds raw SQL from `.extra(where=...)`.
- `SubqueryConstraint` renders a multi-column `IN (subquery)` condition.
- `AND` and `OR` constants.

### `datastructures.py`
- `Join` is one `alias_map` entry for a JOIN. `as_sql` renders `LEFT OUTER JOIN ... ON ...`. It also has `equals`, `identity`, `relabeled_clone` and `demote`/`promote`. The `filtered_relation` is part of its identity, so joins are reused only when it matches.
- `BaseTable` is the first FROM entry. It has no join type or parent.
- `MultiJoin` is an exception raised in `names_to_path` or `setup_joins` when a multi-valued relation is not allowed.
- `Empty` is a bare class that `Query.clone` instantiates and then reclasses.

### `subqueries.py`
- `DeleteQuery` with `delete_batch(pk_list, using)` and `do_query`. It returns the number of rows deleted and chunks by `GET_ITERATOR_CHUNK_SIZE`.
- `UpdateQuery` has `values`, `related_updates` and `related_ids`. `add_update_values` and `add_update_fields` accept literals, expressions and model instances. Fields from parent models go into `related_updates`, which `get_related_updates` turns into queries. `update_batch` updates by pk chunks.
- `InsertQuery(model, ignore_conflicts=False)`. `insert_values(fields, objs, raw=False)` sets what to insert.
- `AggregateQuery(model, inner_query)` wraps the inner query as a subquery in FROM.

### `compiler.py`
- `SQLCompiler(query, connection, using)` compiles a SELECT.
  - **Compile pipeline:** `as_sql(with_limits=True, with_col_aliases=False)` returns `(sql, params)`. It calls `pre_sql_setup`, which calls `setup_query`, `get_select`, `get_order_by`, `get_extra_select` and `get_group_by`. It then assembles the clauses: `get_from_clause`, `get_distinct`, `get_related_selections` (for select_related), and limits and `FOR UPDATE` from the backend `ops`. Combinators (UNION and others) go through `get_combinator_sql`.
  - **Execution:** `execute_sql(result_type=MULTI, chunked_fetch=False, chunk_size=...)` handles all four result types. `results_iter` applies converters.
  - **Empty results:** `EmptyResultSet` from `as_sql` makes `execute_sql` return `iter([])` for MULTI and `None` otherwise, without touching the database.
  - **Other methods:** `compile(node)` uses a `vendor`-specific `as_<vendor>` method if one exists. `has_results` and `as_subquery_condition` are also here.
  - **Quoting:** `quote_name_unless_alias` quotes identifiers.
- `SQLInsertCompiler` has `as_sql`, which returns a list of `(sql, params)` pairs, and `execute_sql(returning_fields=None)`. It uses backend features for bulk returning and `last_insert_id`.
- `SQLDeleteCompiler.as_sql` builds the DELETE. A single-table delete is direct. Otherwise it uses a `pk IN (subquery)`.
- `SQLUpdateCompiler` has `as_sql`, and `execute_sql` returns the row count of the first non-empty update. Related updates run afterwards. `pre_sql_setup` pre-selects ids when the update involves joins.
- `SQLAggregateCompiler.as_sql` wraps the inner query.
- `cursor_iter` yields rows in chunks and always closes the cursor.

## Who calls what
- **`django/db/models/query.py`:** it creates `sql.Query`, `InsertQuery`, `UpdateQuery`, `DeleteQuery` and `RawQuery`. It calls `combine` and `execute_sql(CURSOR)`, and iterates via `query.get_compiler(using).results_iter`.
- **`django/db/models/deletion.py`:** `Collector` uses `DeleteQuery.delete_batch` and `UpdateQuery`.
- **Other ORM modules:** `lookups.py`, `query_utils.py`, `constraints.py`, `indexes.py`, `fields/related_lookups.py` and `expressions.py` use `Query`, `WhereNode` and the compilers. `Query.resolve_expression` and `as_sql` let a Query act as a subquery expression.
- **Backends:** `django/db/backends/*/operations.py` return the compiler module via `compiler_module`. MySQL's `compiler.py` subclasses these compilers, and Oracle overrides `as_sql` for limits.
- **Others:** `django/db/backends/base/schema.py`, `django/test/testcases.py`, `contrib/gis` and `contrib/postgres`.

## Behaviours and invariants
- **Aliases:** every alias in `alias_map` has a refcount. Aliases with refcount 0 are skipped in FROM. Subquery aliases must not clash, which is why `bump_prefix` exists.
- **Sticky filters:** `filter_is_sticky` keeps join reuse across chained `filter()` calls for multi-valued relations.
- **Slicing:** a sliced query cannot be filtered, reordered, or have distinct fields changed (`can_filter`). `combine` raises `TypeError` on a sliced query.
- **Lookup errors:** unknown fields raise `FieldError` with the list of choices. Non-filterable expressions raise `NotSupportedError`.
- **Having:** conditions containing aggregates go to HAVING, so `Query.where` may hold aggregates until the compiler splits it.
- **`execute_sql` return values:** SINGLE returns one row trimmed to `col_count`, or `None`. CURSOR returns an open cursor, which the caller must close. NO_RESULTS returns `None`. MULTI returns a list, or a lazy generator when `chunked_fetch` is true and the backend supports it.
- **Update:** `UpdateQuery.add_update_values` raises `FieldError` for reverse relations and many-to-many fields.
- **Combinators:** all parts must have the same number of columns, or the database raises an error. Sub-features such as LIMIT inside parts depend on `supports_slicing_ordering_in_compound`.

## Tests
There is no dedicated test directory. The code is covered by `tests/queries`, `aggregation`, `aggregation_regress`, `expressions`, `expressions_case`, `expressions_window`, `lookup`, `update`, `delete`, `delete_regress`, `select_for_update`, `custom_lookups`, `null_queries` and `or_lookups`.

```
./t python tests/runtests.py queries aggregation update delete --settings=test_sqlite
./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket7371 -v 2
```
`tests/runtests.py` takes app labels and dotted test paths. Check that the `./t` environment already provides settings before adding `--settings`.
