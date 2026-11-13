# Specification: `django/db/models/` (Django 3.2 alpha)

The ORM: model definitions, fields, managers, lazy querysets, expressions, lookups, SQL generation, deletion, constraints and indexes. Public API is re-exported from `django/db/models/__init__.py` (`__all__` is the concatenation of submodule `__all__`s plus explicit names). `base.Model` and the related fields are imported last there to avoid circular imports; keep that order.

## Modules

### Models and metadata
- `base.py`: `ModelBase` (metaclass) and `Model`.
  - `ModelBase.__new__` creates `Meta`/`_meta` (`Options`), per-model `DoesNotExist` and `MultipleObjectsReturned`, inherits fields from abstract bases, sets up multi-table-inheritance parent links and proxies, adds `objects` if no manager exists, and registers the class in `django.apps`. Abstract models are not registered.
  - `Model` provides `__init__`, `from_db`, `save`/`save_base`/`_save_table` (UPDATE then INSERT fallback), `delete`, `refresh_from_db`, `full_clean`/`clean_fields`/`validate_unique`, `check()`, `get_FOO_display`, `get_next_by_FOO`, and pickling (`__reduce__`, `model_unpickle`).
  - Also `ModelState` (`adding`, `db`, `fields_cache`), `DEFERRED`, and order-with-respect-to helpers.
- `options.py`: `Options` (`Model._meta`). Holds `Meta` options, `concrete_fields`, `local_fields`, `many_to_many`, `get_fields()`, `get_field(name)`, `pk`, `parents`, `related_objects`, `app_label`, `db_table`, `ordering`, `constraints`, `indexes`, `swappable`. Field lists are cached (`cached_property`) and cleared by `_expire_cache`. Also `normalize_together`.
- `manager.py`: `BaseManager` (`from_queryset` copies public QuerySet methods onto a manager class), `Manager`, `ManagerDescriptor` (blocks access from instances and abstract models), `EmptyManager`. `get_queryset()` returns `_queryset_class(model, using=self._db, hints=self._hints)`. Managers with `use_in_migrations` are deconstructible.
- `signals.py`: `pre_init`, `post_init`, `pre_save`, `post_save`, `pre_delete`, `post_delete`, `m2m_changed`, `class_prepared`. `ModelSignal` accepts lazy `"app.Model"` senders.
- `enums.py`: `Choices`, `IntegerChoices`, `TextChoices` (`ChoicesMeta` adds `.choices`, `.labels`, `.values`, `.names`).
- `utils.py`: `make_model_tuple`, `resolve_callables`, namedtuple helpers. `constants.py`: `LOOKUP_SEP = '__'`.

### Fields (`fields/`)
- `fields/__init__.py`: `Field` (base) and all concrete scalar fields (`CharField`, `IntegerField`, `DateTimeField`, `DecimalField`, `UUIDField`, `AutoField`/`BigAutoField`/`SmallAutoField`, and others).
  - `Field` is a `RegisterLookupMixin`. Its main hooks are `contribute_to_class`, `get_prep_value`, `get_db_prep_value`, `from_db_value`, `to_python`, `get_default`, `check()`, `deconstruct`, `clone`, `db_type`, `formfield`, `get_col`, `cast_db_type`.
  - `NOT_PROVIDED` is the sentinel for "no default". `creation_counter` orders fields.
  - Defaults: `null=False`, `blank=False`, `editable=True`, `unique=False`.
  - Only one `primary_key` is allowed. Auto fields are forced `blank=True`, and `AutoField` must be a primary key.
- `fields/related.py`: `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, plus `create_many_to_many_intermediary_model`. Lazy related-model resolution goes through `lazy_related_operation` and `apps`. `ForeignKey` requires `on_delete`. Relations to unresolved models are completed on `class_prepared`.
- `fields/related_descriptors.py`: attribute descriptors: `ForwardManyToOneDescriptor`, `ForwardOneToOneDescriptor`, `ReverseOneToOneDescriptor`, `ReverseManyToOneDescriptor` (`create_reverse_many_to_one_manager`), `ManyToManyDescriptor` (`create_forward_many_to_many_manager`). The managers provide `add/remove/clear/set/create/get_or_create/update_or_create`. The related-manager methods `set`, `add`, and the others are disabled on m2m with a non-auto `through` model, unless `through_defaults` is passed.
- `fields/reverse_related.py`: `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`. These are the reverse side that appears in `_meta.get_fields()`.
- `fields/related_lookups.py`: `RelatedExact`, `RelatedIn`, `RelatedLessThan`, and so on. They convert model instances to the target key.
- `fields/files.py`: `FieldFile`, `FileDescriptor`, `FileField`, `ImageField`, `ImageFileDescriptor`. `fields/json.py`: `JSONField` plus its key transforms and lookups. `fields/mixins.py`: `FieldCacheMixin`. `fields/proxy.py`: `OrderWrt`.

### Querying
- `query.py`:
  - `QuerySet` is lazy and chainable. Every chaining method calls `_chain()` or `_clone()` and returns a new queryset. Results are cached in `_result_cache` on first evaluation (iteration, `len`, `bool`, `list`, slicing with a step).
  - `QuerySet` methods: `filter`, `exclude`, `get`, `create`, `get_or_create`, `update_or_create`, `bulk_create`, `bulk_update`, `count`, `exists`, `in_bulk`, `iterator`, `values`, `values_list`, `annotate`, `aggregate`, `order_by`, `distinct`, `select_related`, `prefetch_related`, `defer`/`only`, `union`/`intersection`/`difference`, `update`, `delete`, `raw`, `using`, `select_for_update`, `extra`, `dates`/`datetimes`.
  - Iterables: `ModelIterable`, `ValuesIterable`, `ValuesListIterable`, `NamedValuesListIterable`, `FlatValuesListIterable`. `RawQuerySet`, `Prefetch`, `prefetch_related_objects`, `RelatedPopulator`, `EmptyQuerySet` (only for `isinstance`).
- `query_utils.py`: `Q` (a `tree.Node` supporting `&`, `|`, `~`), `DeferredAttribute`, `RegisterLookupMixin`, `FilteredRelation`, `select_related_descend`, `InvalidQuery`.
- `lookups.py`: `Lookup`, `Transform`, the builtin lookups (`Exact`, `In`, `Contains`, `IsNull`, `Range`, `Regex`, the `Year*` family, and others). Lookups are registered on fields with `Field.register_lookup`.
- `expressions.py`: `Combinable` (operator overloads), `BaseExpression`, `Expression`, `F`, `OuterRef`, `Func`, `Value`, `RawSQL`, `Col`, `Ref`, `ExpressionWrapper`, `When`/`Case`, `Subquery`/`Exists`, `OrderBy`, `Window`/`WindowFrame`.
  - The expression protocol is `resolve_expression(query, allow_joins, reuse, summarize, for_save)`, then `as_sql(compiler, connection)`. The `as_<vendor>` methods override it per backend. `output_field` is inferred from the source expressions and raises `FieldError` when it is mixed or missing.
- `aggregates.py`: `Aggregate` (`Func` with `filter` and `distinct`) and `Avg`, `Count`, `Max`, `Min`, `StdDev`, `Sum`, `Variance`. `functions/` holds the database functions: `text.py`, `math.py`, `datetime.py` (`Extract*`, `Trunc*`, `Now`), `comparison.py` (`Cast`, `Coalesce`, `Greatest`, `Least`, `NullIf`), `window.py` (`Rank`, `RowNumber`, `Lag`, and others).

### SQL layer (`sql/`)
- `sql/query.py`: `Query` (a `BaseExpression` subclass) holds the whole state of a statement. That state is `where`, `alias_map`, `select`, `annotations`, `order_by`, `group_by`, `combinator`, `select_related`, `deferred_loading`, and the limits.
  - Key methods: `add_q`, `build_filter`, `solve_lookup_type`, `names_to_path`, `setup_joins`, `trim_joins`, `join`, `promote_joins`/`demote_joins` (via `JoinPromoter`), `resolve_lookup_value`, `add_annotation`, `get_aggregation`, `get_count`, `has_results`, `combine`, `clone`, `chain`.
  - Also `RawQuery`.
- `sql/compiler.py`: `SQLCompiler` (`as_sql`, `execute_sql`, `results_iter`, `get_select`, `get_order_by`, `get_group_by`), `SQLInsertCompiler`, `SQLDeleteCompiler`, `SQLUpdateCompiler`, `SQLAggregateCompiler`. A query obtains its compiler via `query.get_compiler(using)`, which delegates to `connection.ops.compiler(name)`.
- `sql/subqueries.py`: `DeleteQuery`, `UpdateQuery`, `InsertQuery`, `AggregateQuery`. `sql/where.py`: `WhereNode` (AND/OR/negation; raises `EmptyResultSet` when nothing can match), `NothingNode`, `ExtraWhere`. `sql/datastructures.py`: `Join`, `BaseTable`, `MultiJoin`. `sql/constants.py`: `GET_ITERATOR_CHUNK_SIZE=100`, `MULTI`/`SINGLE`/`CURSOR`/`NO_RESULTS`, `ORDER_DIR`, `INNER`/`LOUTER`.

### Other
- `deletion.py`: `Collector` (`collect`, `can_fast_delete`, `delete`) gathers related objects, honoring `on_delete`. The handlers are `CASCADE`, `PROTECT`, `RESTRICT`, `SET`, `SET_NULL`, `SET_DEFAULT`, `DO_NOTHING`. Errors are `ProtectedError` and `RestrictedError` (both `IntegrityError`). `delete` runs in a transaction, sends signals, and returns `(total, {label: count})`.
- `constraints.py`: `BaseConstraint`, `CheckConstraint`, `UniqueConstraint` (`fields`, `name`, `condition`, `deferrable`, `include`, `opclasses`), `Deferrable`. `indexes.py`: `Index` (`fields`, `name`, `condition`, `include`, `opclasses`, `db_tablespace`; auto-names via `set_name_with_model`). Both are consumed by schema editors and migrations through `create_sql`/`remove_sql`/`constraint_sql` and `deconstruct`.

## Request flow
`Model.objects.filter(...)` goes `Manager` → `QuerySet` → `Query.add_q` → `build_filter`, which resolves the field path through `Options` and joins and then builds a `Lookup` into a `WhereNode`. Evaluation goes `QuerySet._fetch_all` → `ModelIterable` → `query.get_compiler(db).execute_sql` → `SQLCompiler.as_sql` → DB cursor. Rows are turned into instances by `Model.from_db`, with converters from the field and the backend.

## Callers
- Inside `django/db`: `backends/*` (the schema editor, operations, `compiler` module names, features), `migrations/*` (state, autodetector, operations use `Options`, `Field.deconstruct`, `Index` and constraints) and `django/db/utils`.
- Outside: `contrib` (admin, auth, contenttypes with `GenericForeignKey`, GIS fields and lookups, postgres fields and expressions, sessions), `django/forms/models.py`, `django/core/serializers`, `django/core/management`, `django/test`, `django/apps`.

## Behaviours callers rely on
- **`get()`**:
  - It raises `Model.DoesNotExist` for no row and `MultipleObjectsReturned` for more than one.
  - It fetches at most `MAX_GET_RESULTS` (21) rows, and clears ordering if the query is not sliced.
  - `get()` on a combinator query (`union` and similar) is `NotSupportedError`.
- **Slicing**: a negative index or negative slice raises `ValueError`/`AssertionError`. A sliced queryset cannot be filtered, ordered or updated again, and raises `TypeError` ("Cannot filter a query once a slice has been taken"). `qs[n]` runs `LIMIT 1 OFFSET n` and raises `IndexError` if empty.
- **`create`/`save`**: `create` is `save(force_insert=True)`. `save()` with a pk set tries UPDATE and falls back to INSERT. `update_fields` is validated against concrete fields, and an empty list is a no-op. Saving unsaved related objects raises `ValueError`.
- **`bulk_create`**: it returns the objects, sets pks only if the backend supports it, and rejects multi-table-inheritance children. `batch_size` is capped by the backend maximum. `bulk_update` requires pks and non-empty fields.
- **`update()`**: returns the number of rows matched. It does not call `save` or send signals, and it cannot span joins in the assigned fields. `delete()` is rejected after `distinct(fields)` or on a sliced queryset.
- **Missing or invalid names**: `FieldError` for unknown fields or lookups ("Cannot resolve keyword"), `FieldDoesNotExist` from `Options.get_field`, `EmptyResultSet` when a `WhereNode` can never match (an empty `__in`, for example). Compilers turn that into an empty result.
- **`values()` and `annotate`**: an annotation name that clashes with a model field raises `ValueError`. `values_list(flat=True)` needs exactly one field. `aggregate()` returns a dict, with keys auto-named `field__func` if the aggregate is a single-field one and no alias is given.
- **Filtering**: an unrecognised lookup on a field falls back to `exact`. `exact` with `None` becomes `IS NULL`; `__in` skips `None`. Filtering on a multi-valued relation across separate `filter()` calls creates separate joins, while in a single call it reuses them. `exclude` produces a subquery for multi-valued relations.
- **Deferred loading**: `DeferredAttribute` loads a missing field with `refresh_from_db(fields=[name])` on first access.
- **Lazy-evaluation invariants**: querysets are never mutated by chaining. A queryset is pickled after evaluation, and `__deepcopy__` does not copy the result cache. Do not evaluate a queryset in `__init__`/`__repr__` beyond the `REPR_OUTPUT_SIZE` (20) preview.
- **Model validity**: `Model.check()` and `Field.check()` return lists of `checks.Error`/`Warning` with ids like `models.E###` and `fields.E###`. Checks run via `manage.py check`, never on import.
- **Field `deconstruct()`**: it must return only non-default kwargs, because migrations are built from it. Changing it changes generated migrations.

## Tests
The runner is `tests/runtests.py`. Run it inside the project environment:

```
./t python tests/runtests.py queries                  # a whole test app
./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket7107 --parallel 1
./t python tests/runtests.py basic model_fields lookup expressions --parallel 1
```

Test apps relevant to this code: `basic`, `queries`, `lookup`, `expressions`, `expressions_case`, `expressions_window`, `aggregation`, `aggregation_regress`, `annotations`, `db_functions`, `delete`, `delete_regress`, `model_fields`, `model_inheritance`, `model_meta`, `model_options`, `constraints`, `indexes`, `model_indexes`, `many_to_many`, `many_to_one`, `one_to_one`, `foreign_object`, `prefetch_related`, `select_related`, `custom_managers`, `bulk_create`, `update`, `get_or_create`, `field_deconstruction`, `invalid_models_tests`, `schema`, `migrations`. The default database is SQLite (`tests/test_sqlite.py`). Use `--settings=` to choose another.
