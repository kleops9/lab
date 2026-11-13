# Specification: `sphinx/ext/autodoc/`

autodoc imports Python objects, reads their docstrings and signatures, and generates reST. It then parses that reST into doctree nodes. It is enabled with `extensions = ['sphinx.ext.autodoc']`.

## Modules

### `__init__.py` (the extension, ~1900 lines)
- **Option converters**: `members_option`, `members_set_option`, `inherited_members_option`, `member_order_option`, `annotation_option`, `bool_option`, `identity`, `merge_special_members_option`. They parse directive options.
  - `members_option` returns `ALL` for an empty argument, else a list of names.
  - `bool_option` returns `True` for any argument.
- **Docstring helpers**: `cut_lines(pre, post, what)` and `between(marker, what, keepempty, exclude)`. Both return handlers for `autodoc-process-docstring`.
- `Options(dict)`: attribute access that maps `_` to `-`. A missing key gives `None`.
- **`Documenter`** is the base class.
  - Class attributes: `objtype`, `content_indent`, `priority`, `member_order`, `titles_allowed`, `option_spec`.
  - `can_document_member(member, membername, isattr, parent)` is a classmethod that decides whether a documenter handles a member.
  - Pipeline in `generate(more_content, real_modname, check_module, all_members)`:
    1. `parse_name`, then `import_object`.
    2. Find the real module and build a `ModuleAnalyzer` (`sphinx.pycode`) for attribute docs.
    3. `check_module`.
    4. `format_signature`, which emits `autodoc-before-process-signature` and `autodoc-process-signature`.
    5. `add_directive_header`, `add_content` (emits `autodoc-process-docstring`), and `document_members`.
  - Members come from `get_object_members`, then `filter_members` (emits `autodoc-skip-member`) and `sort_members`.
- **Subclasses**:
  - `ModuleDocumenter`, which handles `__all__`.
  - `ModuleLevelDocumenter` and `ClassLevelDocumenter`, which differ in how they resolve names.
  - `FunctionDocumenter`, `SingledispatchFunctionDocumenter`, `DecoratorDocumenter`.
  - `ClassDocumenter` and `ExceptionDocumenter`.
  - `DataDocumenter` and `DataDeclarationDocumenter`.
  - `MethodDocumenter` and `SingledispatchMethodDocumenter`.
  - `AttributeDocumenter`, `PropertyDocumenter`, `InstanceAttributeDocumenter`, `SlotsAttributeDocumenter`.
  - Mixins `DocstringSignatureMixin` and `DocstringStripSignatureMixin`. They read a signature from the first docstring line when `autodoc_docstring_signature` is true.
- `autodoc_attrgetter(app, obj, name, *defargs)` tries the getters registered through `app.add_autodoc_attrgetter` and falls back to `safe_getattr`.
- `get_documenters(app)` is deprecated. `migrate_autodoc_member_order` maps the old `'alphabetic'` to `'alphabetical'` on `config-inited`.
- `setup(app)` does the following:
  - Registers all 12 documenters with `app.add_autodocumenter`.
  - Registers the config values and events listed below.
  - Loads `type_comment` and `typehints` with `setup_extension`.

### `directive.py`
- `AutodocDirective(SphinxDirective)` is registered once per documenter, as `auto<objtype>`.
  - It takes one required argument and has content.
  - Its `option_spec` is `DummyOptionSpec`, which accepts any option.
- `run()` does this:
  1. Looks up the documenter in `registry.documenters` by `self.name[4:]`.
  2. Calls `process_documenter_options`.
  3. Runs `documenter.generate(more_content=self.content)`.
  4. Parses the result with `parse_generated_content`, using `nested_parse_with_titles` if `titles_allowed`.
  5. Adds the files used to the document's dependencies.
- `process_documenter_options` applies `autodoc_default_options` for the names in `AUTODOC_DEFAULT_OPTIONS`.
  - A `no-<name>` option cancels the default.
  - `assemble_option_dict` then validates the options against the documenter's `option_spec`.
- `DocumenterBridge` carries `env`, `reporter`, `genopt` (the options), `result` (a `StringList`), `filename_set` and `state`. `warn()` is its warning method.

### `importer.py`
- `import_module(modname, warningiserror)` wraps `importlib.import_module` and converts any `BaseException` (including `SystemExit`) to `ImportError(exc, traceback)`.
- `import_object(modname, objpath, objtype, attrgetter, warningiserror)` returns `[module, parent, object_name, obj]`.
  - If the import fails, it retries with the parent module and moves the last component onto `objpath`.
  - On failure it raises `ImportError` with a detailed message as `args[0]`.
- `get_module_members(module)` returns `(name, value)` pairs from `dir()`.
- `get_object_members(subject, objpath, attrgetter, analyzer)` returns an `OrderedDict` of `Attribute` entries. It merges class members, annotations and `analyzer` attribute docs. This includes `INSTANCEATTR` entries.

### `mock.py`
- `mock(modnames)` is a context manager. It puts a `MockFinder` at the front of `sys.meta_path` and removes it on exit, even after an error. Listed modules and their submodules import as `_MockModule`.
- `_MockObject` returns a new mock for any attribute, call or subscript.
- `_MockObject` can be subclassed, through `__mro_entries__`.
- `_MockObject` has `__sphinx_mock__ = True`.

### `type_comment.py`
- `get_type_comment(obj, bound_method)` parses a `# type:` comment into a `Signature`. It returns `None` when the source is unavailable or fails to parse.
- `update_annotations_using_type_comments` is connected to `autodoc-before-process-signature`. It adds missing entries to `obj.__annotations__`.

### `typehints.py`
- `record_typehints` is connected to `autodoc-process-signature`. It stores stringified annotations in `env.temp_data['annotations']`.
- `merge_typehints` is connected to `object-description-transform`. It runs only when `autodoc_typehints == 'description'` and the domain is `py`. For classes it runs only when `autoclass_content` is `init` or `both`. It inserts `:type:` and `:rtype:` fields into the description's field list.

## Callers and integration
- `sphinx/application.py` `add_autodocumenter` and `registry.py` hold the documenters (`registry.documenters`) and `autodoc_attrgettrs`. `add_autodocumenter` also registers `AutodocDirective` as `auto<objtype>`.
- `sphinx/ext/autosummary` (`__init__.py`, `generate.py`) uses `Documenter`, `DocumenterBridge`, `Options`, `import_module`, `mock` and the `autodoc-skip-member` event. It calls `setup_extension('sphinx.ext.autodoc')`.
- `sphinx/ext/napoleon` loads autodoc and connects to `autodoc-process-docstring`.
- `sphinx/ext/apidoc.py` generates `automodule` directives. `sphinx/cmd/quickstart.py` offers autodoc as an extension. `sphinx/testing/util.py` and `sphinx/events.py` also mention it.

## Configuration and events
- **Config values**:
  - `autoclass_content`: `'class'`, with choices `both`, `class` and `init`.
  - `autodoc_member_order`: `'alphabetical'`, with choices `alphabetical`, `bysource` and `groupwise`.
  - `autodoc_default_options`: `{}`.
  - `autodoc_docstring_signature`: `True`.
  - `autodoc_mock_imports`: `[]`.
  - `autodoc_typehints`: `'signature'`, with choices `signature`, `description` and `none`.
  - `autodoc_warningiserror`: `True`.
  - `autodoc_inherit_docstrings`: `True`.
- **Events**: `autodoc-before-process-signature`, `autodoc-process-signature`, `autodoc-process-docstring` and `autodoc-skip-member`.

## Behaviour callers rely on
- **Name parsing**: `parse_name` returns `False` when no module can be determined. `generate` then warns with `type='autodoc'` and produces nothing. Module-level objects need a module from `py:module`/`currentmodule` or an explicit `module::name`. A `::` separates the module from the object path.
- **Import errors** are logged as warnings (`type='autodoc'`, `subtype='import_object'`). `env.note_reread()` is called and `generate` returns without output. They are never raised.
- **Output**: `generate` appends reST lines to `directive.result`. The lines are indented by `content_indent` (empty for modules).
  - `:noindex:`, `:module:` and `:annotation:` go into the header.
  - Source locations are recorded through `add_line` and `get_sourcename`.
- **Member selection** (`filter_members`):
  - Private members are skipped unless `private-members` is set or the member is listed explicitly. Names starting with `_` count as private.
  - Special members (`__x__`) are skipped unless `special-members` is set.
  - Undocumented members are skipped unless `undoc-members` is set.
  - `exclude-members` always excludes.
  - Inherited members are skipped unless `inherited-members` is set. A class name as the value limits inheritance to that base.
  - `autodoc-skip-member` handlers can override these decisions.
  - Attribute docs found by the analyzer (`#:` comments and docstrings after assignments) count as documentation.
- **Module members**:
  - By default, members come from `__all__` when it is valid (a list or tuple of strings). An invalid `__all__` is ignored with a warning.
  - `ignore-module-all` disables this.
  - Members imported from other modules are skipped unless `imported-members` is set.
  - `check_module` makes a member generate only if its `__module__` matches.
- **Ordering**: sorting uses `member-order`, which overrides `autodoc_member_order`. `bysource` uses the analyzer's tag order. `groupwise` uses each documenter's `member_order`. The default is alphabetical.
- **Documenter choice**: for each member, the registered documenters whose `can_document_member` returns true are compared by `priority`. The highest wins.
- **Signatures**:
  - A docstring signature (`name(args) -> ret`) overrides introspection when `autodoc_docstring_signature` is on.
  - A handler for `autodoc-process-signature` may return `(args, retann)`.
  - `autodoc_typehints` `none` or `description` strips annotations from signatures. Builtins and C functions may have no signature, and in that case the signature is empty.
- **Docstrings**: `autoclass_content` selects the class docstring, the `__init__` docstring, or both. `autodoc_inherit_docstrings` controls whether docstrings are inherited from base classes.
- **Mocking** is active only inside `Documenter.import_object` (and autosummary's imports).
- **Options error**: an unknown option or an invalid value produces `logger.error` and the directive returns `[]`.
- **Parallel safety**: the extension declares `parallel_read_safe` as `True`.
- `autodoc_warningiserror` set to `False` stops warnings during import from being treated as errors.

## Tests
Run these from the repo root:

```
./t python -m pytest tests/test_ext_autodoc.py tests/test_ext_autodoc_autofunction.py \
    tests/test_ext_autodoc_events.py tests/test_ext_autodoc_mock.py \
    tests/test_ext_autodoc_private_members.py
```

- `./t python -m pytest tests/test_ext_autodoc.py -k <name>` runs a subset.
- Fixtures and sample code live in `tests/roots/test-ext-autodoc/` (`target/`). `test-ext-doctest-with-autodoc` is a related root.
- Related tests: `tests/test_ext_autosummary.py`, `tests/test_ext_napoleon*.py`, `tests/test_ext_apidoc.py`.
- Style checks: `./t python -m flake8 sphinx/ext/autodoc` and `./t python -m mypy sphinx/ext/autodoc`.
