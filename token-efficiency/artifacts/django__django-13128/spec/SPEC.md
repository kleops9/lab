# Spec: `django/db/models/` (Django 3.2 alpha)

The ORM. It maps model classes to tables, builds queries lazily, compiles them to SQL, and runs them through `django.db.backends`.

## Layers and call flow

```
Model class (base.py, Options in options.py, fields/)
   └─ Manager (manager.py) ──► QuerySet (query.py) ──► sql.Query (sql/query.py)
                                                         └─ SQLCompiler (sql/compiler.py) ──► DB cursor (django.db.backends)
```

- `Model.objects` is a `ManagerDescriptor`. It is reachable only on the class, not on instances.
- A `Manager` is `BaseManager.from_queryset(QuerySet)`. Each public `QuerySet` method is copied onto the manager as a proxy that calls `get_queryset().method(...)`. Methods with `queryset_only = True` and private methods (leading `_`) are not copied. `alters_data` and `queryset_only` attributes are respected.
- A `QuerySet` is lazy and immutable by convention. Each chain method calls `_chain()`/`_clone()` and returns a new object. The DB is hit only on iteration, `len`, `bool`, slicing with a step, `get`, `count`, `exists` and similar. Results are cached in `_result_cache`.
- A `QuerySet` owns a `sql.Query`. The `Query` holds the where tree, joins (`alias_map`), select, annotations, ordering, limits, and deferred-loading state. `Query.get_compiler(using)` asks the backend connection for its compiler class. `SQLCompiler.as_sql()` returns `(sql, params)`. `execute_sql` runs it.
- Rows come back through an iterable class (`ModelIterable`, `ValuesIterable`, `ValuesListIterable`, `NamedValuesListIterable`, `FlatValuesListIterable`). The class is chosen by `_iterable_class`. `ModelIterable` builds instances via `Model.from_db` and `RelatedPopulator` for `select_related`.

## Modules

### Package `__init__.py`
Re-exports the public API: fields, `Model`, `Manager`, `QuerySet`, `Q`, `F`, `Prefetch`, `FilteredRelation`, expressions, aggregates, constraints, indexes, `deletion` handlers (`CASCADE`, `PROTECT`, `RESTRICT`, `SET`, `SET_NULL`, `SET_DEFAULT`, `DO_NOTHING`), `ProtectedError`, `RestrictedError`, enums, and `signals`. `constants.py` has `LOOKUP_SEP = '__'`. `utils.py` has `make_model_tuple` and `resolve_callables`.

### `base.py`
- `ModelBase` (metaclass). It builds `_meta` (`Options`), `DoesNotExist` and `MultipleObjectsReturned` subclasses, and handles abstract and proxy inheritance and multi-table-inheritance parent links. It adds a default `objects` manager and a default `id` `AutoField` if there's no primary key. It registers the model in `apps`. Lazy relations resolve through `apps` pending operations.
- `Model`:
  - `__init__` accepts positional or keyword field values. It raises `TypeError` for unknown kwargs and `IndexError` for too many args. `DEFERRED` marks unloaded fields.
  - `from_db` is the classmethod used to hydrate from the DB.
  - `save(force_insert, force_update, using, update_fields)` and `save_base`. `save` does UPDATE then INSERT unless the pk is unset or a default applies. It also does `_save_parents`, `_save_table`, `_do_update` and `_do_insert`. `force_insert` with `force_update` raises `ValueError`. Empty `update_fields` is a no-op. Unknown `update_fields` raises `ValueError`.
  - `delete` uses `Collector`. It asserts the pk is not None.
  - `refresh_from_db`, `get_deferred_fields`, `clean`, `full_clean`, `validate_unique`, `check` (system checks), `__eq__`/`__hash__` (pk-based; unsaved instances are unhashable, `TypeError`), `__reduce__`, and `get_FOO_display`/`get_next_by_FOO` helpers.
- Also `ModelState` (`adding`, `db`, `fields_cache`) and `method_set_order`/`method_get_order`.

### `options.py`
`Options` is `Model._meta`. It holds `Meta` options (`db_table`, `ordering`, `unique_together`, `indexes`, `constraints`, `abstract`, `proxy`, `swappable`, `managed`, `default_related_name`, etc.). Unknown Meta attributes raise `TypeError`. It provides `get_fields`, `get_field`, `concrete_fields`, `local_fields`, `many_to_many`, `related_objects`, `pk`, and `parents`. These are `cached_property`s, and `_expire_cache` clears them. `get_field` raises `FieldDoesNotExist`. `normalize_together` converts to a tuple of tuples.

### `query.py`
`QuerySet`, the iterable classes, `RawQuerySet`, `EmptyQuerySet` (only for `isinstance` checks), `Prefetch`, `prefetch_related_objects`, `prefetch_one_level`, `get_prefetcher`, `RelatedPopulator`, and `get_related_populators`.

Behaviours callers rely on:
- `get()` raises `DoesNotExist` if there is no row. It raises `MultipleObjectsReturned` for more than one row, and fetches at most `MAX_GET_RESULTS` (21) rows. It raises `TypeError` on a sliced queryset.
- `filter`, `exclude`, `annotate`, etc. raise `TypeError` when the queryset is sliced (`Cannot filter a query once a slice has been taken`).
- Slicing: negative indices raise `ValueError`/`AssertionError`. A non-step slice returns a new lazy queryset.
- `bulk_create` returns the objs. It assigns pks only on backends with `can_return_rows_from_bulk_insert`. It rejects multi-table-inheritance children (`ValueError`). `batch_size` is capped by the backend.
- `bulk_update(objs, fields, batch_size)` requires saved objs and non-pk concrete fields (`ValueError`). It returns nothing in this version.
- `update()` returns the rows matched. `delete()` returns `(total, {label: count})` via `Collector`. It cannot be used after `distinct(fields)` or on a sliced queryset.
- `update_or_create`, `get_or_create`: atomic. They retry `get` on `IntegrityError`. `defaults` may contain callables.
- `in_bulk`: requires a unique field. `iterator(chunk_size)` streams and ignores prefetch.
- `values`/`values_list(flat=True, named=True)`: `flat` with more than one field raises `TypeError`; `flat` with `named` raises `TypeError`.
- `union`/`intersection`/`difference` build combinators. They raise `NotSupportedError` if the backend doesn't support them or if the operand is unsupported.
- `none()` yields an `EmptyResultSet` query with no DB hit. `using()` sets the alias. `select_for_update` outside a transaction raises `TransactionManagementError` at execution.
- `prefetch_related(None)` clears. `Prefetch` with a queryset and `to_attr` is supported, and conflicting lookups raise `ValueError`.

### `manager.py`
`BaseManager` (with `from_queryset`, `contribute_to_class`, `deconstruct`, `check`, `db_manager`, `get_queryset`, and `creation_counter` ordering), `Manager`, `ManagerDescriptor` (raises `AttributeError` on instances and for abstract or swapped models), and `EmptyManager`. `use_in_migrations` is a flag.

### `query_utils.py`
`Q` (a `tree.Node` combined with `&`, `|`, `~`; `_combine` raises `TypeError` with non-Q operands; an empty Q operand is ignored), `DeferredAttribute` (loads a deferred field via `refresh_from_db`), `RegisterLookupMixin` (class-level lookup and transform registry with `register_lookup`, `get_lookup`, `get_transform`), `FilteredRelation`, `select_related_descend`, `refs_expression`, `check_rel_lookup_compatibility`, and `InvalidQuery` (deprecated).

### `expressions.py`
`BaseExpression` and `Expression` (`resolve_expression`, `as_sql`, `get_source_expressions`, `output_field`, and `contains_aggregate`/`contains_over_clause`). It also has `Combinable` (arithmetic operators), `F`, `OuterRef`, `ResolvedOuterRef`, `Value`, `Func`, `CombinedExpression`, `Col`, `Ref`, `ExpressionList`, `ExpressionWrapper`, `When`, `Case`, `Subquery`, `Exists`, `OrderBy`, `Window`, `WindowFrame`, `RowRange`, `ValueRange`, and `RawSQL`. A missing `output_field` raises `FieldError` ("Cannot resolve expression type, unknown output_field"). Mixed output types in a `CombinedExpression` raise `FieldError`. `F` resolves via `query.resolve_ref`.

### `aggregates.py`
`Aggregate(Func)`: `Avg`, `Count` (`'*'` is allowed; `distinct`), `Max`, `Min`, `StdDev`, `Sum`, and `Variance`. Supports `filter=` and `distinct`. Resolving over another aggregate raises `FieldError`. `Count` and `Sum` default to no `default=` handling in this version.

### `lookups.py`
`Lookup`, `Transform`, `BuiltinLookup`, `FieldGetDbPrepValueMixin`, and the lookup classes `Exact`, `IExact`, `GreaterThan(OrEqual)`, `LessThan(OrEqual)`, `In`, `Contains`, `IContains`, `StartsWith`, `EndsWith`, `Range`, `IsNull`, `Regex`, `IRegex`, and the `Year*` lookups. `IsNull` with a non-bool raises `ValueError`. `In` strips `None` from the RHS and raises `EmptyResultSet` for an empty list. Lookups are registered on fields through `Field.register_lookup`. A new `Transform` plus lookup can be added by registering on a Field or Transform class.

### `constraints.py`, `indexes.py`
`BaseConstraint`, `CheckConstraint(check=Q, name)`, and `UniqueConstraint(fields, name, condition, deferrable, include, opclasses)`. Constraint and index names are required. `Index(fields|expressions, name, condition, opclasses, include)` auto-generates a name through `set_name_with_model` when none is given. Both have `constraint_sql`/`create_sql`/`remove_sql`, `deconstruct`, `clone`, and `__eq__`. `UniqueConstraint` raises `ValueError` for bad fields or deferrable combinations. Used by the schema editors.

### `deletion.py`
`Collector` (`collect`, `add`, `add_field_update`, `can_fast_delete`, `delete`) gathers objects, follows `on_delete` handlers, and sends `pre_delete`/`post_delete`. It deletes in dependency order, inside `transaction.atomic`. Handlers are `CASCADE`, `PROTECT` (raises `ProtectedError`), `RESTRICT` (raises `RestrictedError` unless the object is also cascaded elsewhere), `SET(value)`, `SET_NULL`, `SET_DEFAULT`, and `DO_NOTHING`. Fast delete is used when there are no signals, no cascades, and no generic relations.

### `enums.py`, `signals.py`
`Choices`, `IntegerChoices`, and `TextChoices` (`ChoicesMeta` produces `.choices`, `.labels`, `.values`, `.names`). `signals.py` has `pre_init`, `post_init`, `pre_save`, `post_save`, `pre_delete`, `post_delete`, `m2m_changed`, `class_prepared`, and `ModelSignal` (lazy sender as `"app.Model"`).

### `fields/`
- `__init__.py`: `Field` (`deconstruct`, `get_prep_value`, `get_db_prep_value`, `from_db_value`, `to_python`, `validate`, `clean`, `contribute_to_class`, `check`, `formfield`, `get_internal_type`, `db_type`; creation_counter ordering; `NOT_PROVIDED`). It also has the subclasses `AutoField`, `BigAutoField`, `SmallAutoField`, `BooleanField`, `CharField`, `DateField`, `DateTimeField`, `DecimalField`, `DurationField`, `EmailField`, `FloatField`, `GenericIPAddressField`, `IntegerField` and its variants, `NullBooleanField`, `SlugField`, `TextField`, `TimeField`, `URLField`, `BinaryField`, and `UUIDField`. Field `blank` differs from `null`. `CharField` requires `max_length` (a check, not a raise).
- `related.py`: `ForeignKey`, `OneToOneField`, `ManyToManyField`, `ForeignObject`, and `create_many_to_many_intermediary_model`. `reverse_related.py`: `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, and `ManyToManyRel`. `related_descriptors.py`: the descriptors (`ForwardManyToOneDescriptor`, `ReverseOneToOneDescriptor`, `ReverseManyToOneDescriptor`, `ManyToManyDescriptor`) and the related managers (`add`, `create`, `set`, `remove`, `clear`). `related_lookups.py`: `RelatedExact`, `RelatedIn`, and so on.
  - Related models can be given as a string (lazy). A string that never resolves gives a check error (`fields.E300`).
  - `RelatedObjectDoesNotExist` is raised by a missing forward or reverse one-to-one access.
  - Assigning an instance of the wrong class raises `ValueError`.
  - Many-to-many add/set on an unsaved instance, or with a custom `through`, raises `ValueError`. Since 2.2 `through_defaults` is allowed.
- `files.py`: `FieldFile`, `FileField`, `ImageField`, and their descriptors (use `django.core.files`).
- `json.py`: `JSONField` and key/index transforms.
- `mixins.py` has `FieldCacheMixin`. `proxy.py` has `OrderWrt`.

### `sql/`
- `query.py`: `Query` (`add_q`, `build_filter`, `setup_joins`, `trim_joins`, `join`, `promote_joins`/`demote_joins` via `JoinPromoter`, `add_annotation`, `set_values`, `add_ordering`, `combine`, `get_aggregation`, `get_count`, `has_results`, `resolve_lookup_value`, `names_to_path`, `add_select_related`, `deferred_to_data`, `clone`, `chain`), `RawQuery`, and `get_order_dir`. An unknown field raises `FieldError`. Filtering on a nonexistent lookup raises `FieldError` ("Unsupported lookup").
- `compiler.py`: `SQLCompiler` (`as_sql`, `pre_sql_setup`, `get_select`, `get_order_by`, `get_from_clause`, `execute_sql`, `results_iter`, `has_results`, `get_related_selections`), `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`, and `cursor_iter`. `EmptyResultSet` is caught in `execute_sql` (returns empty or `None`). `FullResultSet` doesn't exist yet.
- `where.py`: `WhereNode` (a `tree.Node` with `AND`/`OR` and negation, split-for-aggregates, `as_sql` that raises `EmptyResultSet` or handles `FullResultSet` by empty SQL), `NothingNode`, `ExtraWhere`, and `SubqueryConstraint`.
- `subqueries.py`: `DeleteQuery`, `UpdateQuery`, `InsertQuery`, and `AggregateQuery`. `datastructures.py`: `Join`, `BaseTable`, `Empty`, and `MultiJoin`. `constants.py`: `GET_ITERATOR_CHUNK_SIZE=100`, `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`, `ORDER_DIR`, `INNER`, and `LOUTER`.

### `functions/`
`Func` subclasses re-exported from `functions/__init__.py`.
- `comparison.py`: `Cast`, `Coalesce`, `Greatest`, `Least`, `NullIf`, `Collate` is not present.
- `datetime.py`: `Extract*`, `Trunc*`, `Now`. Timezone aware.
- `math.py`: `Abs`, `Ceil`, `Floor`, `Round`, `Sqrt`, and so on.
- `text.py`: `Concat`, `Length`, `Lower`, `Upper`, `Substr`, `Trim`, `Replace`, `StrIndex`, `SHA*`, and so on.
- `window.py`: `RowNumber`, `Rank`, `Lag`, `Lead`, `NthValue`, and so on.
- `mixins.py`: `FixDecimalInputMixin` and `NumericOutputFieldMixin`.

## Callers outside the package
- `django.db.backends.*` (the operations, features and schema editors) consume fields, constraints, indexes, and `Query`/compiler classes (`connection.ops.compiler()`).
- `django.db.migrations` uses `ModelState`, `Field.deconstruct`, and `Options`.
- `django.apps` registry (`apps.get_models`, pending lazy operations), `django.core.management` (`dumpdata`, `inspectdb`), `django.core.serializers`, `django.contrib.admin`, `django.contrib.contenttypes`/`auth`, `django.forms.models` (`ModelForm`, `Field.formfield`), `django.core.checks`, and `django.db.transaction` (atomic wrapping).

## Invariants
- Field instances are shared per class; `Field.__deepcopy__` and `clone` give per-model copies.
- `_meta` caches must be expired when models are added via `apps.clear_cache`.
- `Query.clone` must copy mutable state, since querysets share `Query` only via clone.
- Operations on `QuerySet` must not mutate the original, other than the result cache.
- The `using` alias flows `QuerySet._db` → `Query.get_compiler(using)` → connection.

## Tests
Tests live in `tests/`, run through `tests/runtests.py` (unittest-based, with settings `test_sqlite` by default):

```
./t python tests/runtests.py queries basic expressions lookup delete --parallel=1
./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket7107
```

Relevant labels: `queries`, `basic`, `expressions`, `expressions_case`, `expressions_window`, `aggregation`, `aggregation_regress`, `lookup`, `delete`, `delete_regress`, `update`, `model_fields`, `model_inheritance`, `model_meta`, `model_options`, `model_enums`, `constraints`, `indexes`, `model_indexes`, `custom_managers`, `many_to_one`, `many_to_many`, `one_to_one`, `m2m_*`, `prefetch_related`, `select_related`, `db_functions`, `model_regress`, `bulk_create`, `get_or_create`, `update_only_fields`, `custom_lookups`, `signals`, and `schema` (backends).
