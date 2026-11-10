# Spec: `django/db/models/` and `django/db/models/sql/` (Django 4.2 alpha)

The ORM core. `django.db.models` (`__init__.py`) re-exports the public API: `Model`, `QuerySet`, `Manager`, `Q`, `F`, fields, expressions, aggregates, lookups, constraints, indexes, `Prefetch`, `FilteredRelation`, deletion handlers (`CASCADE`, `PROTECT`, …) and enums.

## Layers

Model/Manager → `QuerySet` (lazy, public) → `sql.Query` (mutable query description) → `SQLCompiler` (produces SQL, runs it) → `django.db.backends` (cursor, operations, features).

## Modules (`django/db/models/`)

- `base.py`: `Model` and `ModelBase` (metaclass: builds `_meta`, registers in the app registry, creates `DoesNotExist`/`MultipleObjectsReturned`, inherits Meta, handles abstract/proxy/MTI). `Model.save()`, `save_base()`, `_save_table`, `delete()`, `refresh_from_db()`, `full_clean()`/`validate_unique()`/`validate_constraints()`, `check()`, `from_db()` (classmethod used by iterators to build instances). `Model.__init__` accepts positional values in field order or kwargs; unknown kwargs raise `TypeError`. `DEFERRED` marks unloaded fields.
- `options.py`: `Options` (`Model._meta`): field lookup (`get_field`, `get_fields`, `fields`, `concrete_fields`, `many_to_many`, `related_objects`), `pk`, `db_table`, `ordering`, `constraints`, `indexes`, `swappable`, `label`/`label_lower`. Many properties are `cached_property`; `_expire_cache()` is called when fields are added. `get_field` raises `FieldDoesNotExist`.
- `query.py`: `QuerySet` (see below), iterables (`ModelIterable`, `ValuesIterable`, `ValuesListIterable`, `NamedValuesListIterable`, `FlatValuesListIterable`, `RawModelIterable`), `RawQuerySet`, `Prefetch`, `prefetch_related_objects()`, `RelatedPopulator`, `EmptyQuerySet` (only for `isinstance`).
- `manager.py`: `BaseManager`, `Manager`, `ManagerDescriptor`. `from_queryset()` copies public QuerySet methods onto a manager (unless `queryset_only=True` or name starts with `_`).
- `expressions.py`: `BaseExpression`, `Expression`, `Combinable`, `F`, `OuterRef`, `Value`, `Func`, `Case`/`When`, `Subquery`/`Exists`, `OrderBy`, `Window`/`WindowFrame`, `Col`, `Ref`, `RawSQL`, `ExpressionWrapper`, `CombinedExpression`. Contract: `resolve_expression(query, allow_joins, reuse, summarize, for_save)` returns a resolved copy; `as_sql(compiler, connection)` returns `(sql, params)`; `as_<vendor>` overrides are chosen via `compiler.compile`.
- `aggregates.py`: `Aggregate` (+ `Avg`, `Count`, `Max`, `Min`, `StdDev`, `Sum`, `Variance`). Supports `filter=`, `distinct`, `default=` (wraps in `Coalesce`). Aggregates cannot contain aggregates or be used with window functions improperly (`FieldError`/`TypeError`).
- `lookups.py`: `Lookup`, `Transform`, `BuiltinLookup`, `Exact`, `IExact`, `In`, `Range`, `IsNull`, `Regex`, `Contains`-family, comparisons, `YearLookup` family. Registered via `RegisterLookupMixin` (`query_utils.py`) on fields/transforms.
- `query_utils.py`: `Q` (boolean tree; `&`, `|`, `~`, `^`; connector `AND` default; combining with non-Q raises `TypeError`), `DeferredAttribute`, `RegisterLookupMixin`, `FilteredRelation`, `select_related_descend`, `refs_expression`.
- `deletion.py`: `Collector` (gathers objects, fast-deletes when no signals/cascades, orders deletes, sends signals), `ProtectedError`, `RestrictedError`, on_delete handlers. `Collector.delete()` returns `(total, {label: count})` and runs in one atomic block.
- `constraints.py`: `BaseConstraint`, `CheckConstraint`, `UniqueConstraint` (conditions, expressions, `include`, `deferrable`). `indexes.py`: `Index`, `IndexExpression`. `signals.py`: `pre/post_init|save|delete`, `m2m_changed`, `class_prepared`. `enums.py`: `Choices`, `IntegerChoices`, `TextChoices`. `utils.py`: `make_model_tuple`, `resolve_callables`, `AltersData`. `constants.py`: `LOOKUP_SEP = "__"`.
- `fields/`: `__init__.py` (`Field` and all scalar fields; `NOT_PROVIDED`; `contribute_to_class`, `get_prep_value`, `get_db_prep_value`, `from_db_value`, `deconstruct`, `check`), `related.py` (`ForeignKey`, `OneToOneField`, `ManyToManyField`, `ForeignObject`), `related_descriptors.py` (forward/reverse attribute descriptors and related managers), `reverse_related.py` (`ForeignObjectRel`, `ManyToOneRel`, `ManyToManyRel`, `OneToOneRel`), `related_lookups.py`, `files.py`, `json.py`, `mixins.py`, `proxy.py`.
- `functions/`: DB functions (`Coalesce`, `Cast`, `Lower`, `Now`, `Trunc*`, `Extract*`, math, window like `Rank`, `RowNumber`).

## `django/db/models/sql/`

- `query.py`: `Query` (subclass of `BaseExpression`, so it can be a subquery). Holds `where` (`WhereNode`), `alias_map` (`Join`/`BaseTable`), `select`, `annotations`, `order_by`, `group_by`, `low_mark`/`high_mark`, `distinct`, `combinator`, `select_related`, deferred loading, `extra`. Key methods: `clone()`, `chain()`, `add_q()`, `build_filter()`, `build_lookup()`, `setup_joins()`, `join()`, `promote_joins`/`demote_joins`, `add_annotation()`, `get_aggregation()`, `get_count()`, `exists()`, `set_limits()`, `combine()`, `resolve_expression()`, `get_compiler(using|connection)`, `add_fields`, `set_values`. Also `RawQuery`, `JoinPromoter`.
- `compiler.py`: `SQLCompiler` (`as_sql()` returns `(sql, params)`; `execute_sql(result_type)` with `MULTI`/`SINGLE`/`CURSOR`/`NO_RESULTS`; `results_iter`; `get_select`, `get_order_by`, `get_group_by`, `get_from_clause`; `pre_sql_setup`), `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`. Backends subclass these (e.g. `backends/mysql/compiler.py`); the class names come from `connection.ops.compiler()`.
- `subqueries.py`: `DeleteQuery`, `UpdateQuery`, `InsertQuery`, `AggregateQuery`.
- `where.py`: `WhereNode` (tree with `AND`/`OR`/`XOR`, `negated`; `as_sql` raises `EmptyResultSet` / `FullResultSet`-style signals for always-false/true branches, `split_having_qualify`), `NothingNode`, `ExtraWhere`, `SubqueryConstraint`.
- `datastructures.py`: `Join`, `BaseTable`, `MultiJoin`. `constants.py`: `GET_ITERATOR_CHUNK_SIZE = 100`, `MULTI/SINGLE/CURSOR/NO_RESULTS`, `ORDER_DIR`, `INNER`/`LOUTER`.

## Callers

Inside: `Model`/`Collector`/related descriptors call `QuerySet`/`Query`. Outside: `django.contrib.admin` (changelist, widgets), `contrib.auth`, `contenttypes` (generic relations), `contrib.postgres`/`gis` (subclass fields, lookups, expressions, aggregates), `django.forms.models` (ModelForm, `ModelChoiceField`), `django.core.checks.model_checks`, `django.core.serializers`, `django.db.migrations` (state builds models from `Options`/fields; operations use `deconstruct`), `django.db.backends` (schema editor uses fields, constraints, indexes, `Query`/compiler; operations), generic views (`list.py`).

## Behaviour callers rely on

- **QuerySets are lazy and immutable-by-chaining**: each filter-like method calls `_chain()`/`_clone()` and returns a new object; the SQL runs on iteration, `len`, `bool`, slicing with step, `list()`, `repr` (limited to 21 items), `count`, `exists`, etc. Results are cached in `_result_cache`; `iterator()` bypasses the cache (default chunk size 2000, server-side cursors when supported).
- `get()` raises `Model.DoesNotExist` (none) or `MultipleObjectsReturned` (>1; it fetches up to `MAX_GET_RESULTS = 21`). `first()`/`last()` return `None` when empty and order by pk if unordered.
- `count()`: returns `len(_result_cache)` if already evaluated; otherwise `Query.get_count()` clones the query, adds `Count("*")` as annotation `__count`, and calls `get_aggregation()`. Existing annotations are kept in the query (no stripping of unused ones in this version). The result must equal the full query’s row count, including with distinct, slicing, combinators and existing aggregates (which force a subquery).
- Slicing sets `low_mark`/`high_mark`; negative indexes raise `ValueError`/`AssertionError`; further filtering after slicing raises `TypeError` ("Cannot filter a query once a slice has been taken").
- `filter()/exclude()` take `Q` objects and kwargs; lookups are split on `__`; unknown fields raise `FieldError`; multi-valued relations in one `filter()` call share joins, separate calls do not; `exclude` uses subqueries for multi-valued joins. Empty `__in` lists produce `EmptyResultSet` internally and return no rows without hitting the DB.
- `none()` yields an empty result with no query. Combinators (`union`, `intersection`, `difference`) require compatible columns and limited further operations (`NotSupportedError`).
- `create`, `get_or_create`, `update_or_create` use savepoints/atomic blocks and handle `IntegrityError` races. `bulk_create` returns the objects, sets pks only when the backend supports it, rejects batching with multi-table inheritance, and honors `batch_size`, `ignore_conflicts`, `update_conflicts` (mutually exclusive). `bulk_update` requires saved objects and non-empty fields. `update()` returns rows matched, cannot be sliced, and ignores `select_related`; `delete()` returns `(total, per_model_dict)`, cannot be sliced or used after `values()`/`distinct(fields)`.
- `values()`/`values_list()` change the iterable class; `values_list(flat=True)` needs exactly one field; `named=True` and `flat=True` are mutually exclusive.
- Reads default to `using=self.db` (router `db_for_read`; writes use `db_for_write`).
- Model invariants: `pk` is the `primary_key` field; `save()` does UPDATE then INSERT unless `force_insert`/`force_update`; deferred fields load lazily via `DeferredAttribute`; `_state.adding` and `_state.db` track persistence.
- Async methods (`aget`, `acount`, …) are `sync_to_async` wrappers on the sync ones.

## Running tests

Tests live in `tests/` (e.g. `queries`, `aggregation`, `basic`, `expressions`, `lookup`, `model_fields`, `delete`, `prefetch_related`, `update`, `bulk_create`, `many_to_many`, `foreign_object`). From the repo root:

```
./t python tests/runtests.py queries aggregation --parallel 1
./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket7107
```

The default settings use SQLite. `runtests.py` accepts labels (app, module, class, method), `-v 2`, `--keepdb`, `--debug-sql`.
