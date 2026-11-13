# Spec: `sphinx/domains/` and `sphinx/util/` (Sphinx 3.4.0)

## 1. Domains (`sphinx/domains/`)

A *domain* groups the directives, roles, object types, indices and cross-reference resolution for one kind of thing (Python objects, C++ entities, labels, ...). Domain state is stored in the `BuildEnvironment` and pickled with it.

### 1.1 Base classes: `sphinx/domains/__init__.py`
- `ObjType(lname, *roles, **attrs)`: object type description. `roles` lists the role names that can reference it. The first role is the one `role_for_objtype` returns. `attrs` holds extras such as `searchprio` (default 1).
- `Index`: base for domain indices (`name`, `localname`, `shortname`). `generate(docnames=None)` returns `(content, collapse)`, where content is a list of `(letter, [IndexEntry...])`. Subclasses must override it.
- `Domain`: base class. Class attributes:
  - `name` and `label`
  - `object_types`, `directives`, `roles`, `indices`
  - `dangling_warnings`, `enumerable_nodes`
  - `initial_data` and `data_version`
- `Domain.__init__(env)`:
  - Copies the class-level dicts and lists into per-instance copies, so extensions can mutate them safely.
  - Creates `env.domaindata[name]` as a deepcopy of `initial_data` plus `'version'`.
  - Raises `OSError` if existing data has a different `version` than `data_version`. The environment loader treats this as "discard the pickle".
  - Builds `objtypes_for_role(role)` and `role_for_objtype(objtype)`. The latter gives `''` for a type with no roles.
- `Domain.setup()` registers a `<domain>-<index.name>` hyperlink target in the std domain for each index that has both `name` and `localname`.
- `Domain.role(name)` and `Domain.directive(name)`:
  - Return an adapter that injects the full name `"domain:name"` as the role's first argument or the directive's `self.name`.
  - Adapters are cached.
  - Return `None` for unknown names.
- Hooks that subclasses implement:
  - `clear_doc(docname)`, `merge_domaindata(docnames, otherdata)` (parallel read), `process_doc(env, docname, document)`, `check_consistency()`, `process_field_xref(pnode)`.
  - `resolve_xref(env, fromdocname, builder, typ, target, node, contnode)` returns a node or `None`.
  - `resolve_any_xref(...)` returns a list of `("domain:role", node)`.
  - `get_objects()` yields `(name, dispname, type, docname, anchor, priority)`. Priority is 1 default, 0 important, 2 unimportant, -1 hidden from search. The base class returns `[]`.
  - `get_type_name(type, primary=False)`, `get_enumerable_node_type(node)`, `get_full_qualified_name(node)`.
- Base defaults: `merge_domaindata` and `resolve_any_xref` raise `NotImplementedError`. `clear_doc`, `process_doc`, `check_consistency`, `process_field_xref` and `resolve_xref` do nothing (`resolve_xref` returns `None`). `resolve_xref` may raise `sphinx.environment.NoUri` to suppress a link.

### 1.2 Concrete domains
Each module has a `setup(app)` that calls `app.add_domain(...)`. The modules are loaded through `builtin_extensions` in `sphinx/application.py`.

| File | Domain (`name`) | Main contents |
|---|---|---|
| `python.py` | `PythonDomain` (`py`) | `PyObject` (an `ObjectDescription`) and subclasses `PyFunction`, `PyVariable`, `PyClasslike`, `PyMethod`, `PyClassMethod`, `PyStaticMethod`, `PyAttribute`, `PyDecorator*`. Also `PyModule`, `PyCurrentModule`, `PyXRefRole`, `PythonModuleIndex`, `PyXrefMixin`, `PyField`, `PyGroupedField`, `PyTypedField`. `_parse_annotation`, `_parse_arglist` and `type_to_xref` turn signature text into nodes. `builtin_resolver` is connected to `missing-reference` at priority 900. |
| `std.py` | `StandardDomain` (`std`) | `GenericObject`, `EnvVar`, `Cmdoption`, `Program`, `Target`, `Glossary`, `ProductionList`, and the roles `ref`, `numref`, `doc`, `term`, `option`, `envvar`, `token`, `keyword`. Also `make_glossary_term` and `warn_missing_reference`. |
| `c.py`, `cpp.py` | `CDomain` (`c`), `CPPDomain` (`cpp`) | Each has its own `DefinitionParser` (built on `util/cfamily.BaseParser`), a large AST class family, `CObject` or `CPPObject`, and XRef roles. These are the biggest files (about 3.8k and 7.6k lines). Change them with care and run their tests. |
| `javascript.py` | `JavaScriptDomain` (`js`) | `JSObject`, `JSCallable`, `JSConstructor`, `JSModule`, `JSXRefRole`. |
| `rst.py` | `ReSTDomain` (`rst`) | `ReSTDirective`, `ReSTDirectiveOption`, `ReSTRole`, and `parse_directive`. |
| `math.py` | `MathDomain` (`math`) | Equation numbering and the `math:numref` role. |
| `citation.py` | `CitationDomain` (`citation`) | `CitationDefinitionTransform`, `CitationReferenceTransform`. |
| `changeset.py` | `ChangeSetDomain` (`changeset`) | `VersionChange`, which implements `versionadded`, `versionchanged` and `deprecated`. |
| `index.py` | `IndexDomain` (`index`) | `IndexDirective`, `IndexRole`. |

### 1.3 Behaviour callers rely on
- **Python data:**
  - `data['objects']` maps fullname to `ObjectEntry(docname, node_id, objtype)`, and `data['modules']` maps modname to `ModuleEntry`. `env_version` is 2.
  - `note_object` warns on duplicates (`other instance in <doc>`) unless `:noindex:` is used. The first registration is kept.
  - `find_obj(env, modname, classname, name, type, searchmode=0)` strips a trailing `()`. An empty name returns `[]`.
    - Mode 0 is exact: name, then class.name, then mod.name, then mod.class.name. For `type == 'mod'` only an exact match counts.
    - Mode 1 (`refspecific`, i.e. a `.name` target, and `:any:`) filters by the role's object types and falls back to suffix matching (`endswith('.'+name)`).
  - `resolve_xref` falls back from `attr` to `meth` (for properties). With multiple matches it logs a warning (type `ref`, subtype `python`) and uses the first. Module refs get a title with synopsis, platform and "(deprecated)".
  - Context comes from the `py:module` and `py:class` keys in `env.ref_context`.
- **Std data:** `progoptions`, `objects`, `labels` and `anonlabels`. The `genindex`, `modindex` and `search` labels are pre-seeded.
  - `ref`, `numref`, `keyword` and `term` are lowercased where the role says `lowercase=True`.
  - Roles with `warn_dangling` use `dangling_warnings` messages.
  - `enumerable_nodes` defaults to figure, table and code-block, and is extended from `env.app.registry.enumerable_nodes`.
  - `numref` needs `numfig`.
  - `StandardDomain.process_doc` collects labels from section titles and explicit targets.
- **Duplicates and cleanup:** domains key their data by docname and implement `clear_doc` by deleting entries from that document. `merge_domaindata` must merge only entries whose docname is in `docnames`.
- **Cross-reference flow:** roles create `pending_xref` nodes. `sphinx/transforms/post_transforms/__init__.py` (`ReferencesResolver`) calls `domain.resolve_xref`, or `resolve_any_xref` for `any`. If that returns `None` it emits `missing-reference` and then `warn_missing_reference`.

### 1.4 Callers outside `domains/`
- `sphinx/registry.py` stores domains and extra directives, roles, indices and object types, and `create_domains` instantiates them.
- `sphinx/environment/__init__.py` holds `env.domains` and `get_domain`, and calls `clear_doc`, `merge_domaindata`, `process_doc` and `check_consistency`.
- `sphinx/util/docutils.py` `sphinx_domains` hooks role and directive lookup.
- Builders, writers, `sphinx/directives/*`, transforms, several `ext/*` modules and `environment/adapters/indexentries.py` also import from `sphinx.domains`.
- `sphinx/util/nodes.py` and `sphinx/util/typing.py` import from `sphinx.domains` too.

## 2. Utilities (`sphinx/util/`)

`sphinx.util` is imported from about 130 modules, so changes to any signature here affect much of Sphinx. These are mostly independent helpers.

### 2.1 `__init__.py`
Many small helpers:
- **Files and docnames:**
  - `docname_join`, `path_stabilize`, `get_matching_files` and `get_matching_docs`, `get_filetype`.
  - `FilenameUniqDict` and `DownloadFiles` (maps a file to a unique name or id and the docnames that use it).
- **Parsing and decoding:**
  - `parselinenos(spec, total)`, which parses specs like `"1,3-5"` and raises `ValueError` on bad input.
  - `detect_encoding`, `force_decode`.
- **Index and name helpers:**
  - `split_index_msg`, which raises `ValueError` for an unknown type.
  - `split_full_qualified_name`.
- **Importing and source lookup:**
  - `import_object`, which raises `ExtensionError`.
  - `get_module_source` (raises `PycodeError`) and `get_full_modname`.
  - `get_filetype` raises `FiletypeNotFoundError`.
- **Progress and misc classes:**
  - `status_iterator`, `progress_message`.
  - `PeekableIterator`, `Tee`, `attrdict`.
  - `save_traceback`, `encode_uri`, `xmlname_checker`, and the RFC1123 date helpers.

### 2.2 Docutils integration
- `docutils.py`:
  - `docutils_namespace`, `register_directive` and `register_role` (and the node equivalents), `patch_docutils`.
  - `sphinx_domains` (see 1.4). Lookup order is the explicit `domain:name`, then the default domain from `env.temp_data['default_domain']`, then `std`, then plain docutils. Names are lowercased.
  - `SphinxDirective` (adds `.env` and `.config`), `SphinxRole`, `ReferenceRole` and `SphinxTranslator`.
  - `LoggingReporter`, `new_document`.
- `nodes.py`:
  - `NodeMatcher`.
  - Translatable-node and message extraction: `is_translatable`, `extract_messages`.
  - `nested_parse_with_titles`.
  - `split_explicit_title` (parses `title <target>`).
  - `process_index_entry` and `make_id`, `make_refnode`, `set_source_info`.
  - `inline_all_toctrees`, `process_only_nodes`.
- `docfields.py`: `Field`, `GroupedField`, `TypedField` and `DocFieldTransformer`. These turn `:param x:` style field lists into structured nodes and are used by `ObjectDescription` in the domains. The `Py*Field` classes extend them.
- `rst.py`: `prepend_prolog`, `append_epilog`, `escape`, `heading`, `default_role`.

### 2.3 Logging and errors
- `logging.py`:
  - `getLogger(name)` returns a `SphinxLoggerAdapter` under the `sphinx` namespace. It accepts `type`, `subtype`, `location`, `nonl`, `color` and `once` kwargs.
  - Warning suppression uses `suppress_warnings` and `is_suppressed_warning`. `-W` turns warnings into errors through `WarningIsErrorFilter`.
  - Context managers `pending_warnings`, `pending_logging`, `suppress_logging`, `skip_warningiserror` and `prefixed_warnings`.
  - `setup(app, status, warning)` installs the handlers.
- `console.py`: colour helpers (`colorize`, `strip_colors`, `nocolor`, ...).
- `parallel.py`: `ParallelTasks` (fork-based) and `SerialTasks`. `make_chunks` splits work.

### 2.4 Python introspection and typing
- `inspect.py`:
  - `signature`, `stringify_signature`, `evaluate_signature`, `signature_from_str` and `signature_from_ast`.
  - `getdoc`, `safe_getattr`, `safe_getmembers`, `object_description`, `is*` predicates, `unwrap`, `unpartial`, and the `Signature` class.
  - These are used mainly by `ext/autodoc`.
- `typing.py`: `restify(cls)` returns a reST role string. `stringify(annotation)` returns a plain string. `get_type_hints` has Python-3.6 and 3.7+ code paths. There are `TextlikeNode`, `RoleFunction` and `NodeVisitor` type aliases.
- `docstrings.py`: `prepare_docstring`, `prepare_commentdoc`. `fileutil.py`: `copy_asset`.
- `cfamily.py`:
  - Shared by the C and C++ domains: `BaseParser`, `DefinitionError`, `NoOldIdError`, `ASTBaseBase`, and the attribute ASTs.
  - `BaseParser` has `fail`/`warn`, `skip_string`, `skip_word`, `skip_ws` and `assert_end`. Parse errors are raised as `DefinitionError`.

### 2.5 Files, i18n, templates and other helpers
- `osutil.py`: `ensuredir`, `relative_uri`, `copyfile`, `movefile`, `copytimes`, `relpath`, `abspath`, `cd`, `rmtree`, `make_filename`, `os_path` and `canon_path` (convert between native and `/` paths), and `FileAvoidWrite` (writes only if the content changed).
- `i18n.py`: `CatalogInfo`, `CatalogRepository`, `find_catalog_source_files`, `format_date` (strftime plus babel), `search_image_for_language`.
- `template.py`: `SphinxRenderer`, `FileRenderer`, `ReSTRenderer`, `LaTeXRenderer`, `SphinxTemplateLoader`.
- `tags.py`: `Tags` and `BooleanParser` (for `only` expressions).
- `inventory.py`: `InventoryFile.load`/`dump` (objects.inv v1 and v2) and `InventoryFileReader`.
- Small helpers: `matching.py` (`compile_matchers`, `patmatch`, `patfilter`), `images.py`, `png.py`, `jsdump.py`, `jsonimpl.py`, `math.py`, `texescape.py`, `smartypants.py`, `stemmer/`, `requests.py`, `pycompat.py`, `compat.py`, `build_phase.py`.

## 3. Tests
Run commands from the repo root. In this checkout, wrap them as `./t python -m pytest ...`.

```
./t python -m pytest tests/test_domain_std.py tests/test_domain_c.py tests/test_domain_cpp.py tests/test_domain_js.py tests/test_domain_rst.py -q
./t python -m pytest tests/test_util*.py -q
```
- There is no `tests/test_domain_py.py` in this checkout. Python-domain behaviour is exercised indirectly through the build, `ext_autodoc` and `test_build_*` tests.
- Tests use the `app` fixture and `tests/roots/test-*` projects (`tests/conftest.py`).
- At the time of writing, `tests/test_domain_std.py::test_productionlist` fails (`assert 3 == 2`).
