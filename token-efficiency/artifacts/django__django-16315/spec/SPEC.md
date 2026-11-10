# Spec: `django/db/models/` and `django/db/models/sql/` (Django 4.2 alpha)

The ORM core. Model classes, fields, managers and QuerySets build a `sql.Query` tree. A `SQLCompiler` turns that tree into SQL for a `django.db.backends` connection. Paths below are relative to `django/db/models/`.

## Modules

### Model layer
- `base.py`: `ModelBase` (metaclass) and `Model`.
  - `ModelBase.__new__` builds `_meta` (`Options`), registers fields, creates `DoesNotExist`/`MultipleObjectsReturned`, adds the default `objects` manager and registers the model in `apps`.
  - `Model` provides `save`/`asave`, `save_base`, `delete`, `refresh_from_db`, `full_clean`/`clean_fields`/`validate_unique`/`validate_constraints`, `check()`, `from_db`, pickling and `get_FOO_display`.
  - `save()` runs `_save_table`, which does an UPDATE then an INSERT, or a forced one. `force_insert` and `force_update` together raise `ValueError`.
  - Saving with an unsaved related object raises `ValueError`.
- `options.py`: `Options` (`Model._meta`). It holds `fields`, `concrete_fields`, `many_to_many`, `get_field()`, `pk`, `db_table`, `ordering`, `constraints`, `indexes`, `unique_together` and `base_manager`/`default_manager`. Many properties are `cached_property`, and `_expire_cache` invalidates them. `normalize_together` and `make_immutable_fields_list` are helpers.
- `fields/`
  - `__init__.py`: `Field` and the concrete field types, plus `NOT_PROVIDED`. `Field.get_db_prep_value`, `to_python`, `contribute_to_class`, `deconstruct` and `clone` are the extension points.
  - `related.py`: `ForeignKey`, `OneToOneField`, `ManyToManyField`, `ForeignObject`.
  - `reverse_related.py`: `ForeignObjectRel`, `ManyToOneRel`, `ManyToManyRel`, `OneToOneRel`.
  - `related_descriptors.py`: attribute descriptors and related managers.
  - `related_lookups.py`: `RelatedExact`, `RelatedIn` and similar lookups.
  - `files.py`: `FileField`, `ImageField`.
  - `json.py`: `JSONField` and its key transforms.
  - `mixins.py`, `proxy.py`: `CheckFieldDefaultMixin`, `OrderWrt`.
- `manager.py`: `BaseManager`, `Manager` (= `BaseManager.from_queryset(QuerySet)`), `ManagerDescriptor` and `EmptyManager`. Public `QuerySet` methods are copied onto the manager unless they set `queryset_only=True` or are private. `ManagerDescriptor` blocks access via model instances and abstract models.
- `deletion.py`: `Collector` and the `on_delete` handlers `CASCADE`, `PROTECT`, `RESTRICT`, `SET`, `SET_NULL`, `SET_DEFAULT` and `DO_NOTHING`. It also defines `ProtectedError` and `RestrictedError`, both subclasses of `IntegrityError`.
  - `Collector` gathers related objects (`collect`), fast-deletes where possible (`can_fast_delete`), sorts models by dependency, sends `pre_delete`/`post_delete`, and then `delete()` runs inside `transaction.atomic`.
  - It returns `(total_count, {label: count})`.
- `signals.py`: `ModelSignal` (accepts a lazy `"app.Model"` string as sender) and the signals `pre_init`, `post_init`, `pre_save`, `post_save`, `pre_delete`, `post_delete`, `m2m_changed` and `class_prepared`.
- `constraints.py`: `BaseConstraint`, `CheckConstraint`, `UniqueConstraint` (conditions, expressions, `deferrable`, `include`, `opclasses`), `Deferrable`.
- `indexes.py`: `Index`, `IndexExpression`.
- `enums.py`: `Choices`, `IntegerChoices`, `TextChoices`, `ChoicesMeta`.
- `constants.py`: `LOOKUP_SEP = "__"`.
- `utils.py`: `make_model_tuple`, `resolve_callables`, `AltersData`, namedtuple helpers.
- `__init__.py`: the public `django.db.models` namespace, which re-exports everything above plus `Q`, `F`, `Prefetch`, aggregates and expressions. `aggregates.py` holds `Aggregate`, `Count`, `Sum`, `Avg`, `Min`, `Max`, `StdDev` and `Variance`.

### Query layer
- `query.py`
  - `QuerySet` is lazy and chainable. Every filtering method returns a clone via `_chain()`/`_clone()`. Evaluation populates `_result_cache` and happens on iteration, `len`, `bool`, `list`, slicing with a step, `get`, `count`, `exists`, `first`, `aggregate` and so on.
  - `QuerySet` also provides `filter`/`exclude`/`get`/`create`/`get_or_create`/`update_or_create`/`bulk_create`/`bulk_update`/`update`/`delete`/`values`/`values_list`/`annotate`/`alias`/`order_by`/`distinct`/`select_related`/`prefetch_related`/`only`/`defer`/`using`/`select_for_update`/`union`/`intersection`/`difference`/`in_bulk`/`iterator`/`explain`/`raw`.
  - Row construction is done by the `*Iterable` classes: `ModelIterable`, `ValuesIterable`, `ValuesListIterable`, `NamedValuesListIterable` and `FlatValuesListIterable`.
  - Other classes and functions: `RawQuerySet`, `Prefetch`, `prefetch_related_objects`, `RelatedPopulator` (for `select_related`), `EmptyQuerySet` (an `isinstance` marker only).
- `query_utils.py`: `Q` (a boolean-combinable tree, `&`, `|`, `~`), `DeferredAttribute`, `RegisterLookupMixin` (per-class lookup and transform registry), `FilteredRelation`, `select_related_descend`, `refs_expression`.
- `expressions.py`: `Expression`/`BaseExpression`/`Combinable`, `F`, `Value`, `Func`, `ExpressionWrapper`, `Case`/`When`, `Subquery`/`Exists`/`OuterRef`, `Window`, `OrderBy`, `Col`, `Ref`, `RawSQL`. The protocol is `resolve_expression(query, allow_joins, reuse, summarize, for_save)`, then `as_sql(compiler, connection)`, plus `output_field`.
- `lookups.py`: `Lookup`, `Transform`, `BuiltinLookup`, `Exact`, `IExact`, `In`, `Range`, `IsNull`, `Contains` and the other string lookups, `Regex`, the comparison lookups and `YearLookup`. Each defines `lookup_name`, `process_lhs`/`process_rhs` and `as_sql`.
- `functions/`: SQL functions. `text.py` (`Upper`, `Concat`, ...), `math.py`, `datetime.py` (`Trunc*`, `Extract*`, `Now`), `comparison.py` (`Cast`, `Coalesce`, `Greatest`, `Least`, `NullIf`, `Collate`, `JSONObject`), `window.py` (`Rank`, `Lag`, `RowNumber`, ...) and `mixins.py`.

### `sql/`
- `sql/query.py`: `Query`, the central, mutable query description, which is also a `BaseExpression` and so can be used as a subquery.
  - It holds `alias_map`, `where`, `select`, `annotations`, `group_by`, `order_by`, `low_mark`/`high_mark`, `distinct`, `select_related`, `combined_queries`, `deferred_loading`, `extra` and `used_aliases`.
  - Main methods: `add_q`, `build_filter`, `solve_lookup_type`, `names_to_path`, `setup_joins`, `trim_joins`, `join`/`promote_joins`/`demote_joins`, `resolve_lookup_value`, `build_lookup`, `add_annotation`, `set_limits`, `get_aggregation`, `get_count`, `has_results`, `exists`, `chain`/`clone`, `combine`, `add_ordering`, `add_select_related`, `add_deferred_loading`, `get_compiler(using, connection)`.
  - Other items: `RawQuery`, `JoinPromoter` (decides INNER or LEFT OUTER for each join under AND/OR/negation), `get_order_dir`.
  - Unknown fields raise `FieldError` listing the choices. Using joins in a context that forbids them also raises `FieldError`. A multi-valued relation in `exclude` triggers `split_exclude`, which builds a subquery.
- `sql/compiler.py`: `SQLCompiler`.
  - `as_sql()` returns `(sql, params)`.
  - `execute_sql(result_type)` accepts `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS` and `ROW_COUNT`.
  - It also has `results_iter`, `pre_sql_setup`, `get_select`, `get_order_by`, `get_group_by`, `get_from_clause`, `get_related_selections`, `as_subquery_condition`, `explain_query` and `has_results`.
  - Subclasses: `SQLInsertCompiler` (bulk insert and `returning_fields`), `SQLUpdateCompiler`, `SQLDeleteCompiler` and `SQLAggregateCompiler`.
  - Compound queries (`UNION` and the like) are built here. If the backend does not support slicing or ordering in subqueries, that raises `DatabaseError`.
  - `EmptyResultSet` (raised by `WhereNode` or `In` with an empty list) makes MULTI return an empty iterator, and SINGLE return `None`.
  - Backends can override the compiler through `connection.ops.compiler(name)`. The names are `SQLCompiler`, `SQLInsertCompiler` and so on, and `django.db.backends.*.compiler` modules subclass them.
- `sql/subqueries.py`: `DeleteQuery`, `UpdateQuery` (`add_update_values`, `add_related_update`), `InsertQuery`, `AggregateQuery`.
- `sql/where.py`: `WhereNode` (AND/OR tree with `negated`; `as_sql` raises `EmptyResultSet` or `FullResultSet`), `NothingNode`, `ExtraWhere`, `SubqueryConstraint`.
- `sql/datastructures.py`: `Join` (table, parent alias, join type `INNER`/`LOUTER`, `join_field`, `filtered_relation`), `BaseTable`, `MultiJoin`, `Empty`.
- `sql/constants.py`: `GET_ITERATOR_CHUNK_SIZE=100`, `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`, `ORDER_DIR`, `INNER`, `LOUTER`.

## How the pieces fit
1. `Model.objects` is a `Manager`. `Manager.get_queryset()` returns `QuerySet(model, using=...)`, which creates `sql.Query(model)`.
2. `QuerySet.filter(**kw)` calls `Query.add_q(Q(...))`. That resolves each `a__b__lookup` through `names_to_path` into joins (`Join`) and a `Lookup` object, and stores them in `query.where`.
3. Evaluation calls `query.get_compiler(using).execute_sql(...)`. The compiler walks the query, calls `as_sql` on expressions and lookups, and runs the SQL on `connections[using]`. Rows go back through an `*Iterable` into model instances via `Model.from_db`.
4. Writes (`save`, `bulk_create`, `update`, `delete`) use `InsertQuery`, `UpdateQuery` or `DeleteQuery` and the matching compiler. `Collector` handles cascades.

**Outside callers**
- `django.db.backends.*`: operations, schema editors and introspection read `Options`, `Field` and `Index`/`Constraint`. Backends subclass the compilers.
- `django.db.migrations`: uses `Field.deconstruct`/`clone`, `Options` and `ModelState`.
- `django.apps`: calls `ModelBase` registration and `Options` setup.
- `django.core.management` (`checks`, `serializers`): use `Model.check` and `_meta`.
- `django.contrib.admin`, `django.forms.models` (`ModelForm`) and `contrib.contenttypes`, `contrib.postgres`, `contrib.gis`: subclass `Field`, `Func`, `Lookup` and `Aggregate`, and use `_meta` and `QuerySet`.
- `django.db.__init__` and `django.db.utils` supply `connections` and `router`. `router.db_for_read`/`db_for_write` pick `using`.

## Behaviour callers rely on
- **Laziness:** building a QuerySet runs no SQL. Querysets are immutable-by-chaining, so each method returns a new object. Methods that return objects (`get`, `first`, `count`, `exists` and others) hit the DB.
- **`get()`:** raises `Model.DoesNotExist` if there are no rows and `MultipleObjectsReturned` if there are several. It slices to `MAX_GET_RESULTS` (21) to bound the query.
- **Slicing:** a negative index raises `ValueError`. A slice with `[a:b]` sets limits. After slicing, `filter`/`order_by` and similar calls raise `TypeError`. `.none()` yields an `EmptyResultSet` path with no query.
- **Combining:** `qs1 & qs2` and `|` need the same model, otherwise `TypeError`/`ValueError`. Unions, intersections and differences are limited in later operations, and `NotSupportedError` is raised for unsupported ones.
- **`values()`/`values_list()`:** `values_list(flat=True)` accepts only one field (`TypeError` otherwise). `named=True` is incompatible with `flat`.
- **Updates and deletes:** `update()` and `delete()` are not allowed on sliced querysets (`TypeError`) or after `distinct(fields)`. `update()` returns a row count. `delete()` returns `(total, per_model)`, and both clear the result cache.
- **`bulk_create`:** it does not call `save()` or send signals. It sets the pk only on backends that support `can_return_rows_from_bulk_insert`. `batch_size` must be positive, and it rejects conflicting `update_conflicts`/`ignore_conflicts` options.
- **`get_or_create`/`update_or_create`:** both run in `atomic` and retry on `IntegrityError`.
- **Aggregation/annotation:** names must not conflict with a model field (`ValueError`). `aggregate()` returns a dict, and a default alias is only derived for simple expressions (otherwise `TypeError`).
- **Filtering:** `Q` combines with `&`/`|`/`~`. `filter(x=None)` is treated as `isnull`, except for `exact` lookups on rhs `None` where only `exact` and `iexact` are allowed (`ValueError` otherwise). A filter on a field that spans a multi-valued relation within the same `filter()` call reuses joins. Separate `filter()` calls get new joins.
- **Transactions:** `select_for_update` outside `atomic` raises `TransactionManagementError` on backends that need it. `Model.save()` in a multi-table inheritance chain runs in `atomic`.
- **`Options`:** `_meta` is read-only after `apps.ready`. Cached properties are cleared with `apps.clear_cache()`. `Meta` attributes that are not recognised raise `TypeError`.
- **Deferred fields:** `DeferredAttribute` loads them on access via `refresh_from_db(fields=[...])`.
- **Pickling:** both QuerySets and Models check the Django version when unpickling (`RuntimeWarning` on mismatch).

## Tests
Tests live in `tests/`, and the runner is `tests/runtests.py`. There is no pytest configuration.

```
./t python tests/runtests.py queries --parallel 1
./t python tests/runtests.py basic expressions lookup model_fields delete
./t python tests/runtests.py queries.tests.Queries1Tests.test_name
```

Relevant labels:
- **Queries and models:** `queries`, `basic`, `lookup`, `expressions`, `expressions_case`, `expressions_window`, `aggregation`, `annotations`, `db_functions`, `model_fields`, `model_inheritance`, `delete`, `delete_regress`, `bulk_create`, `update`, `select_related`, `prefetch_related`, `custom_managers`, `constraints`, `indexes`, `model_options`, `model_regress`, `many_to_many`, `many_to_one`, `one_to_one`, `foreign_object`, `raw_query`.
- **Other:** `get_or_create`, `defer`, `ordering`, `model_enums`, `signals`, `queryset_pickle`, `null_queries`.

The default database is SQLite, from `tests/test_sqlite.py` (use `--settings=` to change it). `--parallel N` and `-v 2` are also supported.
