# Spec: `django/db/migrations/operations/`

Migration operations: each object both mutates the in-memory `ProjectState` (what the schema *should* look like) and applies the change to a real database through a `schema_editor`. The package has no subpackages.

## Modules

| File | Contents |
|---|---|
| `__init__.py` | Re-exports the public operations (`__all__`). Not exported: `FieldOperation`, `ModelOperation`, `ModelOptionOperation`, `AlterTogetherOptionOperation`, `IndexOperation`. `AlterOrderWithRespectTo` and `AlterModelManagers` are exported. |
| `base.py` | `Operation`, the base class. |
| `fields.py` | `FieldOperation` (base), `AddField`, `RemoveField`, `AlterField`, `RenameField`. |
| `models.py` | `ModelOperation` (base), `CreateModel`, `DeleteModel`, `RenameModel`, `ModelOptionOperation` (base), `AlterModelTable`, `AlterTogetherOptionOperation` (base) with `AlterUniqueTogether` and `AlterIndexTogether`, `AlterOrderWithRespectTo`, `AlterModelOptions`, `AlterModelManagers`, `IndexOperation` (base), `AddIndex`, `RemoveIndex`, `AddConstraint`, `RemoveConstraint`. Helper `_check_for_duplicates`. |
| `special.py` | `SeparateDatabaseAndState`, `RunSQL`, `RunPython`. |

## The `Operation` contract (`base.py`)

- `__new__` records the constructor `(args, kwargs)` in `_constructor_args`. The default `deconstruct()`, `describe()` and `__repr__` use it. Operations should be treated as immutable.
- Class attributes:
  - `reversible=True`
  - `reduces_to_sql=True`
  - `atomic=False`
  - `elidable=False`
  - `serialization_expand_args=[]`: names of kwargs that the writer expands over several lines.
- Methods that subclasses must implement; the base versions raise `NotImplementedError`:
  - `state_forwards(app_label, state)` mutates the `ProjectState` in place.
  - `database_forwards(app_label, schema_editor, from_state, to_state)`
  - `database_backwards(...)`. It receives the same four arguments. `from_state` is the state *after* this operation and `to_state` the state *before* it, so the arguments' roles swap relative to forwards.
- `describe()` returns a short human string.
- `migration_name_fragment` is a property returning a string or `None`. `Migration.suggest_name` uses it. If any operation returns `None`, no suggested name is built.
- `references_model(name, app_label)` and `references_field(model_name, name, app_label)` return `True` when unsure. A false positive only costs optimizer efficiency. A false negative can produce a broken migration. `references_field` defaults to `references_model`.
- `allow_migrate_model(alias, model)` returns False if `model._meta.can_migrate(alias)` is false (proxy, swapped or unmanaged model). Otherwise it defers to `router.allow_migrate_model`. Every schema-touching `database_*` method is guarded by it.
- `reduce(other, app_label)` is the optimizer hook, with three kinds of return value:
  - A **list** replaces `self` and `other` with that list. `[]` means the two cancel out.
  - **True** means `self` can be optimised across `other`, so they may be moved past each other.
  - **False** means `other` is a barrier.
  - The base class returns `[other]` if `self.elidable`, `[self]` if `other.elidable`, otherwise `False`.

## Fields (`fields.py`)

- `FieldOperation(model_name, name, field=None)` provides cached `model_name_lower` and `name_lower`, plus `is_same_model_operation` and `is_same_field_operation`, which compare case-insensitively.
  - `references_model` is true for the same model, or if `field` references the model through a relation (`utils.field_references`).
  - `references_field` also matches `from_fields`.
  - `reduce` is `super().reduce(...) or not operation.references_field(self.model_name, self.name, app_label)`.
- `AddField(model_name, name, field, preserve_default=True)`.
  - `state_forwards` calls `state.add_field`.
  - The DB side calls `schema_editor.add_field`. With `preserve_default=False`, the column default is temporarily set from `self.field.default` and reset to `NOT_PROVIDED` afterwards.
  - Reduces with a later `AlterField` (merged into one `AddField`), `RemoveField` (cancels, returns `[]`) and `RenameField` (adds the field under the new name).
  - `deconstruct` omits `preserve_default` when it is True.
- `RemoveField(model_name, name)`: `state.remove_field`, `schema_editor.remove_field`. The reverse adds the field back from `to_state`. Reduces with a later `DeleteModel` of the same model to just the `DeleteModel`.
- `AlterField(model_name, name, field, preserve_default=True)`: `state.alter_field`, `schema_editor.alter_field(from_field, to_field)`. Backwards is the same call as forwards. Reduces with a later `RemoveField`, or with a `RenameField` when `field.db_column is None`. In that case the result is `[rename, AlterField(new_name)]`.
- `RenameField(model_name, old_name, new_name)`: `super().__init__` gets `old_name` as `name`. `state.rename_field`, then `schema_editor.alter_field` between the old and new fields. `references_field` matches both names. Chained renames collapse into one (`a→b`, `b→c` becomes `a→c`). Otherwise `reduce` checks both old and new names.

## Models (`models.py`)

- `ModelOperation(name)` has cached `name_lower`. `references_model` compares names case-insensitively. `reduce` checks `references_model(self.name)` on the other operation.
- `CreateModel(name, fields, options=None, bases=None, managers=None)`.
  - `fields` is a list of `(name, Field)` pairs. `bases` defaults to `(models.Model,)` and `managers` to `[]`.
  - The constructor raises `ValueError` on duplicate field names, base labels (case-insensitive) or manager names.
  - `deconstruct` omits default options, bases and managers.
  - `state_forwards` adds a `ModelState` built from copies of the inputs.
  - The DB side calls `schema_editor.create_model` or `delete_model` (backwards).
  - `references_model` also checks bases and related fields.
  - `reduce` folds later operations on the same model into a new `CreateModel`. These are `RenameModel`, `AlterModelOptions` (which also drops `ALTER_OPTION_KEYS` that are absent from the new options), the together-options, `AlterOrderWithRespectTo`, and `AddField`, `AlterField`, `RemoveField` and `RenameField`. `RemoveField` and `RenameField` also fix up `unique_together`, `index_together` and `order_with_respect_to`. A later `DeleteModel` cancels it (`[]`) unless it is a proxy model.
- `DeleteModel(name)`: `references_model` always returns True, because the deleted model may have related fields. Reverse recreates the table.
- `RenameModel(old_name, new_name)`.
  - Does nothing on the DB side if `db_table` is unchanged.
  - Otherwise it calls `alter_db_table`, then `alter_field` on every related field that points at the model. It also renames auto-created M2M tables and their columns. Self-referential M2M fields are skipped because they were already handled.
  - Backwards temporarily swaps the old and new name attributes on `self`, calls forwards, then swaps back. This makes the object not thread-safe.
  - Two renames chain into one.
  - `reduce` checks against `new_name`, not `name`.
- `ModelOptionOperation` is the base for operations that set one model option. Its `reduce` makes a later operation of the same class, or a `DeleteModel`, on the same model replace this one.
- `AlterModelTable(name, table)` uses `state.alter_model_options({'db_table': table})` and `alter_db_table`. It also renames auto-created M2M tables. `table=None` means the default table name.
- `AlterTogetherOptionOperation` has `option_name` set by subclasses `AlterUniqueTogether(name, unique_together)` and `AlterIndexTogether(name, index_together)`. The value is normalised with `normalize_together` into a set of tuples, and falsy values are kept as they are. The DB side calls `schema_editor.alter_<option_name>(model, old, new)`. `references_field` is true when the value is empty or any tuple contains the field.
- `AlterOrderWithRespectTo(name, order_with_respect_to)` adds or removes the `_order` column on the DB side (its default is set to 0 if none exists). It does nothing when only the target field changes.
- `AlterModelOptions(name, options)` is state-only and has no DB effect. `ALTER_OPTION_KEYS` lists the options it manages, and any listed key absent from `options` is removed from the state.
- `AlterModelManagers(name, managers)` is state-only. Its `deconstruct` returns positional args.
- `IndexOperation` has `option_name = 'indexes'` (`'constraints'` on the constraint subclasses) and a cached `model_name_lower`.
  - `AddIndex(model_name, index)` raises `ValueError` if `index.name` is empty.
  - `RemoveIndex(model_name, name)` and `RemoveConstraint(model_name, name)` look up the object by name in the `from_state` model state (`get_index_by_name` / `get_constraint_by_name`).
  - `AddConstraint(model_name, constraint)`.
  - These classes do not override `reduce` (they use the base behaviour) and `references_model` (always True).

## Special operations (`special.py`)

- `SeparateDatabaseAndState(database_operations=None, state_operations=None)`. `state_forwards` applies only `state_operations`. On the DB side it applies only `database_operations`. It rebuilds intermediate states by cloning the state and calling each operation's `state_forwards`. Backwards runs in reverse order. Its `deconstruct` omits empty lists.
- `RunSQL(sql, reverse_sql=None, state_operations=None, hints=None, elidable=False)`.
  - `reversible` is True only if `reverse_sql` is not None.
  - `sql` may be a string, a list or tuple of strings, or a list of `(sql, params)` 2-tuples. A tuple of any other length raises `ValueError`.
  - A string is split with `connection.ops.prepare_sql_script`.
  - `RunSQL.noop` (`''`) does nothing.
  - Running backwards without `reverse_sql` raises `NotImplementedError`.
  - Execution is skipped when `router.allow_migrate(alias, app_label, **hints)` is false.
- `RunPython(code, reverse_code=None, atomic=None, hints=None, elidable=False)`.
  - It raises `ValueError` if `code` or `reverse_code` is not callable.
  - Both are called as `code(from_state.apps, schema_editor)`.
  - `reduces_to_sql=False`, so `sqlmigrate` and `collect_sql` only emit a comment for it.
  - `atomic=None` means "follow the migration".
  - It calls `from_state.clear_delayed_apps_cache()` before running forwards.
  - State is not changed.
  - `RunPython.noop` is a static no-op.

## Callers

- `django/db/migrations/migration.py`:
  - `Migration.mutate_state` calls `state_forwards`.
  - `apply` and `unapply` call `database_forwards` and `database_backwards`. They use `atomic`, `reduces_to_sql` and `describe`, and wrap the call in `atomic()` as needed.
  - `unapply` raises `IrreversibleError` if an operation has `reversible` False.
  - `suggest_name` uses `migration_name_fragment`.
- `django/db/migrations/optimizer.py` (`MigrationOptimizer`) calls `reduce`. It is used by `squashmigrations` and the autodetector (`autodetector.py` also uses `AlterModelOptions` and builds all the operations).
- `writer.py` (`OperationWriter`) uses `deconstruct` and `serialization_expand_args`. `serializer.py` serialises nested `Operation` values, for example inside `SeparateDatabaseAndState`.
- `executor.py` checks for `CreateModel`/`AddField` to detect initial migrations that have already been applied. `contrib/contenttypes/management/__init__.py` inspects `RenameModel` operations. `contrib/postgres/operations.py` subclasses `Operation`.
- `django.db.migrations.__init__` re-exports `from .operations import *`, so user migrations use `migrations.AddField(...)`.

## Invariants

- `deconstruct()` returns `(name, args, kwargs)`. The name is the class `__name__` or `__qualname__`. The result must round-trip through the writer, so constructor arguments must be kept as attributes.
- `state_forwards` must not touch the database. `database_*` methods must read models only from the states they are given.
- When adding an operation, define `reduce` and `references_*` conservatively, and export it from `__init__.py`.

## Tests

From the repo root:

```
./t python tests/runtests.py migrations.test_operations
./t python tests/runtests.py migrations.test_optimizer migrations.test_state migrations.test_writer migrations.test_autodetector
./t python tests/runtests.py migrations   # whole suite
```

`tests/migrations/test_operations.py` covers the DB and state behaviour of each operation. `tests/migrations/test_optimizer.py` covers `reduce`. A single test can be selected with `migrations.test_operations.OperationTests.test_create_model`.
