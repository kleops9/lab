# Spec: `django/db/models/sql/`

This package is the SQL layer under the ORM. `QuerySet` (`django/db/models/query.py`) builds up a `Query` object. A compiler turns that `Query` into SQL text and parameters and runs it. Nothing here is public API. Callers outside should go through `QuerySet`, `Manager` and `Expression`.

## Modules

| File | Purpose |
|---|---|
| `__init__.py` | Re-exports `Query`, plus `*` from `query` and `subqueries`. Also exports `AND`, `OR` and `XOR`. `__all__` is `["Query", "AND", "OR", "XOR"]`, so the `sql.DeleteQuery` style used elsewhere works through the star imports. |
| `constants.py` | `GET_ITERATOR_CHUNK_SIZE=100`. Cursor result modes `MULTI`, `SINGLE`, `CURSOR` and `NO_RESULTS`. `ORDER_DIR`. Join types `INNER` and `LOUTER`. |
| `datastructures.py` | `Join` and `BaseTable`, the two kinds of entry in `Query.alias_map`. Each has `as_sql`, `relabeled_clone`, `equals` and `identity`. Also `MultiJoin`, an exception carrying `level` and `names_with_path`. `Empty` is a placeholder class used by `Query.clone()`. |
| `where.py` | `WhereNode(tree.Node)` is the WHERE and HAVING tree. `NothingNode`, `ExtraWhere` and `SubqueryConstraint` are leaf types. It also defines the connectors `AND`, `OR` and `XOR`. |
| `query.py` | `Query(BaseExpression)` is the central state object. `RawQuery` backs `Manager.raw()`. `JoinPromoter` decides INNER versus LOUTER joins. Helpers: `get_order_dir`, `add_to_dict`, `is_reverse_o2o`, `get_field_names_from_opts`, `get_children_from_q`. |
| `subqueries.py` | `Query` subclasses `DeleteQuery`, `UpdateQuery`, `InsertQuery` and `AggregateQuery`. Each sets `compiler = "SQL<Name>Compiler"`. |
| `compiler.py` | `SQLCompiler` and `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`. Also `cursor_iter`. |

## How the pieces fit

1. `QuerySet` calls `Query` methods: `add_q`, `add_ordering`, `set_values`, `add_annotation`, `set_limits`, `add_select_related`, `add_extra`, `add_deferred_loading` and others. The state lives in plain attributes on `Query`:
   - `where` (a `WhereNode`)
   - `alias_map`, `alias_refcount` and `table_map`
   - `select`, `annotations`, `order_by` and `group_by`
   - `low_mark` and `high_mark`
   - `distinct` and `distinct_fields`
   - `combinator` and `combined_queries`
   - `select_related`
   - the deferred-loading tuple
2. `Query.get_compiler(using=None, connection=None, elide_empty=True)` looks up `connection.ops.compiler(self.compiler)`. `BaseDatabaseOperations.compiler_module` defaults to `django.db.models.sql.compiler`. Backends can override it; `backends/mysql/compiler.py` subclasses these compilers.
3. `SQLCompiler.as_sql()` calls `pre_sql_setup()` and `setup_query()`. These resolve select columns, ordering, group by and joins, and the joins are added to `query.alias_map` via `get_from_clause`. `execute_sql(result_type)` then runs the query. `results_iter` applies backend and field converters.
4. Aggregation, `exists` and `count` go through `Query.get_aggregation`, `exists`, `has_results` and `get_count`. When the query needs it, `get_aggregation` wraps the original query as a subquery inside an `AggregateQuery`.
5. A `Query` is itself an expression. `resolve_expression` clones it and bumps its aliases. `as_sql` compiles it as a subquery, and `lookups.py` and `expressions.py` rely on this for `__in`, `Exists` and `Subquery`.

### External callers

- `db/models/query.py`:
  - `sql.Query(model)`.
  - `query.chain(sql.UpdateQuery)` for `update`.
  - `query.__class__ = sql.DeleteQuery` in `_raw_delete`.
  - `sql.InsertQuery` for bulk insert.
  - `RawQuery`.
  - the constants `CURSOR` and `GET_ITERATOR_CHUNK_SIZE`.
- `db/models/deletion.py`: `DeleteQuery.delete_batch`, `UpdateQuery.update_batch`.
- `db/models/base.py`: `_do_update` and `_do_insert` go through `QuerySet`.
- Other importers of `Query` or `WhereNode`:
  - `constraints.py`, `indexes.py`, `lookups.py` and `fields/related_lookups.py`
  - `backends/base/schema.py` and `backends/oracle/operations.py`
  - `contrib/postgres/constraints.py`, `contrib/contenttypes/fields.py` and `contrib/gis/.../lookups.py`
- Backends, via `connection.ops.compiler(name)`.

## Behaviour callers rely on

### `Query`

- `Query(model, alias_cols=True)`. `alias_cols=False` makes columns render without a table alias (used for constraints and indexes).
- **`clone()` and `chain(klass=None)`:**
  - `clone()` copies state shallowly. It copies `alias_refcount`, `alias_map`, `where`, annotations, and so on.
  - `chain()` clones, optionally changes class, and resets `used_aliases`. It keeps them only when `filter_is_sticky` is set. After `chain()` mutations don't affect the original.
- **Filtering:**
  - `add_q(Q)` and `build_filter` return `(WhereNode, needed_inner)`.
  - Joins that are multi-valued under `exclude()` go through `split_exclude`, which builds a subquery.
  - Filtering a sliced query raises `TypeError` ("Cannot filter a query once a slice has been taken", from `QuerySet`) and `can_filter()` is False once sliced.
  - `check_filterable` raises `NotSupportedError` for non-filterable expressions.
  - Unknown field names raise `FieldError` with a "Choices are: …" message (from `names_to_path` / `solve_lookup_type`).
- **Joins:** `setup_joins` returns a `JoinInfo`. `trim_joins` removes trailing joins when the FK column suffices. `JoinPromoter` votes per AND/OR group. Under OR the join becomes LOUTER. Under AND it stays INNER, or is demoted to INNER. Refcounts in `alias_refcount` decide which aliases appear in FROM; refcount 0 means the alias is omitted.
- **Aliases:** `bump_prefix` and `change_aliases` relabel aliases so that subqueries don't collide with the outer query. Alias prefix is `T`, giving names like `T3`. `change_aliases` asserts old and new keys are disjoint.
- **Limits:**
  - `set_limits(low, high)` is relative to the existing marks.
  - `low == high` makes the query empty via `set_empty()`, which adds a `NothingNode` to the where clause.
  - `is_empty()` checks for it.
  - `clear_limits()` resets the marks.
- **Ordering:**
  - `add_ordering` validates names. It accepts `"?"`, expressions, and `-` prefixes. Bad names raise `FieldError`.
  - Not-yet-resolved ordering strings can also come from `Meta.ordering`, and `default_ordering` controls whether that is used.
  - `clear_ordering(force=False, clear_default=True)` does nothing if the query is sliced or distinct-by-fields, unless `force=True`.
- **Annotations:**
  - `add_annotation(annotation, alias, is_summary, select)` resolves the expression and stores it in `annotations`. The `annotation_select_mask` limits which are selected.
  - `annotation_select` and `extra_select` are masked views.
  - `set_values` configures `values()` and `values_list()` and the group-by behaviour.
- **Combinators:** `combinator` is `union`, `intersection` or `difference`. `combined_queries` holds the operands. The compiler's `get_combinator_sql` builds the compound statement. `combine(rhs, connector)` implements `|` and `&` on querysets. It raises `TypeError` for different models, a sliced lhs, or mismatched `distinct` or `distinct_fields`. It raises `ValueError` for OR when both sides have `extra(select=...)`.
- **`get_aggregation(using, added_aggregate_names)`** returns a dict, or an empty dict when there is nothing to aggregate. When the query is empty it returns the aggregates' `empty_result_set_value`.
- **`exists(using, limit=True)`** returns a cloned query that selects constant `1 AS a`, with ordering cleared and limit 1. `has_results` runs it and returns a bool.
- **`explain(using, format, **options)`** returns the plan as a string.
- **`__str__`** uses `sql_with_params()` with the default DB. If the query is empty it raises `EmptyResultSet`.
- **`RawQuery(sql, using, params=())`** is iterable and `params_type` is `None` when params is None, `dict` for a Mapping, else `tuple`. Any other value raises `RuntimeError` when executed.

### `WhereNode`

- Its `as_sql(compiler, connection)` return values are:
  - `("", [])` when the node matches everything.  - `EmptyResultSet` is raised when it can match nothing.
  - Otherwise `(sql, params)`.
- AND, OR and XOR logic is counted via `full_needed` and `empty_needed`. XOR is emulated on backends without `supports_logical_xor`.
- `split_having(negated)` separates aggregate conditions (HAVING) from plain ones (WHERE).
- `resolve_expression` resolves the leaves in place on a clone. `clone()` clones the child nodes, and `relabeled_clone(change_map)` relabels aliases.
- `contains_aggregate` and `contains_over_clause` are cached.

### Compilers

- `SQLCompiler.as_sql(with_limits=True, with_col_aliases=False)` returns `(sql, params)`.
  - It raises `EmptyResultSet` if the where clause can't match. With `elide_empty=False` the compiler emits a real query instead, for some aggregate cases.
  - Slicing combined with `select_for_update` raises `NotSupportedError` where unsupported.
  - Unsupported features raise `NotSupportedError`. These include `DISTINCT ON`, `FOR UPDATE` variants, combined-query limits and ordering.
- `execute_sql(result_type=MULTI, chunked_fetch=False, chunk_size=100)` behaves as follows:
  - Returns an empty iterator for MULTI on an empty query.
  - Returns None for the other modes on an empty query.
  - `SINGLE` returns the first row truncated to `col_count`.
  - `CURSOR` hands back the open cursor; the caller must close it.
  - `NO_RESULTS` returns None.
  - MULTI returns a list, or a lazy iterator when `chunked_fetch` is true and the backend supports it.
- `SQLInsertCompiler.execute_sql(returning_fields=None)` returns a list of rows, or the last inserted id. `returning_fields` with more than one object requires `can_return_rows_from_bulk_insert`, otherwise an assertion fails.
- `SQLUpdateCompiler.execute_sql` returns the rowcount of the first non-empty query. The related updates for multi-table inheritance run afterwards.
- `SQLDeleteCompiler.as_sql` emits a single-table DELETE, or uses a subquery when there are joins or the backend requires it.
- `UpdateQuery.add_update_values` rejects m2m fields and non-concrete fields with `FieldError`. Fields from parent models are routed through `add_related_update`.
- `DeleteQuery.delete_batch(pk_list, using)` deletes in chunks of `GET_ITERATOR_CHUNK_SIZE` and returns the total count. `UpdateQuery.update_batch` does the same.

## Invariants and gotchas

- Every `alias_map` value must provide the `Join` interface: `table_name`, `table_alias`, `join_type`, `parent_alias`, `as_sql` and `relabeled_clone`.
- Do not mutate a `Query` that is shared. Call `clone()` or `chain()` first.
- Changing `__class__` (as `_raw_delete` does) works only because the subclasses add no required `__init__` state beyond `Query`. `UpdateQuery` and `InsertQuery` do add state, so use `chain()` for them.
- Circular imports are avoided with function-local imports of `Query`, for example in `lookups.py`.

## Tests

The runner is `tests/runtests.py`. From the repo root:

```
./t python tests/runtests.py queries
./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket1050 --parallel 1
```

The most relevant test apps are `queries`, `aggregation`, `aggregation_regress`, `annotations`, `expressions`, `expressions_window`, `lookup`, `ordering`, `update`, `delete`, `delete_regress`, `bulk_create`, `raw_query`, `select_related`, `or_lookups`, `xor_lookups`, `null_queries`, `custom_lookups`, `select_for_update` and `many_to_many`. Compiler behaviour is also exercised by `tests/backends` and `tests/model_inheritance`.
