# Spec: `django/db/models/` (Django 3.1 alpha)

The ORM: model definition, fields, querysets, SQL generation, deletion. Public API is re-exported from `django/db/models/__init__.py`.

## Modules

### Models and metadata
- `base.py` — `ModelBase` (metaclass), `Model`, `ModelState`, `Deferred`/`DEFERRED`, `model_unpickle`, order-with-respect-to accessors. `Model` provides `__init__`, `from_db`, `save`/`save_base`/`_save_parents`/`_save_table`, `delete`, `refresh_from_db`, `full_clean`/`clean_fields`/`validate_unique`, `check()` and `get_FOO_display`-style helpers.
- `options.py` — `Options` (`Model._meta`): `get_fields`, `get_field`, `local_fields`, `fields`, `concrete_fields`, `many_to_many`, `related_objects`, `parents`, `pk`, `get_ancestor_link`, `get_parent_list`, `swappable`, `db_table`, `ordering`, `Meta` option validation. Field lists are cached; `_expire_cache` invalidates. `normalize_together`, `make_immutable_fields_list` live here too.
- `manager.py` — `BaseManager`, `Manager`, `ManagerDescriptor`, `EmptyManager`; `from_queryset` copies public QuerySet methods onto a manager class.
- `constants.py` (`LOOKUP_SEP = '__'`), `utils.py` (`make_model_tuple`), `signals.py` (pre/post init/save/delete, `m2m_changed`, `class_prepared`).

### Querying
- `query.py` — `QuerySet` (lazy, chainable, clones on every filter-like call; `_result_cache` filled on iteration), `RawQuerySet`, `Prefetch`, `prefetch_related_objects`, iterables (`ModelIterable`, `ValuesIterable`, `ValuesListIterable`, `FlatValuesListIterable`, `NamedValuesListIterable`), `EmptyQuerySet`.
- `query_utils.py` — `Q` (boolean-combinable conditions, `&`, `|`, `~`), `DeferredAttribute`, `RegisterLookupMixin`, `FilteredRelation`, `select_related_descend`, `refs_expression`.
- `lookups.py` — `Lookup`, `Transform`, built-ins (`Exact`, `IExact`, `In`, `Contains`, `Range`, `IsNull`, `Regex`, comparison lookups, date-part lookups).
- `expressions.py` — `Expression`/`Combinable`, `F`, `Value`, `Col`, `Ref`, `Func`, `ExpressionWrapper`, `Case`/`When`, `Subquery`, `Exists`, `OrderBy`, `Window`, `OuterRef`, `RawSQL`.
- `aggregates.py` — `Aggregate`, `Avg`, `Count`, `Max`, `Min`, `StdDev`, `Sum`, `Variance`.
- `functions/` — database functions: `comparison` (Cast, Coalesce, Greatest, Least), `datetime` (Extract*, Trunc*, Now), `math`, `text`, `window` (Rank, Lag, ...), shared `mixins`.

### SQL layer (`sql/`)
- `query.py` — `Query`: the SQL-agnostic query tree (`where`, `alias_map`, `select`, `annotations`, `join` promotion/demotion, `setup_joins`, `build_filter`, `add_q`, `resolve_lookup_value`, `combine`, `get_aggregation`). Also `RawQuery`.
- `compiler.py` — `SQLCompiler` (`as_sql`, `execute_sql`, `results_iter`, ordering/grouping/select_related setup), `SQLInsertCompiler`, `SQLUpdateCompiler`, `SQLDeleteCompiler`, `SQLAggregateCompiler`. Per-backend compilers are obtained via `connection.ops.compiler()`.
- `subqueries.py` — `DeleteQuery`, `UpdateQuery`, `InsertQuery`, `AggregateQuery`.
- `where.py` — `WhereNode` (tree with AND/OR, negation), `ExtraWhere`, `NothingNode`, `SubqueryConstraint`; `as_sql` raises `EmptyResultSet` (from `django.core.exceptions`) when a node can match nothing.
- `datastructures.py` — `Join`, `BaseTable`, `Empty`. `constants.py` — `GET_ITERATOR_CHUNK_SIZE`, `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`, `ORDER_DIR`, `INNER`/`LOUTER`.

### Fields (`fields/`)
- `__init__.py` — `Field` base and all concrete scalar fields (`AutoField`, `CharField`, `IntegerField`, `DateTimeField`, `DecimalField`, etc.; no JSONField in this version), `NOT_PROVIDED`. Key hooks: `contribute_to_class`, `get_prep_value`, `get_db_prep_value`, `from_db_value`, `to_python`, `validate`, `clean`, `deconstruct`, `check`.
- `related.py` — `ForeignObject`, `ForeignKey`, `OneToOneField`, `ManyToManyField`, `create_many_to_many_intermediary_model`, `lazy_related_operation`.
- `related_descriptors.py` — attribute descriptors (`ForwardManyToOneDescriptor`, `ForwardOneToOneDescriptor`, `ReverseOneToOneDescriptor`, `ReverseManyToOneDescriptor`, `ManyToManyDescriptor`, and related managers).
- `reverse_related.py` — `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`. `related_lookups.py` — `RelatedExact`, `RelatedIn`, etc. `files.py` — `FileField`, `ImageField`, `FieldFile`. `mixins.py` — `FieldCacheMixin`. `proxy.py` — `OrderWrt`.
- Other: `constraints.py` (`BaseConstraint`, `CheckConstraint`, `UniqueConstraint`), `indexes.py` (`Index`), `deletion.py` (`Collector`, `CASCADE`, `PROTECT`, `SET_NULL`, `SET`, `SET_DEFAULT`, `DO_NOTHING`, `ProtectedError`), `enums.py` (`Choices`, `IntegerChoices`, `TextChoices`).

## How it fits together
1. Class creation: `ModelBase.__new__` builds `Options`, attaches fields via `add_to_class` → `Field.contribute_to_class`, registers in `django.apps.apps` (`apps.register_model`), and sends `class_prepared`. Relations to not-yet-defined models resolve lazily (`lazy_related_operation`).
2. `Model.objects` (a `Manager`) → `QuerySet` → `sql.Query` → `SQLCompiler` → `connection.ops`/`django.db.backends` cursor. Results turn back into instances via `Model.from_db`.
3. Writes: `Model.save` → `_save_table` → `InsertQuery`/`UpdateQuery`; `QuerySet.update/bulk_create/delete` use the `sql.subqueries` classes; deletes go through `deletion.Collector`.

Callers outside: `django.db.backends.*` (schema editor, introspection, operations use `Field`, `Index`, `Options`), `django.db.migrations` (autodetector, `ModelState`, operations call `deconstruct()`), `django.core.management` (serializers, `dumpdata`), `django.contrib.admin`, `forms.models` (`ModelForm`, uses `_meta`, `formfield`), `django.contrib.contenttypes`, `contrib.auth`, `django.core.checks`.

## Behaviour callers rely on
- **Laziness/caching**: QuerySets do no DB work until iterated, sliced with a step, `len`, `bool`, `repr`, etc. Filtering methods return new objects; the original is not mutated. Slicing after slicing, or filtering after a slice, raises `AssertionError`/`TypeError`.
- `get()` raises `Model.DoesNotExist` (0 rows) or `Model.MultipleObjectsReturned` (>1). `first()`/`last()` return `None` when empty. `.none()` yields an empty set without querying.
- `filter`/`exclude` keyword args use `__` to separate fields and lookups; the default lookup is `exact`; unknown fields raise `FieldError` listing choices. `None` with `exact` becomes `isnull`.
- `bulk_create` does not call `save()` or send signals; `update()` returns rows matched and does not call `save()`. `delete()` returns `(total, {label: count})`.
- `Model.save`: UPDATE first when pk is set (unless `force_insert`), else INSERT; `force_insert` and `force_update` are mutually exclusive (`ValueError`); saving with an unsaved related object raises `ValueError`. `update_fields=[]` is a no-op.
- `Model.__init__`: positional args map to `_meta.concrete_fields` order; unknown kwargs raise `TypeError`; unset fields take `get_default()`.
- Abstract models can't be instantiated; deferred fields load on access via `DeferredAttribute` using `refresh_from_db`.
- **Multi-table inheritance**: in `ModelBase.__new__`, parent links are collected from *all* `OneToOneField`s on the class (and abstract bases) keyed by target model — regardless of `parent_link=True` — and reused as the parent pointer for that base; otherwise `<parent>_ptr` is auto-created (`OneToOneField(parent_link=True, auto_created=True)`). `Options._prepare` promotes the first entry of `parents` to the pk if no pk exists, and raises `ImproperlyConfigured('Add parent_link=True to ...')` if that field isn't a parent link. `Options.parents` order follows base class order; relation fields from `parents` iteration affect which is picked, so field declaration order matters. Local field name clashing with a concrete parent's field raises `FieldError`. Proxy models share `concrete_model` and get no ptr.
- Field `deconstruct()` must round-trip via `Field(*args, **kwargs)`; `Field.creation_counter` orders fields; `Options.get_fields` order is stable.
- Model checks (`Model.check`, `Field.check`) return lists of `checks.Error/Warning` (ids like `models.E0xx`, `fields.E1xx`), not exceptions.
- Deletion: `Collector` batches fast deletes, orders by dependencies, sends signals unless fast, `PROTECT` raises `ProtectedError`.
- Transactions: `save`/`delete`/`bulk_create` wrap in `transaction.atomic`/`mark_for_rollback_on_error` on `router.db_for_write`.

## Tests
Tests live in `tests/` (e.g. `tests/model_inheritance`, `model_fields`, `queries`, `basic`, `expressions`, `lookup`, `delete`, `aggregation`, `many_to_one`, `invalid_models_tests`, `migrations`). Run from the repo root:

```
./t python tests/runtests.py model_inheritance queries --parallel 1
./t python tests/runtests.py model_inheritance.tests.ModelInheritanceTests.test_abstract
```
`runtests.py` uses SQLite by default (`tests/test_sqlite.py`); pass labels of test packages.
