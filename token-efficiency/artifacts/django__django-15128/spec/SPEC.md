# Spec: `django/db/models/sql/`

This package is the SQL layer of the ORM. `QuerySet` (`django/db/models/query.py`) holds a `Query`, which is a backend-independent description of a statement. A `SQLCompiler` turns that description into SQL and runs it.

## Modules

### `__init__.py`
Re-exports `Query`, `AND`, `OR`. It also star-imports `query` and `subqueries`, so `from django.db.models import sql` gives `sql.Query`, `sql.UpdateQuery` and so on.

### `constants.py`
- `GET_ITERATOR_CHUNK_SIZE = 100`.
- Result-type markers for `execute_sql`: `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`.
- `ORDER_DIR`, which maps `'ASC'`/`'DESC'` to `(dir, opposite)`.
- Join types `INNER` and `LOUTER`.

### `query.py`
- `Query(BaseExpression)` is the central mutable statement model.
  - Main state:
    - `alias_map`: alias to `Join`/`BaseTable`.
    - `alias_refcount`, `table_map`, `external_aliases`.
    - `where`: a `WhereNode`.
    - `select`, `annotations`, `extra`, the annotation and extra masks.
    - `group_by`: `None`, `True`, or a tuple.
    - `order_by`, `low_mark`/`high_mark`, `distinct`/`distinct_fields`.
    - `select_related`, deferred-loading state, `combinator`/`combined_queries`.
    - `filter_is_sticky`, `subquery`, `used_aliases`.
  - The class attribute `compiler = 'SQLCompiler'` is the name of the compiler class to use.
  - `get_compiler(using=None, connection=None, elide_empty=True)` raises `ValueError` if neither `using` nor `connection` is given. It resolves the class through `connection.ops.compiler(name)`, which lets backends such as MySQL override compilers (`compiler_module` in `backends/*/operations.py`).
  - Cloning:
    - `clone()` copies the mutable dicts, the `where`, and the annotations.
    - `chain()` clones and resets the sticky-filter state.
    - `relabeled_clone()` clones with aliases renamed.
  - Filtering:
    - `add_q`/`_add_q`/`build_filter` turn `Q` objects and kwargs into `WhereNode` children.
    - `build_lookup` and `try_transform` resolve lookups and transforms.
    - `solve_lookup_type` and `names_to_path` resolve `__` paths.
    - `setup_joins`, `join`, `trim_joins` and `join_parent_model` build the joins.
    - `split_exclude` builds the subquery for multi-valued `exclude()`.
    - `JoinPromoter` decides INNER versus LEFT OUTER across AND/OR branches.
    - `promote_joins` and `demote_joins` change a join's type.
    - `check_filterable` raises `NotSupportedError` for expressions with `filterable=False`. `check_related_objects` raises `ValueError` for a wrong model instance.
  - Aggregation: `get_aggregation` runs an aggregate query and may wrap the query in a subquery through `AggregateQuery`. `get_count` is a `COUNT(*)` through `get_aggregation`. `exists` and `has_results` check existence. `explain` returns the plan.
  - Select/order/limit:
    - `add_fields`, `set_values`, `add_ordering`, `clear_ordering`, `set_group_by`, `set_limits`/`clear_limits`, `add_distinct_fields`, `add_select_related`, `add_extra`, deferred loading (`add_deferred_loading`, `add_immediate_loading`, `get_loaded_field_names`, `deferred_to_data`), annotation masks, `add_annotation`.
    - `combine(rhs, connector)` implements `&` and `|` on querysets.
  - Subquery use:
    - `Query` is itself an expression: `resolve_expression` clones it, sets `subquery=True`, and bumps alias prefixes via `bump_prefix`. `as_sql` wraps the SQL in parentheses.
    - `change_aliases` asserts that the old and new alias sets are disjoint.
- `RawQuery` backs `Manager.raw()`. It has `params_type` (`dict`, `tuple` or `None`) and iterates over rows.
- Helpers: `get_order_dir`, `add_to_dict`, `is_reverse_o2o`, `get_field_names_from_opts`, `get_children_from_q`.

### `subqueries.py`
`Query` subclasses, each selecting its compiler:
- `DeleteQuery` (`SQLDeleteCompiler`): `delete_batch(pk_list, using)` deletes in chunks of `GET_ITERATOR_CHUNK_SIZE`. `do_query` runs a single delete and returns the rowcount.
- `UpdateQuery` (`SQLUpdateCompiler`): `values` holds `(field, model, value)` triples. `add_update_values` raises `FieldDoesNotExist` for unknown fields, and `FieldError` if it is given a many-to-many or reverse field. `add_related_update` handles parent-model fields, which `get_related_updates` turns into separate `UpdateQuery` objects. `update_batch` updates by pk list.
- `InsertQuery` (`SQLInsertCompiler`): has `fields`, `objs`, `raw`, `ignore_conflicts`, and is filled by `insert_values`.
- `AggregateQuery` (`SQLAggregateCompiler`): wraps `inner_query` as a subquery.

### `where.py`
- `AND`/`OR` connectors.
- `WhereNode(tree.Node)`: the WHERE/HAVING tree.
  - `as_sql` compiles children through `compiler.compile`. It tracks empty and full children:
    - An empty AND raises `EmptyResultSet`.
    - A fully-matching node returns `('', [])`.
    - Negation inverts both outcomes.
    - Negated output is `NOT (...)`.
  - `split_having` separates aggregate-containing parts into HAVING.
  - `relabel_aliases`, `clone`, `resolve_expression` (marks `resolved`), `contains_aggregate` and `contains_over_clause` (both cached).
- `NothingNode`: always raises `EmptyResultSet`.
- `ExtraWhere`: the raw SQL and params from `extra(where=...)`.
- `SubqueryConstraint`: a legacy multi-column `IN` constraint. It uses `as_subquery_condition`.

### `datastructures.py`
- `MultiJoin(Exception)`: raised when a multi-valued join is hit and `allow_many=False`.
- `Empty`: a bare class used for cheap copying.
- `Join`: a table join. It has `table_name`, `parent_alias`, `table_alias`, `join_type`, `join_field`, `nullable`, `filtered_relation`.
  - `as_sql` builds the `LEFT OUTER JOIN … ON …` text.
  - `equals` compares ignoring alias, and `identity` is used for reuse.
  - `relabeled_clone` renames aliases.
  - `promote_join` and `demote_join` change `join_type`.
- `BaseTable`: the initial `FROM` table. It has the same interface as `Join`, and its `join_type` is `None`.

### `compiler.py`
- `SQLCompiler(query, connection, using, elide_empty=True)`.
  - `as_sql(with_limits=True, with_col_aliases=False)` returns `(sql, params)`. It calls `pre_sql_setup`, which calls `setup_query`, `get_select`, `get_order_by`, `where.split_having` and `get_group_by`. It also handles combinators (`get_combinator_sql`), `select_for_update`, distinct, limits, and subqueries.
  - Errors from `as_sql`:
    - It raises `EmptyResultSet` for impossible filters. If `elide_empty` is False, a union branch is not elided.
    - It raises `NotSupportedError` for unsupported combinator or backend features.
    - It raises `DatabaseError` for `select_for_update` outside a transaction or on a sliced query. Other ordering and distinct combinations also raise `DatabaseError`.
  - `execute_sql(result_type=MULTI, chunked_fetch=False, chunk_size=100)`:
    - On `EmptyResultSet` it returns `iter([])` for `MULTI` and `None` otherwise, without touching the DB.
    - `CURSOR` returns the open cursor, and the caller must close it.
    - `SINGLE` returns the first row trimmed to `col_count`, or `None`.
    - `NO_RESULTS` returns `None`.
    - Otherwise it returns a list, or a lazy iterator if `chunked_fetch` is supported.
  - `results_iter` applies converters (`get_converters`, `apply_converters`). `has_results` is used by `exists`. `explain_query`.
  - `get_default_columns`, `get_related_selections` (`select_related`), `find_ordering_name`, `get_from_clause`, `get_select_for_update_of_arguments`, `quote_name_unless_alias`, `compile(node)` (uses the `as_<vendor>` method if present).
  - `klass_info` and `annotation_col_map` are used by `ModelIterable` to build instances.
- `SQLInsertCompiler`: `as_sql` returns a list of `(sql, params)` pairs. `execute_sql(returning_fields)` returns the inserted ids or returned rows, according to backend features.
- `SQLDeleteCompiler`: `as_sql` uses a single-table `DELETE`, or a `pk IN (subquery)` when there are joins.
- `SQLUpdateCompiler`: `as_sql` returns `('', ())` when there are no values. `execute_sql` returns the row count of the main query, and runs related updates. `pre_sql_setup` turns multi-table updates into a `pk IN` query, and may first select the ids.
- `SQLAggregateCompiler`: `SELECT aggs FROM (inner) subquery`.
- `cursor_iter` yields row batches and always closes the cursor.

## Interactions

Callers from outside this package:
- `QuerySet` (`query.py`) creates `sql.Query(model)` and, in methods such as `delete`, `update`, `count` and `aggregate`, calls `query.chain()`/`clone()`, `query.get_compiler(using)`, and the compiler's `execute_sql`, `results_iter` and `has_results`.
- `ModelIterable` uses `compiler.select`, `klass_info` and `annotation_col_map`.
- `Collector` (`deletion.py`) uses `DeleteQuery`/`UpdateQuery`.
- `QuerySet.delete`, `_update` and `_insert` (used by `Model.save()`) build `DeleteQuery`, `UpdateQuery` and `InsertQuery`.
- `lookups.py` and `expressions.py` (`Subquery`, `Exists`) use `Query` as an expression.
- Other users: `constraints.py`, `indexes.py`, `backends/base/schema.py`, `contrib/postgres`, `contrib/gis`, `contenttypes/fields.py`, `fields/related_lookups.py` and `backends/oracle/operations.py` (`WhereNode`).
- Backends subclass compilers, for example `backends/mysql/compiler.py`.

Inside the package: `Query` builds `Join` and `BaseTable` instances and a `WhereNode`. `Query.get_compiler` instantiates a compiler. The compiler reads `query` state and calls `as_sql` on the `where`, the joins and the expressions. Compiled expressions call back with `compiler.compile`.

## Invariants and edge cases
- A `Query` is mutable. Always `clone()`/`chain()` before changing a query that is shared.
- Aliases: `alias_refcount[alias] == 0` means the join is unused and is omitted from `FROM`. The first alias is the table name. Later ones are `T<n>` (prefix via `alias_prefix`), so subqueries use `bump_prefix` to avoid collisions.
- Slicing is stored as `low_mark`/`high_mark`. Once a query is sliced, `can_filter()` is False and filtering raises `TypeError`.
- Join promotion: filters on multi-valued relations reuse joins only within the same `filter()` call. OR makes joins LEFT OUTER, and AND demotes them.
- `set_empty()` adds a `NothingNode`. A query with such a node compiles to `EmptyResultSet`.
- Parameters are always returned separately from the SQL, never interpolated. `str(query)` interpolates for debugging only.

## Tests
From the repo root, using `./t`:
```
./t python tests/runtests.py queries update delete raw_query expressions aggregation lookup select_related ordering
```
The most relevant suites are `queries` (the main one), `update`, `delete`, `delete_regress`, `raw_query`, `null_queries`, `select_for_update`, `update_only_fields`, `force_insert_update` and `expressions`. Run a single test with `./t python tests/runtests.py queries.tests.Queries1Tests.test_name`. Use `--parallel=1` when debugging.
