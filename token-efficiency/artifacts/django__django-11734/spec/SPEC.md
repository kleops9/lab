# Spec: `django/db/models/fields/` and `django/db/models/sql/`

Two layers of the ORM. `fields/` defines column types and relations (schema, Python<->DB conversion, descriptors). `sql/` turns a queryset's state into SQL and executes it. Public API (`Model`, `QuerySet`, `Manager`) lives one level up in `django/db/models/`.

## fields/

### `fields/__init__.py`
- `Field(RegisterLookupMixin)` – base of all fields. Key members:
  - `creation_counter` orders fields in declaration order (`auto_creation_counter` is negative, for auto-created ones).
  - `__init__` args include `null`, `blank`, `choices`, `db_column`, `db_index`, `default`, `editable`, `primary_key`, `unique`, `validators`, `error_messages`.
  - `contribute_to_class(cls, name)` sets `attname`, `column`, registers with `cls._meta.add_field`, installs a `DeferredAttribute` descriptor, and adds `get_FOO_display` for choices.
  - `check()` returns a list of system-check errors/warnings; it does not raise.
  - `deconstruct()` returns `(name, path, args, kwargs)` for migrations. Kwargs equal to the default are omitted. Paths are shortened to `django.db.models.X`.
  - `clone()` rebuilds the field from `deconstruct()`.
  - `db_type(connection)` / `rel_db_type` / `cast_db_type` / `db_parameters` come from `connection.data_types` and `data_type_check_constraints`, formatted with `__dict__`.
  - `get_prep_value` (Python -> query value), `get_db_prep_value`/`get_db_prep_save` (-> adapter value), `from_db_value` (optional converter, picked up by the compiler), `to_python`, `validate`/`run_validators`/`clean`, `get_default`, `has_default`.
  - `get_col(alias)` returns `Col` (cached as `cached_col` for the model's own table).
  - `get_lookup`/`get_transform` come from the mixin (class-level registry).
  - Equality, hash and ordering use `creation_counter`. `NOT_PROVIDED` is the "no default" sentinel.
- Concrete fields: `BooleanField`, `CharField` (requires `max_length`, check E120), `TextField`, `IntegerField` family, `AutoField`/`BigAutoField`/`SmallAutoField` (`AutoFieldMixin`: forces `blank=True` and requires `primary_key=True`, check E100; `AutoFieldMeta` makes `isinstance` work for subclasses), `FloatField`, `DecimalField` (`max_digits`/`decimal_places` required), `Date`/`DateTime`/`TimeField` (`auto_now`/`auto_now_add` set `editable=False, blank=True`; warns about fixed defaults; naive datetimes warn when `USE_TZ`), `DurationField`, `EmailField`, `URLField`, `SlugField`, `UUIDField`, `BinaryField` (not editable by default), `GenericIPAddressField`, `FilePathField`, `NullBooleanField` (always `null=True`), `PositiveIntegerField` etc., `CommaSeparatedIntegerField` and `IPAddressField` (deprecated; checks fail them).

### `fields/related.py`
- `RelatedField(FieldCacheMixin, Field)` – shared logic: resolves a string/lazy `to` via `resolve_relation` and `lazy_related_operation`, which defers until the related model class is registered in the app registry. Also handles `related_name`/`related_query_name` (`%(class)s`, `%(app_label)s` interpolation) and the clash checks (E300-E340).
- `ForeignObject` – multi-column relation from `from_fields` to `to_fields`. Provides `get_joining_columns`, `get_path_info`, `get_extra_restriction`, and `get_attname_column`.
- `ForeignKey(ForeignObject)` – `on_delete` is required (TypeError otherwise); the column is `<name>_id`; `to_field` defaults to the target pk. `db_type` delegates to the target field's `rel_db_type`. `get_db_prep_save` turns `None`/`''` into NULL when `null`. Registers `ForwardManyToOneDescriptor`.
- `OneToOneField(ForeignKey)` – forces `unique=True`; reverse is a `OneToOneRel`.
- `ManyToManyField` – `through` is auto-created by `create_many_to_many_intermediary_model` unless given. `get_path_info`/`get_reverse_path_info` yield two hops. `symmetrical` defaults to True for `'self'`. `db_table` and `through` are mutually exclusive. `limit_choices_to` on a `through` model is ignored (check warning). It has no column (`db_type` is None).
- Reverse side: `fields/reverse_related.py` has `ForeignObjectRel`, `ManyToOneRel`, `OneToOneRel`, `ManyToManyRel`. These are not Fields but quack like them for `_meta` (`get_accessor_name`, `get_path_info`, `remote_field`). `FieldCacheMixin` (`mixins.py`) provides `get_cache_name`/`is_cached`/`get_cached_value`/`set_cached_value`/`delete_cached_value`.
- `fields/related_descriptors.py` – attribute descriptors: `ForwardManyToOneDescriptor`, `ForwardOneToOneDescriptor`, `ReverseOneToOneDescriptor` (raises `RelatedObjectDoesNotExist` when missing), `ReverseManyToOneDescriptor`, `ManyToManyDescriptor`, and the manager factories `create_reverse_many_to_one_manager` and `create_forward_many_to_many_manager` (`add`/`remove`/`set`/`clear`/`create`/`get_or_create`). Setting M2M/reverse FK directly raises `TypeError` ("Direct assignment ... forbidden"). M2M `add` on a through model with non-auto fields needs `through_defaults`. Managers need a saved instance (ValueError otherwise).
- `fields/related_lookups.py` – `RelatedExact/In/LessThan/...IsNull` are registered on `ForeignObject`. They convert model instances to the target field value, and `MultiColSource` supports multi-column relations.

### `fields/files.py`
`FileField` (`upload_to` str/callable, `storage`; `pre_save` commits the file to storage; `get_prep_value` stores the name string), `ImageField` (`width_field`/`height_field`, requires Pillow, check E210), `FieldFile`/`ImageFieldFile` (the value wrapper; `save`/`delete`), `FileDescriptor`/`ImageFileDescriptor`. `FileField` does not support `primary_key` (check E201).

### `fields/proxy.py`
`OrderWrt` – the `_order` field used by `order_with_respect_to`.

## sql/

- `sql/query.py`
  - `Query(BaseExpression)` – the mutable query tree. State: `alias_map` (alias -> `BaseTable`/`Join`), `table_map`, `alias_refcount`, `where` (`WhereNode`), `select`, `annotations`, `group_by`, `order_by`, `low_mark`/`high_mark`, `distinct`, `extra`, `select_related`, `combinator`, `deferred_loading`.
  - Key methods:
    - `chain()`/`clone()`. Always work on a clone, since querysets must not mutate shared state.
    - `get_compiler(using|connection)`, which looks up `connection.ops.compiler(self.compiler)`.
    - `add_q`/`build_filter`/`build_lookup`/`resolve_lookup_value`. Filters become lookups ANDed or ORed into `where`. Unknown fields raise `FieldError`. `join` -> `names_to_path` -> `setup_joins` -> `trim_joins` resolve `a__b__c` paths.
    - `promote_joins`/`demote_joins` and `JoinPromoter` choose LEFT OUTER vs INNER joins (promoted for OR, nullable, or negated).
    - `add_annotation`, `get_aggregation`, `get_count` (wraps in a subquery when needed), `has_results`, `combine` (the `&`/`|` operators; the two queries must have the same model, and can't be sliced/distinct-mismatched), `add_ordering`, `set_empty`, `add_fields`, and `set_limits` for slicing.
    - `bump_prefix` renames aliases for subqueries (`U0`, `T3`).
  - `RawQuery` for `.raw()`.
  - Free functions: `get_order_dir`, `get_children_from_q`.
- `sql/compiler.py`
  - `SQLCompiler` – `as_sql()` returns `(sql, params)`. `pre_sql_setup` sets up select, order_by, group_by and joins. `execute_sql(result_type)` takes `MULTI`, `SINGLE`, `CURSOR` or `NO_RESULTS`. `results_iter` applies converters (backend and field `from_db_value`). `get_converters`, `quote_name_unless_alias`, `has_results`, `as_subquery_condition`. Raises `EmptyResultSet` (caught by `execute_sql` and mostly returned as an empty result) and `FieldError`/`DatabaseError` for bad combinators.
  - `SQLInsertCompiler` (`execute_sql(return_id)`), `SQLUpdateCompiler`, `SQLDeleteCompiler`, `SQLAggregateCompiler`. `cursor_iter` yields chunks.
- `sql/subqueries.py` – `DeleteQuery`, `UpdateQuery` (`add_update_values`, `add_related_update` for multi-table inheritance), `InsertQuery` (`insert_values`), `AggregateQuery`. Each sets `compiler` to the matching compiler class name.
- `sql/where.py` – `WhereNode(tree.Node)`: `as_sql` raises `EmptyResultSet` or `FullResultSet`-style logic (a negated/empty child is dropped or propagates according to `AND`/`OR` and `negated`). Also `split_having`, `resolve_expression`, `clone`, `NothingNode`, `ExtraWhere`, `SubqueryConstraint`.
- `sql/datastructures.py` – `Join` (table, parent alias, `join_type` `INNER`/`LOUTER`, `join_field`, `nullable`, `filtered_relation`; `equals`, `promote`, `demote`), `BaseTable`, `MultiJoin` (raised when a multi-valued relation is hit with `allow_many=False`).
- `sql/constants.py` – `MULTI`, `SINGLE`, `CURSOR`, `NO_RESULTS`, `INNER`, `LOUTER`, `GET_ITERATOR_CHUNK_SIZE` (100), `ORDER_PATTERN`, `ORDER_DIR`.
- `sql/__init__.py` re-exports `Query`, `AggregateQuery`, `DeleteQuery`, `InsertQuery`, `UpdateQuery`, `RawQuery`, `WhereNode`, `AND`, `OR`.

## How they fit together

1. A model class body creates `Field`s. `contribute_to_class` registers them in `Options` (`django/db/models/options.py`). Related fields resolve their targets lazily and add reverse `Rel`s and descriptors.
2. `QuerySet` (`django/db/models/query.py`) holds a `sql.Query`. `filter()` calls `Query.add_q`, `Q` objects and `F`/expressions resolve through `resolve_expression`. `names_to_path` uses `Options.get_field` and `Field.get_path_info`, and lookups come from `Field.get_lookup` (`django/db/models/lookups.py`).
3. Evaluation: `Query.get_compiler(using)` -> `SQLCompiler.execute_sql`. Field values pass through `get_db_prep_value` when lookups are built, and through converters when rows are read.
4. Writes: `Model.save` (`base.py`) uses `InsertQuery`/`UpdateQuery` via `QuerySet._insert`/`_update`. `Collector` (`deletion.py`) uses `DeleteQuery`.
5. Other callers: `django/db/backends/*/schema.py` (`Field.db_parameters`, `deconstruct`), migrations (`state.py`, autodetector use `deconstruct`/`clone`), `django/forms/models.py` (`formfield`), `django/contrib/admin`, `contenttypes` (GenericForeignKey), `gis` fields, `aggregates.py`/`expressions.py` (use `Query` for `Subquery`/`Col`), and backend compilers (`django/db/backends/mysql/compiler.py`).

## Invariants and gotchas
- Never mutate a `Query` that may be shared: call `chain()`/`clone()` first. Slicing then filtering raises `AssertionError` ("Cannot filter a query once a slice has been taken").
- Alias refcounts: `join()` reuses an existing equal join when allowed, and unreferenced joins are not emitted.
- `deconstruct()` and `clone()` must round-trip; when adding a field option, add it to `deconstruct`.
- Field comparisons depend on `creation_counter`, not on name.
- The `compiler` attribute of a Query is a class *name* resolved against the backend's `ops`.
- Nullable-related and negated filters add `IS NOT NULL` conditions. Multi-valued relations in `exclude()` use subqueries (`split_exclude`).
- `EmptyResultSet` is control flow, not an error. A `filter(pk__in=[])` produces no SQL and no query.

## Tests
From the repo root, using the project env:

```
./t python tests/runtests.py fields model_fields
./t python tests/runtests.py queries expressions lookup
./t python tests/runtests.py many_to_many many_to_one one_to_one foreign_object
./t python tests/runtests.py queries.tests.Queries1Tests.test_ticket1050 -v 2
```

Relevant test packages in `tests/` include `model_fields`, `field_deconstruction`, `field_defaults`, `invalid_models_tests`, `queries`, `lookup`, `aggregation`, `annotations`, `expressions`, `update`, `delete`, `bulk_create`, `select_related`, `m2m_*`, `foreign_object`, `custom_pk` and `file_storage`. Default settings use SQLite (`--settings` selects another). `--parallel N`, `--keepdb`, `--failfast` and `-v` are available.
