# Spec: `sphinx/domains/` and `sphinx/util/` (Sphinx 3.1.0)

## 1. Domains (`sphinx/domains/`)

A **domain** groups the directives, roles, indices and per-document object data for one kind of thing (Python objects, C, reST markup, …). Domains are the unit by which Sphinx records objects and resolves cross-references.

### Base module: `domains/__init__.py`
- `ObjType(lname, *roles, **attrs)`: object type description. `lname` is the localised name, `roles` the role names that can refer to it (the first is the default role), and `attrs` holds extras such as `searchprio`.
- `Index`: base class for domain indices (`name`, `localname`, `shortname`). `generate(docnames=None)` returns `(content, collapse)`. Content is a list of `(letter, [IndexEntry])`. `IndexEntry` is a namedtuple `(name, subtype, docname, anchor, extra, qualifier, descr)`.
- `Domain`: subclasses set the class attributes `name`, `label`, `object_types`, `directives`, `roles`, `indices`, `dangling_warnings`, `enumerable_nodes`, `initial_data` and `data_version`.
  - `__init__(env)` copies the class dicts and lists into instance copies, so extensions can extend a domain without touching the class. It builds `objtypes_for_role` and `role_for_objtype`.
  - It stores `self.data` in `env.domaindata[name]`, a deep copy of `initial_data` plus `'version'`. If stored data has a different `version`, it raises `OSError('data of … domain out of date')`, which discards the pickled env.
  - `role(name)` and `directive(name)` return cached adapters that inject the full name `"domain:name"`. They return `None` for unknown names.
  - Methods subclasses override:
    - `clear_doc(docname)`
    - `merge_domaindata(docnames, otherdata)`: the base raises `NotImplementedError`, so a domain without it breaks parallel builds.
    - `process_doc`, `check_consistency`, `process_field_xref`
    - `resolve_xref(env, fromdocname, builder, typ, target, node, contnode)`: returns a node, or `None` if unresolved. It may raise `NoUri` to suppress the `missing-reference` event.
    - `resolve_any_xref(...)`: returns a list of `(role_name, node)`.
    - `get_objects()`: yields `(name, dispname, type, docname, anchor, priority)`. Priority 1 means a normal match, 0 an important one, 2 an unimportant one, and -1 means do not search for it.
    - `get_type_name`, `get_enumerable_node_type`, `get_full_qualified_name`
- Every module has `setup(app)` that calls `app.add_domain(...)` and returns `{'version': 'builtin', 'env_version': N, 'parallel_read_safe': True}`. Built-in domains are registered by `sphinx.registry.SphinxComponentRegistry.create_domains` and `Sphinx.add_domain`. Extensions can add or alter domains with `add_domain`, `add_directive_to_domain`, `add_role_to_domain`, `add_index_to_domain` and `add_object_type`.

### Concrete domains
| File | Domain (`name`) | Contents |
|---|---|---|
| `python.py` | `py` (`PythonDomain`) | `PyObject` is the base of `PyFunction`, `PyClasslike`, `PyMethod`, `PyAttribute`, `PyVariable`, the decorator variants, and others. Also `PyModule` and `PyCurrentModule`, `PyXRefRole`, `PythonModuleIndex`, `_parse_annotation`, `_parse_arglist` and `PyXrefMixin` (plus the `PyField*` classes). `builtin_resolver` is connected to `missing-reference`. |
| `std.py` | `std` (`StandardDomain`) | `GenericObject`, `Cmdoption`/`Program`, `EnvVar`, `Glossary`, `ProductionList`, the `Target` directive, `make_glossary_term`, `split_term_classifiers`, and the roles `term`, `ref`, `numref`, `doc`, `download`, `option`, `envvar`, `token` and `keyword`. It holds labels, anonlabels, progoptions and objects. |
| `c.py`, `cpp.py` | `c`, `cpp` | Large hand-written declaration parsers (`DefinitionParser`, `AST*` classes). `Symbol` is the symbol tree (single `root` per domain; `Symbol.merge`, `clear_doc`). `CObject`/`CPPObject` are the directives. `CDomain`/`CPPDomain` are the domains, with namespace directives and the `c:expr`/`cpp:expr` roles. They share `util/cfamily.py`. |
| `javascript.py` | `js` | `JSObject`, `JSCallable`, `JSConstructor`, `JSModule`, `JavaScriptDomain`. |
| `rst.py` | `rst` | `ReSTDirective`, `ReSTDirectiveOption`, `ReSTRole`, `ReSTDomain`. |
| `math.py` | `math` | `MathDomain` stores equation labels and numbers; it provides the `math:numref` role. |
| `citation.py` | `citation` | `CitationDomain` and `CitationReferenceTransform`. It warns on duplicate or undefined citations. |
| `index.py` | `index` | `IndexDomain`, the `index` directive and role. It records index entries in the domain's data. |
| `changeset.py` | `changeset` | The `versionadded`, `versionchanged` and `deprecated` directives (`VersionChange`). `ChangeSetDomain` records them per version. |

Typical `data` layouts: `py` has `objects` (fullname → `ObjectEntry(docname, node_id, objtype)`) and `modules`. `std` has `objects`, `progoptions`, `labels` and `anonlabels`; its initial data pre-registers `genindex`, `modindex` and `search`. Objects are keyed by name, so a duplicate is warned about and the later definition wins.

### Callers
- **Inside the package:** domains use `sphinx.directives.ObjectDescription`, `sphinx.roles.XRefRole`, `util.docfields`, `util.nodes`, `util.docutils.SphinxDirective`/`SphinxRole`, and `util.logging`.
- **Outside the package:**
  - `sphinx/environment/__init__.py` instantiates domains in `env.domains` and calls `clear_doc`, `merge_domaindata` and `check_consistency`.
  - `BuildEnvironment.get_domain` is used by the transforms in `sphinx/transforms/post_transforms/__init__.py` (`ReferencesResolver`, which calls `resolve_xref`/`resolve_any_xref`).
  - `util/docutils.py` `sphinx_domains` patches docutils so `.. py:function::` and `:py:class:` resolve.
  - Builders (`html`, `gettext`, `changes`, `latex`), `environment/adapters/indexentries.py`, `ext/todo.py`, `ext/mathjax.py`, `ext/napoleon`, `ext/autodoc` and `ext/intersphinx` use domains for indices, object lists and inventories.

### Behaviour callers rely on
- A domain's `data` must be a picklable dict with `'version'`. Bump `data_version` and/or the setup `env_version` when the format changes.
- `clear_doc` must remove every trace of a document, because the doc is re-read on change. `merge_domaindata` must fold in subprocess data for parallel reads.
- Unresolved xrefs return `None`, not an exception. The sole exception is `NoUri`.
- `get_objects()` is the source for the search index, intersphinx inventories (`objects.inv`) and the `any` role.
- `cfamily.DefinitionError` is raised by the parsers on bad signatures. The directives catch it, emit a warning, and fall back to a plain (unparsed) signature.

## 2. Utilities (`sphinx/util/`)
Mostly independent helpers; many are imported by extensions as semi-public API.

- `__init__.py`:
  - Path and file helpers: `docname_join`, `path_stabilize` (forward slashes, NFC-normalised), `get_matching_files` (recursive, sorted, skips excluded dirs/files, follows symlinks), `get_matching_docs`, `get_filetype`.
  - Containers: `FilenameUniqDict` and `DownloadFiles` (keep per-doc references and support `purge_doc`/`merge_other`), `attrdict`, `PeekableIterator`.
  - Misc: `save_traceback`, `get_module_source`, `import_object`, `parselinenos` (`"1,3-5"` → 0-based list; `ValueError` on bad input or out-of-range), `split_index_msg`, `status_iterator`, `progress_message`, `encode_uri`, `epoch_to_rfc1123` and `rfc1123_to_epoch`, `xmlname_checker`.
- `logging.py`: `getLogger(name)` is always under the `sphinx.` namespace. Kwargs `type`, `subtype`, `location`, `nonl`, `color`, `once` are supported. Context managers: `pending_warnings`, `pending_logging`, `suppress_logging`, `skip_warningiserror`, `prefixed_warnings`. Filters handle `suppress_warnings`, `-W`/`warningiserror` (raising `SphinxWarning`), and once-only messages. `setup(app, status, warning)` installs the handlers and is called by `Sphinx.__init__`.
- `docutils.py`: `docutils_namespace`, role, directive and node register/unregister helpers, `sphinx_domains`, `SphinxDirective` (`env`, `config`, `get_source_info`, `set_source_info`), `SphinxRole`, `ReferenceRole`, `SphinxTranslator`, `new_document`, `LoggingReporter`, `patch_docutils`.
- `nodes.py`: `NodeMatcher`, `extract_messages` and `is_translatable` (i18n), `split_explicit_title` (the `title <target>` syntax), `process_index_entry`, `make_id`, `make_refnode`, `set_source_info`, `inline_all_toctrees`, `nested_parse_with_titles`, `clean_astext`, `process_only_nodes`.
- `docfields.py`: `Field`, `GroupedField`, `TypedField`, `DocFieldTransformer`, which turn `:param:`/`:returns:` field lists into structured nodes. Used by the Python, C, C++ and JS domains.
- `cfamily.py`: the shared base for the C and C++ parsers (`BaseParser`, attribute AST classes, `DefinitionError`, `NoOldIdError`).
- `inspect.py`: `signature`, `stringify_signature`, `signature_from_str`, `object_description`, `safe_getattr`, `safe_getmembers`, `getdoc`, and the `is*` predicates. Primarily used by autodoc.
- `typing.py`: `stringify` (annotation → string). Differs between Python 3.6 and 3.7+.
- `inventory.py`: `InventoryFile.load(stream, uri, joinfunc)` reads `objects.inv` v1 and v2 and returns `{type: {name: (proj, version, uri, dispname)}}`. It raises `ValueError` on an invalid header. `dump` writes v2.
- `i18n.py`: `CatalogRepository`, `CatalogInfo` (compile `.po` → `.mo`), `find_catalog*`, `format_date`, `get_image_filename_for_language`.
- `osutil.py` (`ensuredir`, `relative_uri`, `copyfile`, `FileAvoidWrite`, `cd`, `relpath`, `make_filename`), `fileutil.py` (`copy_asset`, `copy_asset_file`), `matching.py` (glob → regex, `Matcher`, `patfilter`), `parallel.py` (`ParallelTasks`, `SerialTasks`, `make_chunks`), `tags.py` (`Tags` for `only` expressions), `template.py` (Jinja renderers), `rst.py` (`prepend_prolog`, `append_epilog`, `escape`, `heading`), `docstrings.py` (`extract_metadata`, `prepare_docstring`, `prepare_commentdoc`), `images.py`, `png.py`, `console.py` (colour, `terminal_safe`, `strip_colors`), `texescape.py`, `smartypants.py`, `jsdump.py` and `jsonimpl.py` (JS/JSON serialisation for the search index), `requests.py` (HTTP with SSL and proxy handling), `build_phase.py`, `compat.py`, `pycompat.py`, `math.py`, `stemmer/` (Porter stemmer for the search index).

### Callers
Almost every package module imports `sphinx.util`. Key consumers:
- `application.py` calls `logging.setup`.
- `builders/` use `osutil`, `fileutil`, `parallel`, `i18n` and `matching`.
- `environment/` uses `get_matching_docs`, `FilenameUniqDict`, `DownloadFiles` and `docutils`.
- `ext/autodoc` uses `inspect`, `typing`, `docstrings` and `import_object`.
- `ext/intersphinx` uses `inventory` and `requests`.
- `search/` uses `jsdump` and `stemmer`.
- `writers/` use `texescape`.

## 3. Tests
Use the project environment with `./t`:

```
./t python -m pytest tests/test_domain_py.py tests/test_domain_std.py -q
./t python -m pytest tests/test_util*.py -q
./t bash -c 'python -m pytest tests -k "domain or util" -q 2>&1 | tail -30'
```

- Domain tests: `tests/test_domain_{c,js,py,rst,std}.py`. There is no dedicated `test_domain_cpp.py` in this checkout.
- Related tests: `test_ext_math.py`, `test_intl.py`, `test_build_gettext.py`, `test_environment*.py`, `test_build_html.py`.
- Util tests: `tests/test_util*.py`; `test_util.py` covers the helpers in `util/__init__.py`.
- Many tests build the fixture projects under `tests/roots/test-*` through the `app` fixture (`tests/conftest.py`, `sphinx.testing`).
- Expect many warnings in the pytest summary.
