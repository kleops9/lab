# Spec: `django/db/models/sql/`

This package is the ORM's SQL layer. It sits between the public QuerySet API (`django/db/models/query.py`) and database backends. A `Query` holds the abstract state of a statement. A `SQLCompiler` turns that state into SQL text and parameters, and runs it.

## Modules

| File | Purpose |
|---|---|
| `__init__.py` | Re-exports `Query`, the `AND`/`OR`/`XOR` constants, and (via `*`) everything in `query.py` and `subqueries.py`. `__all__ = ["Query", "AND", "OR", "XOR"]`. |
| `constants.py` | `GET_ITERATOR_CHUNK_SIZE = 100`. Result-type markers `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`. `ORDER_DIR`. Join types `INNER` and `LOUTER`. |
| `query.py` | `Query`, `RawQuery`, `JoinPromoter`, and helpers (`get_order_dir`, `add_to_dict`, `is_reverse_o2o`, `get_field_names_from_opts`, `get_children_from_q`). |
| `subqueries.py` | `Query` subclasses for non-SELECT statements: `DeleteQuery`, `UpdateQuery`, `InsertQuery`, `AggregateQuery`. |
| `where.py` | WHERE/HAVING tree: `WhereNode`, `NothingNode`, `ExtraWhere`, `SubqueryConstraint`. Defines `AND`, `OR`, `XOR`. |
| `datastructures.py` | `Join` and `BaseTable` (entries of `Query.alias_map`), `MultiJoin` exception, `Empty`. |
| `compiler.py` | `SQLCompiler`, `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`, and `cursor_iter`. |

## Key classes

### `Query(BaseExpression)` (`query.py`)
- **State:**
  - `alias_map`, `alias_refcount`, `table_map`, `external_aliases`, `subq_aliases`, `alias_prefix`, `base_table_class`, `join_class`.
  - `where` (a `WhereNode`) and `where_class`.
  - Select state: `select`, `annotations`, `extra`, `group_by`, `order_by`, `distinct_fields`, `select_related`, the `values_select` tuple, the annotation and extra masks, and the deferred-loading tuple.
  - Slicing state: `low_mark` and `high_mark`.
  - `combinator`, `combined_queries`, `filter_is_sticky`, `max_depth = 5`.
- **Compiler selection:** the class attribute `compiler` is a name. `get_compiler(using=None, connection=None, elide_empty=True)` looks the name up through `connection.ops.compiler(name)`. It raises `ValueError` if neither `using` nor `connection` is given.
- **Cloning:** `clone()` and `chain(klass=None)` copy the query. `__deepcopy__` is just `clone()`. Mutators such as `add_q`, `add_ordering` and `set_limits` change the instance in place. QuerySet clones before calling them.
- **Filtering:**
  - `add_q(Q)` and `add_filter` call `build_where` and `_add_q`, which call `build_filter`. `build_filter` calls `solve_lookup_type`, `setup_joins`, `trim_joins` and `build_lookup`. `try_transform` applies transforms.
  - `build_filter` raises `FieldError` for unknown fields and for non-filterable expressions (`check_filterable`).
  - A multi-valued relation inside an exclude goes through `split_exclude`, which builds a subquery.
  - `JoinPromoter` votes on whether joins become INNER or LOUTER (`promote_joins`, `demote_joins`).
  - `names_to_path` resolves `a__b__c` into `PathInfo`s, and `setup_joins` creates the `Join`s.
- **Aggregation:**
  - `get_aggregation(using, added_aggregate_names)` returns a dict. It wraps the query in an `AggregateQuery` subquery when slicing, distinct, `group_by` or existing aggregates require it.
  - `get_count` returns an int: it adds `Count("*")` and reads `__count`, and returns 0 if the result is `None`.
  - `exists(using, limit=True)` clears the select and ordering and, with `limit=True`, limits to one row.
  - `has_results` and `explain` execute through the compiler.
- **Emptiness:** `set_empty()` adds a `NothingNode` to `where`. It recurses into `combined_queries`. `set_limits` calls it when `low_mark == high_mark`. `is_empty()` checks for a `NothingNode`. `can_filter()` is false once the query is sliced.
- **As an expression:** `Query` can be a subquery. `resolve_expression` clones and relabels aliases, and `as_sql` wraps the compiled SQL in parentheses. `bump_prefix` and `change_aliases` keep outer and inner aliases distinct.
- **Select and ordering:**
  - `set_values`, `add_fields`, `add_extra`, `add_select_related`.
  - `add_deferred_loading`, `add_immediate_loading`, `deferred_to_data`.
  - `add_ordering` accepts field names or expressions and raises `FieldError` on invalid names. `clear_ordering(force=False, clear_default=True)`.
  - `set_group_by`, `combine(rhs, connector)` (used by `&` and `|` on QuerySets), `trim_start`.

### `RawQuery` (`query.py`)
This is the query behind `Manager.raw()`. It holds `sql`, `params` and `using`. It is iterable and executes lazily on a cursor. `params_type` is `dict`, `tuple` or `None`.

### Subqueries (`subqueries.py`)
- **`DeleteQuery`** (compiler `SQLDeleteCompiler`). `delete_batch(pk_list, using)` deletes in chunks of `GET_ITERATOR_CHUNK_SIZE` and returns the total number of rows deleted.
- **`UpdateQuery`** (`SQLUpdateCompiler`). `add_update_values` and `add_update_fields` fill `values`. A field on a parent model goes to `related_updates` through `add_related_update`. `add_update_values` raises `FieldError` for a non-local field that is not a parent link. `update_batch` updates by pk list.
- **`InsertQuery`** (`SQLInsertCompiler`). `insert_values(fields, objs, raw=False)`. Its constructor takes `on_conflict`, `update_fields` and `unique_fields`.
- **`AggregateQuery`** (`SQLAggregateCompiler`). This is the outer query that wraps `inner_query`.

### `WhereNode` (`where.py`)
- It extends `utils.tree.Node`. Its connector is `AND` by default. Children are lookups, nested nodes, or objects with `as_sql`.
- `as_sql` returns `("", [])` for an empty `AND` node. It raises `EmptyResultSet` when the node can match nothing; this is resolved through the connector rules and negation. There is no `FullResultSet` in this version.
- `split_having(negated)` splits the tree into a WHERE part and a HAVING part, because aggregate-containing children must go to HAVING.
- Other methods: `relabel_aliases`, `clone`, `resolve_expression`, `contains_aggregate`, `contains_over_clause`.
- `NothingNode.as_sql` raises `EmptyResultSet`. `ExtraWhere` carries raw SQL from `.extra(where=)`. `SubqueryConstraint` is the multi-column `IN` subquery.

### `Join` and `BaseTable` (`datastructures.py`)
- Both provide `table_name`, `table_alias`, `join_type`, `parent_alias`, `as_sql`, and `relabeled_clone`.
- `Join` also provides `equals` and `identity`, and `demote`/`promote`. It hashes on `identity`, and `equals` ignores `filtered_relation`.
- `MultiJoin` is raised by `names_to_path` when a multi-valued path is not allowed (`allow_many=False`). `build_filter` catches it and calls `split_exclude`. `add_fields` also catches it.

### `SQLCompiler` (`compiler.py`)
- **Entry points:** `as_sql(with_limits=True, with_col_aliases=False)` returns `(sql, params)`. `execute_sql(result_type=MULTI, chunked_fetch=False, chunk_size=...)` executes it. `results_iter`, `has_results`, `explain_query` and `as_subquery_condition` build on those.
- **Setup:** `pre_sql_setup` calls `setup_query` and then computes `select`, `order_by` and `group_by`.
- **SQL assembly:** `get_select`, `get_order_by` (with `_order_by_pairs`, `find_ordering_name`), `get_group_by`, `get_from_clause`, `get_distinct`, `get_related_selections` (`select_related`), `get_select_for_update_of_arguments`, `get_combinator_sql` (union, intersection, difference).
- **Result conversion:** `get_converters` and `apply_converters`.
- **`execute_sql` behaviour:** `result_type` is `MULTI`, `SINGLE`, `CURSOR` or `NO_RESULTS` (passing `None` is treated as `NO_RESULTS`). If the compiler raises `EmptyResultSet` or produces empty SQL, it returns `iter([])` for `MULTI` and `None` otherwise, without touching the database. `SINGLE` returns one row or `None`. `CURSOR` returns the open cursor, which the caller must close. `MULTI` returns an iterator that closes its cursor when exhausted (`cursor_iter`).
- **`elide_empty=True`:** if the WHERE clause raises `EmptyResultSet`, `as_sql` re-raises it. When `elide_empty` is false, it emits `0 = 1` as the WHERE instead, so the SQL is valid and returns no rows. `get_aggregation` passes it through so that aggregates over empty sets still return a row. Combined and nested compilers inherit the flag.
- **Subclasses:**
  - `SQLInsertCompiler` has `as_sql`, which returns a list of `(sql, params)` pairs. `execute_sql(returning_fields)` returns the generated values. `prepare_value` rejects expressions that contain aggregates or are unresolved.
  - `SQLDeleteCompiler.as_sql` emits a plain `DELETE` when there is a single alias and no self-referencing subquery. Otherwise it emits `DELETE ... WHERE pk IN (subquery)`.
  - `SQLUpdateCompiler.execute_sql` returns the row count and runs the related updates. `pre_sql_setup` may pre-select pks when joins are involved.
  - `SQLAggregateCompiler.as_sql` selects the outer aggregates `FROM (inner)`.

## How they fit together

1. `QuerySet` (`django/db/models/query.py`) owns a `sql.Query` in `_query`. Its methods call `Query` mutators (`add_q`, `add_ordering`, `set_values`, and so on).
2. At evaluation, `ModelIterable` and friends call `query.get_compiler(using)`. The compiler calls `execute_sql` and `results_iter`, and uses `klass_info` and `select` to build model instances.
3. `query.get_compiler` resolves the compiler class through `connection.ops.compiler` (`django/db/backends/base/operations.py`). Backends override compilers in `django/db/backends/*/compiler.py`, for example MySQL and Oracle.
4. `QuerySet.update`, `delete`, `_insert` and `bulk_create` build `UpdateQuery`, `DeleteQuery` and `InsertQuery`.
5. `django/db/models/deletion.py` uses `DeleteQuery.delete_batch` and `UpdateQuery.update_batch`.
6. Other callers: `django/db/models/lookups.py` and `fields/related_lookups.py`; `constraints.py` and `indexes.py`; `backends/base/schema.py`; `contrib/gis/db/models/sql`, `lookups` and `functions`; and `contrib/postgres/constraints.py`.
7. Expressions in `django/db/models/expressions.py` call back into `query.resolve_ref`, `compiler.compile`, `compiler.quote_name_unless_alias` and `query.promote_joins`. Lookups (`lookups.py`) compile through `compiler.compile`.

## Invariants and gotchas
- `alias_refcount` marks live joins. A join with refcount 0 is omitted from FROM. `unref_alias` and `ref_alias` maintain it. `change_aliases` asserts that the new and old alias sets are disjoint.
- The base table's alias is created lazily. `get_initial_alias` creates it. The base table is never LOUTER.
- After `set_limits`, `can_filter()` is false. QuerySet raises `TypeError("Cannot filter a query once a slice has been taken.")`. `Query.combine` raises `TypeError` for sliced operands, different base models, or mismatched distinct.
- Combined queries (`union` and similar) keep operands in `combined_queries`. Operations such as `set_empty` must recurse into them.
- `Query.clone()` copies `where`, the annotation and extra dicts, and `alias_map`. If you add instance state to `Query`, copy it in `clone()`.
- Compiler caches such as `select`, `klass_info` and `annotation_col_map` are valid only after `setup_query` or `pre_sql_setup`. Do not call `get_select` twice on the same compiler.
- `Query.__str__` and `sql_with_params` use the default DB connection. They raise `EmptyResultSet` for empty queries.

## Tests
Tests are run through the project environment, using Django's own runner:

```
./t python tests/runtests.py queries                  # main suite for this code
./t python tests/runtests.py queries.test_query queries.test_sqlcompiler
./t python tests/runtests.py aggregation expressions lookup delete update \
    raw_query select_for_update expressions_window custom_lookups
./t python tests/runtests.py queries.test_query.TestQuery   # a single class (dotted label)
```

The most relevant files are `tests/queries/test_query.py`, `tests/queries/test_sqlcompiler.py` and `tests/queries/tests.py`. Also relevant: `tests/queries/test_iterator.py`, `tests/delete`, `tests/update`, `tests/aggregation`, `tests/expressions` and `tests/backends`. Tests run on SQLite by default, and the settings are in `tests/test_sqlite.py`.
