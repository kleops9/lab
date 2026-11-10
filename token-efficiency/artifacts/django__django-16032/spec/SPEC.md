# Spec: `django/db/models/fields/` and `django/db/models/sql/`

Django 4.2 alpha. These two packages are the ORM's column-definition layer (`fields`) and its query-building/SQL-generation layer (`sql`).

## 1. `django/db/models/fields/`

| File | Purpose / main names |
|---|---|
| `__init__.py` | `Field` (base, line ~113) and all concrete scalar fields: `BooleanField`, `CharField`, `TextField`, `IntegerField` (+Big/Small/Positive*), `AutoField`/`BigAutoField`/`SmallAutoField` (via `AutoFieldMixin`, `AutoFieldMeta`), `FloatField`, `DecimalField`, `DateField`, `DateTimeField`, `TimeField`, `DurationField`, `UUIDField`, `BinaryField`, `EmailField`, `URLField`, `SlugField`, `GenericIPAddressField`, `FilePathField`, `NullBooleanField` (removed-from-use, check error), etc. Also sentinel `NOT_PROVIDED`. |
| `related.py` | `RelatedField`, `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, helpers `resolve_relation`, `lazy_related_operation`, `create_many_to_many_intermediary_model`. |
| `reverse_related.py` | Reverse-side descriptors of relations (not Fields): `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`. Accessible as `opts.related_objects`. |
| `related_descriptors.py` | Instance attribute descriptors and related managers: `ForwardManyToOneDescriptor`, `ForwardOneToOneDescriptor`, `ReverseOneToOneDescriptor`, `ReverseManyToOneDescriptor`, `ManyToManyDescriptor`, factories `create_reverse_many_to_one_manager`, `create_forward_many_to_many_manager`. |
| `related_lookups.py` | Lookups for relation fields: `RelatedIn`, `RelatedExact`, `RelatedLessThan`… `RelatedIsNull`, `MultiColSource`, `get_normalized_value`. They turn model instances/tuples into target-field values. |
| `files.py` | `FileField`, `ImageField`, `FieldFile`, `ImageFieldFile`, `FileDescriptor`, `ImageFileDescriptor`. |
| `json.py` | `JSONField`, `KeyTransform` (+`KeyTextTransform`), JSON lookups (`DataContains`, `ContainedBy`, `HasKey*`, `KeyTransform*` lookups), `compile_json_path`. |
| `mixins.py` | `FieldCacheMixin` (per-instance related-object cache: `get_cache_name`, `get_cached_value`, `is_cached`, `set_cached_value`, `delete_cached_value`), `CheckFieldDefaultMixin` (warns on mutable defaults). |
| `proxy.py` | `OrderWrt` (the `_order` field for `order_with_respect_to`). |

### Field contract
- `Field.__init__` keyword defaults: `null=False`, `blank=False`, `editable=True`, `default=NOT_PROVIDED`, `db_index=False`, `unique=False`, `primary_key=False`, `db_column=None`. `creation_counter` orders fields in declaration order (auto fields use a negative counter).
- Lifecycle: `contribute_to_class(cls, name)` calls `set_attributes_from_name` (sets `name`, `attname`, `column`, `verbose_name`), registers the field in `cls._meta`, and installs a `DeferredAttribute` descriptor. `deconstruct()` returns `(name, path, args, kwargs)` containing only non-default kwargs; migrations depend on it, so new constructor args must be added there. `clone()` rebuilds from `deconstruct()`.
- Value flow: Python → DB is `get_prep_value` → `get_db_prep_value(connection, prepared)` → `get_db_prep_save`; DB → Python is `from_db_value` (optional, wired by the compiler as a converter) and `to_python` (used by `clean` and deserialization; raises `ValidationError` with codes such as `invalid`). `clean()` = `to_python` → `validate` (choices, null, blank; raises `ValidationError`) → `run_validators`.
- `get_default()` returns the default (calling it if callable). With no default it returns `None` if the field disallows empty strings, or is `null` (and the backend doesn't treat `""` as NULL); otherwise `""`.
- `check()` returns a list of `checks.Error`/`Warning` (ids `fields.E…`/`W…`), e.g. CharField requires `max_length` (`fields.E120`).
- `db_type(connection)` uses `connection.data_types`; returns `None` for fields with no column (e.g. `ManyToManyField`).
- Lookups: `Field` is a `RegisterLookupMixin`; `get_lookup`/`get_transform` resolve names like `exact`, `icontains`, `in`. `get_col(alias)` returns an `expressions.Col`; `cached_col` is the cached form for the base table.
- Relations: `ForeignKey` requires an `on_delete` (positional or kw; `TypeError` otherwise), its column is `<name>_id` (`attname`), and its `db_type` copies the target's `rel_db_type`. `ForeignObject.get_path_info()` / `get_reverse_path_info()` return `PathInfo` tuples that `Query.names_to_path` consumes to build joins. Lazy string references resolve through `lazy_related_operation` once the apps registry loads the target model. `ManyToManyField` auto-creates an intermediary model unless `through=` is given; `symmetrical`, `related_name='+'` and `db_table` affect that.- Files: `FileField.upload_to` may be a string with strftime codes or a callable `(instance, filename)`; `pre_save` commits unsaved `FieldFile`s to storage; DB stores the name string.
- JSON: serialises with `json.dumps(encoder=…)`; on backends without native JSON (SQLite uses JSON1, MySQL, Oracle) key lookups use per-vendor `as_<vendor>`; `None` stored as JSON `null` vs SQL `NULL` differ (`Value(None, JSONField())` vs `null=True`).

## 2. `django/db/models/sql/`

| File | Purpose / main names |
|---|---|
| `__init__.py` | Re-exports `Query`, subquery classes, `AND`, `OR`, `XOR`. |
| `constants.py` | `GET_ITERATOR_CHUNK_SIZE`=100; result-type markers `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`; `ORDER_DIR`; join types `INNER`, `LOUTER`. |
| `query.py` | `Query(BaseExpression)` — the mutable, cloneable representation of a statement; `RawQuery`; `JoinPromoter`; `get_order_dir`; `get_field_names_from_opts`, `get_children_from_q`. |
| `compiler.py` | `SQLCompiler` and `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`; `cursor_iter`. Backends subclass these (`django/db/backends/*/compiler.py`) via `connection.ops.compiler(name)`. |
| `where.py` | `WhereNode` (tree of lookups with `AND`/`OR`/`XOR` connectors, `negated`), `NothingNode`, `ExtraWhere`, `SubqueryConstraint`. |
| `datastructures.py` | `Join` (table join info → `as_sql`), `BaseTable`, `MultiJoin` exception, `Empty`. |
| `subqueries.py` | `DeleteQuery`, `UpdateQuery`, `InsertQuery`, `AggregateQuery`. |

### Query
- Created by `QuerySet` (`sql.Query(model)`); every public mutator operates on a clone — callers use `query.chain()`/`clone()` (`chain` also resets per-use state such as `used_aliases`). Never mutate a query shared with another queryset.
- Key state: `alias_map` (alias → `Join`/`BaseTable`), `table_map`, `alias_refcount`, `where`, `having`/`qualify`, `select`, `annotations`, `group_by` (`None`, `True`, or tuple), `order_by`, `low_mark`/`high_mark`, `distinct`, `select_related`, `extra`, `combinator`, `filter_is_sticky`.
- `get_compiler(using=None, connection=None, elide_empty=True)`: needs one of `using`/`connection`; the default alias is `DEFAULT_DB_ALIAS`.
- Filtering: `add_q(Q)` → `_add_q` → `build_filter(filter_expr, …)` which splits `field__lookup` via `solve_lookup_type`, calls `setup_joins` (using `names_to_path`, `Field.get_path_info`), `trim_joins`, `build_lookup`, and returns `(WhereNode clause, needed_inner)`. Unknown field names raise `FieldError` listing choices; a lookup on a multi-valued relation uses `allow_many`; `MultiJoin` is caught in `split_exclude` to produce a subquery for `exclude()`. `None` with `exact` becomes `isnull=True`; `None` for any other lookup raises `ValueError`. Joins are INNER by default and promoted to LOUTER by `JoinPromoter`/`promote_joins` for `OR`, negation and nullable FKs; `demote_joins` reverses it. Join aliases are reused according to `reuse`/`can_reuse` (multi-valued filters in separate `filter()` calls get new joins; the same call reuses).
- `resolve_lookup_value` resolves `F()`/expressions in the RHS; `resolve_ref` resolves names in annotations/aggregates/ordering, raising `FieldError` for unknown or joins-not-allowed.
- Aggregates: `get_aggregation(using, added_aggregate_names)` returns a dict; wraps in a subquery (`AggregateQuery`) when sliced, distinct, grouped, or when existing annotations require it. `get_count` returns an int (adds `Count("*")`). `exists()` clears ordering/select, applies `LIMIT 1`; `has_results` executes it.
- `set_limits(low, high)` is cumulative relative to existing marks and clamps; if `high<=low` result is empty (`set_empty`). Sliced queries cannot be filtered/ordered later (checked in `QuerySet`, not here).
- `combine(rhs, connector)` implements `&`/`|`; asserts same model, neither sliced, same distinct flag (`AssertionError`).
- `add_ordering` validates names (`FieldError` on invalid) and accepts expressions; `clear_ordering(force, clear_default)`.
- `EmptyResultSet` (from `django.core.exceptions`) is raised while compiling `WhereNode.as_sql` (e.g. `NothingNode`, empty `IN`); `SQLCompiler.as_sql` lets it propagate unless `elide_empty=False`, in which case a `0=1`-style query is emitted for some cases such as combinators/subqueries.

### Compiler
- `as_sql(with_limits=True, with_col_aliases=False)` returns `(sql, params)`; calls `pre_sql_setup` (`setup_query`, `get_order_by`, `where`/`having` compile, `get_group_by`), then `get_select`, `get_from_clause`, limits via `connection.ops.limit_offset_sql`, combinators (`UNION`, etc.), `FOR UPDATE` options. Ordering by columns not in select is added for `DISTINCT`.
- `execute_sql(result_type=MULTI, chunked_fetch=False, chunk_size=…)` returns: `SINGLE` → one row or `None`; `MULTI` → iterator of row chunks (`cursor_iter`) or a list when the backend cannot stream; `CURSOR` → open cursor; `NO_RESULTS` → `None`. An `EmptyResultSet` yields `iter([])` for MULTI, `None` otherwise.
- `results_iter` applies converters (backend and field `from_db_value`) per column.
- `SQLInsertCompiler.execute_sql(returning_fields)` returns inserted PK rows when the backend supports `RETURNING`/last-insert-id; honours `bulk_batch_size`, `ignore_conflicts`, `update_conflicts`. `SQLUpdateCompiler.execute_sql` returns the affected row count (and updates related rows via multiple queries when needed); `SQLDeleteCompiler` uses a single `DELETE` unless joins force a subquery (`pk__in`); MySQL/Oracle overrides handle that.

### Subquery classes
`DeleteQuery.delete_batch(pk_list, using)`, `delete_qs`; `UpdateQuery.add_update_values/add_update_fields/add_related_update`; `InsertQuery(fields, objs, on_conflict, …)`, `insert_values`; `AggregateQuery(model, inner_query)`.

## 3. Callers and fit
- Inbound: `django/db/models/base.py` (`Model.save`/`delete`, uses `Field` API and `sql.UpdateQuery`/`InsertQuery`), `query.py` (`QuerySet` owns a `Query`, calls `get_compiler`, `add_q`, `chain`, `get_aggregation`, …), `manager.py`, `deletion.py` (`Collector` uses `DeleteQuery`, `UpdateQuery`), `expressions.py`/`lookups.py`/`query_utils.py` (`Q`, `FilteredRelation`, `RegisterLookupMixin`), `options.py` (fields registry, `PathInfo`), `constraints.py`/`indexes.py` (build `Query`), `backends/*/schema.py` (`Field.db_type`, `db_parameters`, `Query` for check constraints), `backends/*/operations.py`, `django/forms` (`formfield`), `django/core/checks`, `serializers`, migrations (`deconstruct`, `clone`), `contrib/admin`, `contenttypes`, `postgres`, `gis` (custom fields/lookups/compilers).
- Flow: `Model._meta` holds `Field`s → `QuerySet.filter()` → `Query.add_q` → `Field.get_lookup`/`get_path_info` → `WhereNode` of lookups → `connection.ops.compiler(...)(query, connection, using).as_sql()` → cursor → converters → model instances (`ModelIterable` in `query.py`).
- `fields` imports `sql` lazily (inside methods) to avoid cycles; `sql.query` imports `fields` types (e.g. `AutoField`) at module level.

## 4. Tests
Django's runner, from the repo root: `./t python tests/runtests.py <labels>` (uses SQLite by default; prints `OK`). Examples:
- `./t python tests/runtests.py model_fields` (fields; `model_fields.test_jsonfield` for JSON)
- `./t python tests/runtests.py queries lookup expressions aggregation annotations`
- Related: `many_to_many many_to_one one_to_one foreign_object prefetch_related select_related`, `field_deconstruction invalid_models_tests` (checks), `custom_lookups`, `update delete bulk_create`, `model_forms`, `file_storage`, `queryset_pickle`, `null_queries`, `ordering`, `model_inheritance`, `db_functions`.
- Single test: `./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket7107 -v 2`; add `--parallel 1` for debugging.
