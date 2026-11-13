# Spec: `sphinx/ext/autodoc/`

`sphinx.ext.autodoc` turns Python objects and their docstrings into reST at build time. It imports the target, builds `.. py:function::`-style directives with signature and content, and lets docutils parse the result. It is the extension behind `.. automodule::`, `.. autoclass::` and similar.

## Modules

| File | Purpose |
|---|---|
| `__init__.py` (~2700 lines) | Documenter classes, option converters, docstring helpers, `setup()` |
| `directive.py` | `AutodocDirective`, `DocumenterBridge`, option processing |
| `importer.py` | Import a module and walk an attribute path; name mangling |
| `mock.py` | Fake modules/objects for `autodoc_mock_imports` |
| `typehints.py` | `autodoc_typehints = description/both` support |
| `type_comment.py` | Signatures from `# type:` comments |
| `preserve_defaults.py` | Show default values as source text |
| `deprecated.py` | Old Documenter subclasses kept for compatibility (emit `RemovedInSphinx50Warning`) |

### `__init__.py`
- **Option converters:** `members_option`, `members_set_option`, `exclude_members_option`, `inherited_members_option`, `member_order_option`, `class_doc_from_option`, `annotation_option`, `bool_option`.
  - `ALL` (`_All`) means "all members". `EMPTY` (`_Empty`) means an empty set.
  - `INSTANCEATTR`, `SLOTSATTR` and `UNINITIALIZED_ATTR` are sentinels.
  - `merge_members_option` and `merge_special_members_option` fold `:members:` into `:special-members:` / `:private-members:`.
- **Docstring helpers:** `cut_lines(pre, post, what)` and `between(marker, what, keepempty, exclude)` return handlers for `autodoc-process-docstring`.
- **`Options`:** a dict whose missing keys read as `None` (via `__getattr__`, which looks up the key with `_` replaced by `-`). **`ObjectMember`:** a `(name, obj, docstring=, class_=, skipped=)` tuple.
- **`Documenter`:** the base class. Subclasses set `objtype`, `directivetype`, `priority`, `member_order`, `option_spec` and `titles_allowed`, and implement `can_document_member(member, membername, isattr, parent)`.

| Class | Covers |
|---|---|
| `ModuleDocumenter` | modules |
| `ModuleLevelDocumenter`, `ClassLevelDocumenter` | bases that differ in how names resolve |
| `FunctionDocumenter`, `DecoratorDocumenter` | functions and decorators |
| `ClassDocumenter`, `ExceptionDocumenter` | classes and exceptions |
| `DataDocumenter`, `NewTypeDataDocumenter` | module-level data |
| `MethodDocumenter` | methods |
| `AttributeDocumenter`, `NewTypeAttributeDocumenter` | attributes |
| `PropertyDocumenter` | properties |

- **Mixins:** `DocstringSignatureMixin` and `DocstringStripSignatureMixin` read signatures from docstring first lines. Other mixins: `GenericAliasMixin`, `NewTypeMixin`, `TypeVarMixin`, `UninitializedGlobalVariableMixin`, `NonDataDescriptorMixin`, `SlotsMixin`, `RuntimeInstanceAttributeMixin`, `UninitializedInstanceAttributeMixin`.
- **Module-level functions:** `get_documenters(app)` returns the registry's documenters. `autodoc_attrgetter` dispatches to attrgetters registered with `app.add_autodoc_attrgetter`, else `safe_getattr`.
- **Config migration:** `migrate_autodoc_member_order` runs on `config-inited` at priority 800. It handles the old `'groupwise'` spelling.

## Generation flow (`Documenter.generate`)
1. `parse_name()` runs the regex `py_ext_sig_re`. It accepts `mod::Cls.attr`, `(args)` and `-> ret`, and calls `resolve_name`. On failure it warns (type `autodoc`) and returns.
2. `import_object()` runs under `mock(autodoc_mock_imports)`. On `ImportError` it warns (subtype `import_object`), calls `env.note_reread()` and returns False. With `raiseerror=True` it raises instead.
3. `ModuleAnalyzer.for_module(real_modname)` provides attribute docs, which are `#:` comments and docstrings after assignments. A `PycodeError` sets `analyzer = None`. The source file is added to `directive.record_dependencies`.
4. If `check_module` is set (used for members), skip objects whose `__module__` differs.
5. `format_signature()` fires `autodoc-before-process-signature` and then `autodoc-process-signature`. Any exception becomes a warning and generation stops.
6. `add_directive_header()` emits the directive with `:noindex:`, `:module:` and so on. `add_content()` emits docstring lines, passed through `autodoc-process-docstring`.
7. `document_members()` runs `get_object_members` → `filter_members` → `sort_members` and recurses into child Documenters. Child Documenters are chosen by highest `priority` among those whose `can_document_member` returns True.
   - `filter_members` fires `autodoc-skip-member` and honours `:exclude-members:`, `:private-members:`, `:special-members:`, `:undoc-members:`, `:inherited-members:`, `:imported-members:` and `:ignore-module-all:`.
   - Members are sorted by `autodoc_member_order` (`alphabetical`, `groupwise` or `bysource`).

Invariants:
- Output is `DocumenterBridge.result`, a `StringList`, and always starts with an empty line.
- Module-level `__all__` is honoured unless `ignore-module-all` is set.
- Members with `:meta private:` or `:meta public:` in their docstring change their private/public status.

## `directive.py`
- `AutodocDirective` is registered once per Documenter as `auto<objtype>` by `app.add_autodocumenter`. It takes exactly one required argument, has content, and uses `DummyOptionSpec`, which accepts any option.
- `run()` looks up the Documenter with `registry.documenters[self.name[4:]]`.
- It builds options with `process_documenter_options(documenter, config, options)`. This merges `autodoc_default_options`. A `no-<opt>` flag negates a default, and a leading `+` on `members`, `private-members`, `special-members` or `exclude-members` extends the default instead of replacing it.
- A bad option is logged as an error and the directive returns `[]`.
- `DocumenterBridge(env, reporter, options, lineno, state)` carries `result`, `record_dependencies` and `genopt`.
- `parse_generated_content` parses the result with the nested-parse machinery. For documenters with `titles_allowed` it uses `nested_parse_with_titles`.

## `importer.py`
- `import_module(modname, warningiserror)` wraps import errors as `ImportError(real_exc, traceback_text)`. Warnings become errors if `warningiserror` is set.
- `import_object(modname, objpath, objtype, attrgetter, warningiserror)` returns `[module, parent, object_name, obj]`. It retries on parent modules when the import fails, moving the trailing name into `objpath`.
- It raises `ImportError` with a formatted message. The message mentions `sys.exit()` if the module called it.
- `mangle` and `unmangle` handle `__private` names in classes.
- `get_object_members` and `get_class_members` return `ObjectMember` / `Attribute` mappings, including annotation-only and instance attributes found by the analyzer.
- `importer.get_module_members` is deprecated.

## `mock.py`
- `mock(modnames)` is a context manager. It installs `MockFinder` in `sys.meta_path` and removes it afterwards, also dropping mocked modules from `sys.modules`.
- Prefix matching applies, so `a` mocks `a.b`.
- `_MockObject` and `_MockModule` accept any attribute access, call or subclassing. `ismock(obj)` and `undecorate(obj)` detect and unwrap them.

## Extension hooks (separate sub-extensions, loaded by `setup()`)
- `typehints.py` connects `record_typehints` to `autodoc-process-signature`. It stores stringified annotations in `env.temp_data['annotations']`. `merge_typehints` is connected to `object-description-transform`. It only acts for the `py` domain and when `autodoc_typehints` is `description` or `both`. It inserts `param`/`type`/`rtype` fields, and `autodoc_typehints_description_target='documented'` limits this to documented params.
- `type_comment.py` connects `update_annotations_using_type_comments` to `autodoc-before-process-signature`. It sets `__signature__` from `# type:` comments via `get_type_comment`.
- `preserve_defaults.py` adds `autodoc_preserve_defaults` (default False). It replaces defaults with `DefaultValue` objects whose repr is the source text. It swallows `AttributeError` and `TypeError` and warns on `NotImplementedError`.

## Configuration and events
Config values (all `env`-rebuild `True`):

| Name | Default |
|---|---|
| `autoclass_content` | `'class'` (also `both`, `init`) |
| `autodoc_member_order` | `'alphabetical'` |
| `autodoc_class_signature` | `'mixed'` |
| `autodoc_default_options` | `{}` |
| `autodoc_docstring_signature` | `True` |
| `autodoc_mock_imports` | `[]` |
| `autodoc_typehints` | `'signature'` (also `description`, `none`, `both`) |
| `autodoc_typehints_description_target` | `'all'` |
| `autodoc_type_aliases` | `{}` |
| `autodoc_warningiserror` | `True` |
| `autodoc_inherit_docstrings` | `True` |

Events: `autodoc-before-process-signature(obj, bound_method)`, `autodoc-process-signature(what, name, obj, options, signature, return_annotation)`, `autodoc-process-docstring(what, name, obj, options, lines)` and `autodoc-skip-member(what, name, obj, skip, options)`.

`setup()` returns `parallel_read_safe: True`.

## Callers
- `sphinx/application.py` `add_autodocumenter` and `add_autodoc_attrgetter` delegate to `sphinx/registry.py` (`documenters`, `autodoc_attrgettrs`). They also register the directive.
- `sphinx/ext/autosummary/__init__.py` and `generate.py` import `Documenter`, `DocumenterBridge`, `Options`, `import_module`, `mock` and `INSTANCEATTR`. They set up autodoc with `setup_extension`.
- `sphinx/ext/napoleon` sets up autodoc and connects to `autodoc-process-docstring` and `autodoc-skip-member`.
- `sphinx/ext/apidoc.py` generates `automodule` directives.
- `sphinx/util/inspect.py` has helpers used here (`signature`, `stringify_signature`, `safe_getattr`, `getdoc`, `TypeAliasForwardRef`).

## Tests
Run from the repository root:

`./t bash -c 'python -m pytest tests/test_ext_autodoc*.py -q 2>&1 | tail -30'`

- Test files are `tests/test_ext_autodoc.py`, `_autoattribute`, `_autodata`, `_autofunction`, `_automodule`, `_autoproperty`, `_configs`, `_events`, `_mock`, `_preserve_defaults` and `_private_members`.
- Fixture modules and Sphinx projects are in `tests/roots/test-ext-autodoc/` (package `target/`) and `tests/roots/test-ext-doctest-with-autodoc/`.
- Most tests use the `app` fixture with `@pytest.mark.sphinx('html', testroot='ext-autodoc')` or call a Documenter through a `make_directive_bridge` helper.
- Related tests are in `tests/test_ext_autosummary.py`, `tests/test_ext_napoleon*.py` and `tests/test_util_inspect.py`.
- Only `test_ext_autodoc_mock.py` was run while writing this spec (7 passed). The wrapper has no `docker`, so run each `./t` command on its own.
