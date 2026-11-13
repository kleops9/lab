# Spec: `sphinx/domains/`, `sphinx/ext/autodoc/`, `sphinx/util/`

Sphinx 4.2.0+ (`sphinx/__init__.py`). Paths are relative to the repo root.

## 1. `sphinx/domains/` — language/object domains

A **domain** groups the directives, roles, indices and cross-reference data for one subject area.

### `domains/__init__.py` (base API)
- `ObjType(lname, *roles, **attrs)`: object type label plus the role names that can reference it. `attrs['searchprio']` defaults to 1.
- `IndexEntry` (NamedTuple: name, subtype, docname, anchor, extra, qualifier, descr).
- `Index` (ABC): subclasses set `name`, `localname`, `shortname` and implement `generate(docnames=None) -> (content, collapse)`.
- `Domain`: class attributes `name`, `label`, `object_types`, `directives`, `roles`, `indices`, `dangling_warnings`, `enumerable_nodes`, `initial_data`, `data_version`.
  - `__init__(env)` stores `env.domaindata[name]`, deep-copying `initial_data` on first use. It raises an exception if the stored `data_version` differs from the class's. It then builds the role and directive tables and calls `setup()`.
  - Hooks subclasses override: `clear_doc(docname)`, `merge_domaindata(docnames, otherdata)` (parallel builds), `process_doc`, `check_consistency`, `resolve_xref(...) -> Element|None`, `resolve_any_xref(...) -> [(role, node)]`, `get_objects()` (6-tuples feeding search and intersphinx), `get_full_qualified_name`, `get_type_name`, `get_enumerable_node_type`.
  - `role(name)` and `directive(name)` return callables that prefix the domain name for warnings and set `env.temp_data['default_role']`-style context.

### Concrete domains
| File | Domain (`name`) | Main classes |
|---|---|---|
| `python.py` | `py` | `PythonDomain`, `PyObject` (base `ObjectDescription`), `PyFunction`, `PyClasslike`, `PyMethod`/`PyClassMethod`/`PyStaticMethod`, `PyAttribute`, `PyProperty`, `PyVariable`, `PyDecorator*`, `PyModule`, `PyCurrentModule`, `PyXRefRole`, `PythonModuleIndex`, `PyXrefMixin`/`PyField`/`PyTypedField`/`PyGroupedField`. Also `ObjectEntry`, `ModuleEntry`. |
| `std.py` | `std` | `StandardDomain` (labels, terms, options, envvars, `doc`/`ref`/`numref`/`download`), `GenericObject`, `Cmdoption`, `Program`, `Glossary`, `ProductionList`, `Target`, `*XRefRole`. |
| `c.py`, `cpp.py` | `c`, `cpp` | Large hand-written declaration parsers (AST classes, `DefinitionParser`), `CDomain`/`CPPDomain`, with symbol tables (`Symbol`). They share `util/cfamily.py`. |
| `javascript.py` | `js` | `JavaScriptDomain`, `JSObject`, `JSCallable`, `JSModule`. |
| `rst.py` | `rst` | `ReSTDomain`, `ReSTDirective`, `ReSTRole`, `ReSTDirectiveOption`. |
| `math.py` | `math` | `MathDomain`, `MathReferenceRole` (equation numbering and refs). |
| `citation.py` | `citation` | `CitationDomain` plus `CitationDefinitionTransform` and `CitationReferenceTransform`. |
| `index.py` | `index` | `IndexDomain`, `IndexDirective`, `IndexRole`. |
| `changeset.py` | `changeset` | `ChangeSetDomain`, `VersionChange` (`versionadded`/`versionchanged`/`deprecated`). |

Each file has `setup(app)`, which calls `app.add_domain(...)`. `sphinx/registry.py` lists the built-ins (`builtin_extensions` in `application.py` loads them). Domains are accessed as `env.get_domain('py')`.

### Behaviour callers rely on
- Domain data lives in `env.domaindata`, which is pickled. Keep it picklable, and bump `data_version` when its shape changes.
- `clear_doc` must remove everything a document contributed (incremental builds). `merge_domaindata` must merge worker results and may raise `NotImplementedError` (which marks the extension as not parallel-read safe).
- Python domain:
  - `objects` maps full name to `ObjectEntry(docname, node_id, objtype, aliased)`, and `modules` maps name to `ModuleEntry`.
  - Duplicate names produce a warning, not an error.
  - `resolve_xref` searches according to the `refspecific` flag (leading `.`) and the `py:module`/`py:class` context. `resolve_any_xref` returns all matches. `builtins` and `None` have special handling, so annotations resolve to the Python docs through intersphinx.
  - `:type:` and `:rtype:` fields are converted to xrefs by `PyXrefMixin`.
  - Signatures are parsed by `_parse_arglist` and `_pseudo_parse_arglist`. On a syntax error they fall back to plain text with a warning.
- Roles return `([nodes], [system_messages])`. A broken reference yields `None` from `resolve_xref`, and the post-transform in `transforms/post_transforms/__init__.py` then warns (`ref.*` types).
- `StandardDomain.resolve_xref` dispatches by `typ` to `_resolve_*_xref`; unknown labels warn `std.ref`.

## 2. `sphinx/ext/autodoc/` — docstring import and documentation generation

`__init__.py`:
- `Documenter` is the base class, and each subclass documents one kind of object: `ModuleDocumenter`, `ClassDocumenter`, `ExceptionDocumenter`, `FunctionDocumenter`, `DecoratorDocumenter`, `DataDocumenter`, `MethodDocumenter`, `AttributeDocumenter`, `PropertyDocumenter`, `NewTypeDataDocumenter`, `NewTypeAttributeDocumenter`.
- Mixins provide specialised import and signature behaviour: `DocstringSignatureMixin`, `GenericAliasMixin`, `TypeVarMixin`, `SlotsMixin`, and others.
- Class attributes `objtype`, `priority`, `option_spec` and `can_document_member(member, membername, isattr, parent)` decide which documenter handles an object when the directive type is not explicit.
- `deprecated.py` holds legacy documenter classes, re-exported from the package for compatibility.
- `generate()` pipeline: `parse_name` → `import_object` → `check_module` → `format_signature` → emit directive header → `add_content` (docstring, with `autodoc-process-docstring`) → `document_members`.
- `generate()` returns silently, after a warning with `type='autodoc'`, when an import fails. It does not raise.
- Option helpers: `members_option`, `bool_option`, `inherited_members_option`, `member_order_option`, and others. `ALL` is the sentinel for "all members". `cut_lines` and `between` are listener factories.
- `setup()` registers the documenters, config values (`autodoc_member_order='alphabetical'`, `autodoc_default_options={}`, `autodoc_docstring_signature=True`, `autodoc_mock_imports=[]`, `autodoc_typehints='signature'`, `autodoc_typehints_description_target='all'`, `autodoc_type_aliases={}`, `autodoc_warningiserror=True`, `autodoc_inherit_docstrings=True`, `autodoc_class_signature='mixed'`) and the events `autodoc-before-process-signature`, `-process-docstring`, `-process-signature`, `-skip-member`, `-process-bases`. It also loads `preserve_defaults`, `type_comment` and `typehints`.
- The old value `'alphabetic'` is migrated to `'alphabetical'` with a warning.

Other modules:
- `directive.py`: `AutodocDirective` (one registered directive per documenter via `add_autodocumenter`), `DocumenterBridge` (options, result `StringList`, state), `process_documenter_options`, `parse_generated_content`. Only options in the documenter's `option_spec` are accepted. Defaults from `autodoc_default_options` are merged, and a `no-` prefix negates one.
- `importer.py`: `import_module`, `import_object(modname, objpath, objtype, attrgetter, warningiserror)`, `get_module_members`, `get_object_members`, `get_class_members` (returns name → `ObjectMember`/`Attribute`, handles MRO, `__slots__`, name mangling via `mangle`/`unmangle`). `import_object` raises `ImportError` with a combined message.
- `mock.py`: `mock(modnames)` context manager (installs `MockFinder`, which returns `_MockModule`/`_MockObject` placeholders and restores `sys.modules` on exit), `ismock`, `undecorate`.
- `typehints.py`: with `autodoc_typehints='description'` or `'both'`, `record_typehints` (on `autodoc-process-signature`) stores annotations in `env.temp_data`, and `merge_typehints` adds `:type:`/`:rtype:` fields to the content node.
- `type_comment.py` adds signatures from `# type:` comments. `preserve_defaults.py` renders the source text of defaults (`DefaultValue`), controlled by `autodoc_preserve_defaults` (default `False`).

**Callers.**
- Inside this tree: `sphinx.application.Sphinx.add_autodocumenter` and `add_autodoc_attrgetter`, with state in `registry.documenters` and `registry.autodoc_attrgettrs`. `get_documenters(app)` reads that registry.
- Outside this tree: `ext/autosummary` (`import_by_name`, documenters), `ext/napoleon` (hooks `autodoc-process-docstring`), `ext/apidoc`, `ext/coverage`, `ext/viewcode`, and `ext/inheritance_diagram` (importing).

Invariants: documenters must not mutate the target object. Attribute access should go through `get_attr`, which is `safe_getattr` plus the registered attrgetters. Import runs inside `mock()`. `env.temp_data['autodoc:module'|'autodoc:class']` are set during member documentation and reset to `None` afterwards.

## 3. `sphinx/util/` — shared helpers

- `__init__.py`: `docname_join`, `path_stabilize`, `get_matching_files`, `FilenameUniqDict`, `DownloadFiles`, `parselinenos`, `import_object`, `split_full_qualified_name`, `status_iterator`, `progress_message`, `md5`/`sha1`, `save_traceback`, `split_index_msg`, `isurl`, `encode_uri`.
- `logging.py`: `getLogger(name)` returns a `SphinxLoggerAdapter` supporting `type=`, `subtype=`, `location=`, `nonl=`, `color=`, `once=` kwargs. Warnings honour `suppress_warnings` and `-W`. Also `pending_logging`, `pending_warnings`, `suppress_logging`, `prefixed_warnings`, `skip_warningiserror`, and `setup(app, status, warning)`. **Use this logger, not `print`.**
- `docutils.py`: `SphinxDirective`/`SphinxRole`/`ReferenceRole` (provide `.env`, `.config`, `get_source_info`), `SphinxTranslator`, `sphinx_domains` (resolves `domain:name` for directives/roles), `docutils_namespace`, `register_node`/`register_role`, `new_document`, `switch_source_input`, `LoggingReporter`.
- `nodes.py`: node helpers (`nested_parse_with_titles`, `process_index_entry`, `make_refnode`, `traverse_translatable_index`, `extract_messages`, `apply_source_workaround`, `inline_all_toctrees`, `clean_astext`, `split_explicit_title`, `make_id`, `is_translatable`, `NodeMatcher`). `docfields.py`: `Field`, `GroupedField`, `TypedField` and `DocFieldTransformer`, which turns field lists in object descriptions into structured output (used by `ObjectDescription` and the domains).
- `inspect.py`: introspection wrappers used heavily by autodoc: `signature`, `stringify_signature`, `signature_from_str`, `getdoc`, `safe_getattr`, `object_description`, `unwrap_all`, `isclassmethod`, `isstaticmethod`, `isattributedescriptor`, `is_singledispatch_*`, `iscoroutinefunction`, `getslots`, `getannotations`. `safe_getattr` converts any exception to `AttributeError` (the default is returned if given). `signature` evaluates string annotations with `type_aliases` and tolerates failures.
- `typing.py`: `restify(cls)` (type → reST role text), `stringify(annotation)` (type → string), `get_type_hints`. These have separate paths for Python ≥3.7 and 3.6.
- `docstrings.py` (`prepare_docstring` dedents and strips, always ending with an empty line; `separate_metadata`), `rst.py` (`prepend_prolog`, `append_epilog`, `default_role`, `heading`, `escape`), `cfamily.py` (C/C++ lexing, `BaseParser`, `ASTAttribute`), `inventory.py` (`InventoryFile.load/dump`, objects.inv v1/v2), `i18n.py` (`CatalogRepository`, `format_date`, `docname_to_domain`), `osutil.py` (`ensuredir`, `copyfile`, `relpath`, `cd`, `SEP`), `fileutil.py` (`copy_asset`, `copy_asset_file`), `template.py` (`SphinxRenderer`), `matching.py` (`Matcher`, `patmatch`), `console.py`, `jsdump.py`, `images.py`, `png.py`, `math.py`, `parallel.py` (`ParallelTasks`), `requests.py`, `tags.py` (`Tags`), `texescape.py`, `smartypants.py`, `pycompat.py`, `compat.py`, `build_phase.py` (`BuildPhase`), `stemmer/`.
- Dependency direction: `util` must not import `domains` or `ext` at module level (only under `TYPE_CHECKING`). Nearly every package in `sphinx/` imports `util`.

## 4. Tests

Run from the repo root, inside the project environment:

    ./t python -m pytest tests/test_domain_*.py tests/test_ext_autodoc*.py tests/test_util*.py -q

Test files by area:
- Domains: `test_domain_c.py`, `test_domain_cpp.py`, `test_domain_js.py`, `test_domain_rst.py`, `test_domain_std.py`. The Python domain tests are `test_domain_py.py` where present; none exists in this checkout.
- Autodoc: `test_ext_autodoc*.py` (including `_mock`, `_configs`, `_events`, `_preserve_defaults`).
- Util: `test_util*.py`, `test_pycode*.py` (neighbours).
- Related: `test_build_html.py` and `test_ext_intersphinx.py` exercise the domains end to end.

The tests use fixtures from `tests/conftest.py` (`app`, `make_app`, `app_params`) and the `@pytest.mark.sphinx('html', testroot='...')` marker. The test roots are in `tests/roots/test-*` (autodoc targets are in `test-ext-autodoc/target/`). Use `-k name` for a single test. A subset (`test_domain_js.py` and `test_util_inspect.py`) was run here and gave 48 passed.
