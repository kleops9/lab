# Spec: `sphinx/ext/autodoc/`

autodoc imports Python objects, reads their docstrings and signatures, and generates reST (`.. py:function::` etc.) that Sphinx then parses. Everything is in `sphinx/ext/autodoc/`; line counts are approximate.

## Modules

| File | Purpose |
|---|---|
| `__init__.py` | Documenter classes, option converters, docstring-listener factories, `setup()` |
| `directive.py` | The `auto*` directive and the object handed to Documenters |
| `importer.py` | Importing objects and enumerating members |
| `mock.py` | Fake modules for `autodoc_mock_imports` |
| `typehints.py` | `autodoc_typehints = "description"` support |
| `type_comment.py` | Reads `# type:` comments into annotations |
| `deprecated.py` | Deprecated Documenter aliases, re-exported from `__init__` |

### `__init__.py`
- Sentinels: `ALL` (matches everything), `EMPTY` (matches nothing), `SUPPRESS`, `UNINITIALIZED_ATTR`, `INSTANCEATTR` (annotation-only or analyzer-found attribute), `SLOTSATTR`.
- Option converters (used in `option_spec`):
  - `members_option`: no argument or `True` gives `ALL`, `False` gives `None`, otherwise a list of names split on commas.
  - `exclude_members_option`: no argument gives `EMPTY`, otherwise a set.
  - `inherited_members_option`: no argument gives `'object'`; otherwise the class name is kept.
  - `member_order_option`: accepts only `alphabetical`, `bysource` or `groupwise`; anything else raises `ValueError`.
  - `bool_option` always returns `True`.
  - `merge_members_option(options)` folds the lists given to `private-members` and `special-members` into `members`, unless `members` is `ALL`.
  - `cut_lines(pre, post, what)` and `between(marker, what, keepempty, exclude)` return `autodoc-process-docstring` listeners.
- `Options(dict)`: attribute access maps `_` to `-` (`options.undoc_members` reads `'undoc-members'`); a missing key gives `None`.
- `ObjectMember(name, obj, docstring=None, skipped=False)`: a tuple subclass that behaves as `(name, obj)`. `skipped=True` forces the member to be dropped.
- `Documenter` is the base class. A subclass sets the class attributes `objtype`, `directivetype` (optional), `priority`, `member_order`, `titles_allowed`, `content_indent` and `option_spec`. It must implement `can_document_member` and `resolve_name`.
- Subclasses are named `<Kind>Documenter` for each objtype below (`newvarattribute` is `NewTypeAttributeDocumenter`).
- `ModuleLevelDocumenter` and `ClassLevelDocumenter` are intermediate bases implementing `resolve_name`.
- Mixins (`DocstringSignatureMixin`, `GenericAliasMixin`, `NewTypeMixin`, `TypeVarMixin`, `SlotsMixin`, and others) add per-kind behaviour.
- `autodoc_attrgetter(app, obj, name, *defargs)` uses getters registered via `app.add_autodoc_attrgetter`, else `safe_getattr`.
- `migrate_autodoc_member_order` rewrites `"alphabetic"` to `"alphabetical"` with a warning.
- `setup()` does the following:
  - Registers the 11 Documenters above through `app.add_autodocumenter`.
  - Adds config values `autoclass_content` (`class`), `autodoc_member_order` (`alphabetical`), `autodoc_default_options` (`{}`), `autodoc_docstring_signature` (True), `autodoc_mock_imports` (`[]`), `autodoc_typehints` (`signature`), `autodoc_type_aliases` (`{}`), `autodoc_warningiserror` (True), `autodoc_inherit_docstrings` (True).
  - Adds events `autodoc-before-process-signature`, `autodoc-process-docstring`, `autodoc-process-signature` and `autodoc-skip-member`.
  - Loads the `type_comment` and `typehints` sub-extensions.

Registered objtypes (the directive is `auto<objtype>`), with `member_order` and `priority` (default 0):
- module: `titles_allowed`; `can_document_member` is always false.
- exception 10 / 10; class 20; function 30; decorator priority -1.
- data 40 / -10; method 50 / 1; attribute 60 / 10.
- property 60, emits `py:method`; newtypedata emits `py:data`; newvarattribute emits `py:attribute`.

### `directive.py`
- `AutodocDirective` is registered once per objtype by `Sphinx.add_autodocumenter`. Its `option_spec` (`DummyOptionSpec`) accepts any option.
- `DocumenterBridge(env, reporter, options, lineno, state)` carries `env`, `genopt`, `result` (a `StringList`), `filename_set` and `state`. Omitting `state` is deprecated.
- `process_documenter_options(documenter, config, options)`:
  - For each name in `AUTODOC_DEFAULT_OPTIONS` that the Documenter supports, it applies `autodoc_default_options`.
  - A `no-<name>` option disables the default for that name.
  - It then parses the options with `assemble_option_dict` and returns an `Options`.
- `parse_generated_content` parses inside a section if `titles_allowed`, else a paragraph.
- `run()`:
  1. Strips the `auto` prefix from the directive name and looks the class up in `registry.documenters`.
  2. Processes the options. A `KeyError`, `ValueError` or `TypeError` here logs an error and returns `[]`.
  3. Calls `documenter.generate(more_content=self.content)`.
  4. Returns `[]` if nothing was generated.
  5. Adds every file in `filename_set` as a document dependency.
  6. Parses the generated lines.

### `importer.py`
- `import_module(modname, warningiserror)` wraps every `BaseException`, including `SystemExit`, as `ImportError(exc, traceback)`.
- `import_object(modname, objpath, objtype, attrgetter, warningiserror)` returns `[module, parent, object_name, obj]`. On import failure it retries with the parent module, moving the last component onto `objpath`. It handles `__private` name-mangling and raises a descriptive `ImportError` on failure.
- `get_module_members(module)` returns a sorted list of `(name, value)` pairs. Annotation-only names get `INSTANCEATTR`.
- `get_object_members` returns `{name: Attribute(name, directly_defined, value)}`. It is used by the deprecated base `Documenter.get_object_members`.
- `get_class_members` returns `{name: ClassAttribute(class_, name, value, docstring)}`. `class_` is `None` for inherited members. It covers enum members, `__slots__` (value `SLOTSATTR`), `dir()` results (un-mangled), annotation-only names and analyzer-found instance attributes (both `INSTANCEATTR`).

### `mock.py`
- `mock(modnames)` is a context manager. It inserts a `MockFinder` at the front of `sys.meta_path` and, on exit, removes it and drops the mocked entries from `sys.modules`.
- Matching covers the named module and its submodules.
- `_MockModule` and `_MockObject` return fresh mock subclasses on attribute access and carry `__sphinx_mock__ = True`. Calling one with a type or function returns it unchanged, so decorators pass through.
- `filter_members` always skips mocked members.

### `typehints.py`
- `record_typehints` is connected to `autodoc-process-signature`. It stores stringified annotations in `env.temp_data['annotations'][fullname]`.
- `merge_typehints` is connected to `object-description-transform`. It only acts when `autodoc_typehints == 'description'`; for classes it also needs `autoclass_content` set to `init` or `both`. It inserts `param` and `type` fields, and `rtype`, into the field list.

### `type_comment.py`
- `get_type_comment(obj, bound_method)` returns a `Signature` from the `# type:` comment, or `None` if the source is unavailable or unparsable.
- `update_annotations_using_type_comments` (on `autodoc-before-process-signature`) adds missing entries to `obj.__annotations__` and warns on failure.

### `deprecated.py`
Old class names (e.g. `DataDeclarationDocumenter`, `TypeVarDocumenter`, `SlotsAttributeDocumenter`) subclass the current Documenters. They are imported at the bottom of `__init__.py` for compatibility.

## Generation flow (`Documenter.generate`)
1. `parse_name()` matches the name against `py_ext_sig_re` and calls `resolve_name`, under `mock()`.
   - The name may be `mod::Cls.attr` or `mod.Cls.attr`, with an optional `(args) -> ret` that overrides the introspected signature.
   - Without a module it falls back to `env.temp_data['autodoc:module']` and then `ref_context['py:module']`.
   - Without a class it uses `autodoc:class` and then `py:class`.
   - With no module, `generate` warns and returns.
2. `import_object()` returns `False` after a warning of type `autodoc` and subtype `import_object`, and calls `env.note_reread()`. `raiseerror=True` raises instead.
3. A `ModuleAnalyzer` is created for `real_modname`, which gives attribute docs and source order. A `PycodeError` leaves the analyzer `None`. Source file names go into `filename_set`.
4. If `check_module` is true and the object's `__module__` differs from `modname`, generation stops. `imported-members` disables this check.
5. `format_signature()`:
   - It uses the explicit signature if one was given, otherwise `format_args`.
   - It emits `autodoc-process-signature`; a listener returning `(args, retann)` replaces them.
   - Exceptions are logged as warnings and abort the object.
6. `add_directive_header` writes `.. py:<directivetype>:: name sig`, then `:noindex:` and `:module:` (when `objpath` is non-empty). Multi-line signatures are aligned.
7. `add_content` emits attribute docs from the analyzer, or else `get_doc()`, then user content (`more_content`).
   - Each docstring goes through `autodoc-process-docstring`, even an empty one.
8. `document_members` runs when members are wanted.
   - `want_all` is true when `members` is `ALL`, `inherited-members` is set, or `all_members` is passed.
   - Each kept member goes to the highest-`priority` Documenter whose `can_document_member` returns true.
   - Members are sorted by `member_order` (the option or `autodoc_member_order`): `alphabetical` (default), `groupwise` or `bysource`.
   - `bysource` uses the analyzer's `tagorder`, or `__all__` order for modules.

### `filter_members` rules
These apply in order, and `autodoc-skip-member` has the final say.
- Mocked members and members named in `exclude-members` are dropped.
- Special `__x__` names are kept only if listed in `special-members` and documented (or `undoc-members` is set). `__doc__` is never kept.
- Private (`_x`, or `:meta private:`) members need `private-members`. `:meta public:` overrides the underscore rule.
- Undocumented members need `undoc-members`.
- Members with attribute docs (`#:` comments) are kept.
- `ObjectMember.skipped` forces a drop. For modules this applies to names outside `__all__`, unless `ignore-module-all` is set.
- With `inherited-members`, members of the named base class (default `object`) and above are dropped.
- The `autodoc-skip-member` listener receives the current skip decision. If it returns a non-`None` value, that value replaces the decision. If it raises an exception, the member is dropped with a warning.

## Class behaviour
- `ClassDocumenter` picks a signature from `__signature__`, then a metaclass `__call__`, then `__new__`, then `__init__`, then `inspect.signature` on the class.
- If `objpath[-1]` differs from `__name__`, the class is documented as an attribute with "alias of ...".
- `autoclass_content` selects the class docstring (`class`), the `__init__`/`__new__` docstring (`init`), or both (`both`).
- `show-inheritance` adds a "Bases:" line, using `__orig_bases__` when present.
- `DocstringSignatureMixin` reads `name(args)` from the first docstring line when `autodoc_docstring_signature` is true, and removes that line from the docstring.

## Callers
- `sphinx/application.py`: `add_autodocumenter`, `add_autodoc_attrgetter`; `sphinx/registry.py` stores `documenters` and `autodoc_attrgettrs`.
- `sphinx/ext/autosummary/__init__.py` and `generate.py` import `Documenter`, `DocumenterBridge`, `Options`, `import_module`, `mock` and concrete Documenters, and drive them directly.
- `sphinx/ext/napoleon/__init__.py` loads autodoc and listens to `autodoc-process-docstring`; `apidoc.py` enables it in the generated `conf.py`.

## Invariants
- Import and signature failures are logged as `autodoc` warnings and emit nothing, rather than raising.
- The generated `StringList` always starts with a blank line.
- `autodoc:module` and `autodoc:class` in `env.temp_data` are reset to `None` after members are documented.

## Tests
Run these from the repository root:

```
./t python -m pytest tests/test_ext_autodoc*.py -q
./t python -m pytest tests/test_ext_autodoc.py -k <name> -q
./t python -m pytest tests/test_ext_autosummary.py tests/test_ext_napoleon*.py -q
```

- Test files: `tests/test_ext_autodoc.py` (the bulk) plus `test_ext_autodoc_{autoattribute,autodata,autofunction,configs,events,mock,private_members}.py`.
- The fixture root is `tests/roots/test-ext-autodoc`.
