# Spec: `sphinx/directives/`, `sphinx/environment/adapters/`, `sphinx/environment/collectors/`

Directives turn reST into doctree nodes. Collectors gather per-document data into `BuildEnvironment`. Adapters read that data back for builders.

## 1. `sphinx/directives/`

All directives subclass `SphinxDirective` (`sphinx.util.docutils`). Each module's `setup(app)` registers its directives with docutils and returns `{'version': 'builtin', 'parallel_read_safe': True, 'parallel_write_safe': True}`. `sphinx/application.py` (`builtin_extensions`) loads `sphinx.directives`, `.code`, `.other` and `.patches`.

### `__init__.py`
- `optional_int(arg)`: `None` -> `None`. Otherwise `int(arg)`, and a negative value raises `ValueError`. Also used by `code.py` and `patches.py`.
- `ObjectDescription` (`describe`, `object`) is the base of all domain object directives. The `sphinx/domains/{python,c,cpp,javascript,rst,std}.py` modules subclass it, and `util/docfields.py` references it.
  - Option: `noindex`. One required argument, with whitespace allowed.
  - Subclass hooks: `get_signatures`, `handle_signature(sig, signode) -> name`, `add_target_and_index`, `before_content`, `transform_content`, `after_content`. Class attribute: `doc_field_types`.
  - `run()` splits `self.name` on `:` into domain and objtype (domain is `''` when there is no colon). It returns `[index_node, desc_node]`. The `desc` node has `domain`, `objtype`, `desctype` (an alias), `noindex`, and classes.
  - If `handle_signature` raises `ValueError`, the raw signature becomes a `desc_name` and gets no index entry. `add_target_and_index` runs once per distinct name, and not with `noindex`.
  - `env.temp_data['object']` is the first name while the content is parsed. The content is parsed, then `transform_content`, then the `object-description-transform` event, then `DocFieldTransformer`.
- `DefaultRole` (`default-role`): no argument unregisters the `''` role. An unknown role returns an error message. Otherwise it registers the role and sets `temp_data['default_role']`.
- `DefaultDomain` (`default-domain`): sets `temp_data['default_domain']` to `env.domains.get(name.lower())`. An unknown name gives `None`, with no error.
- `setup` also adds config `strip_signature_backslash` (default `False`) and the event `object-description-transform`.

### `code.py`
- `Highlight` (`highlight`): sets `temp_data['highlight_language']` and returns `addnodes.highlightlang(lang, force, linenothreshold)`. `linenothreshold` defaults to `sys.maxsize`.
- `CodeBlock` (`code-block`, `sourcecode`): one optional language argument.
  - Options: `force`, `linenos`, `dedent`, `lineno-start`, `emphasize-lines`, `caption`, `class`, `name`.
  - The language falls back to `temp_data['highlight_language']`, then to `config.highlight_language`.
  - `emphasize-lines` goes through `parselinenos`. Out-of-range lines only warn, and a `ValueError` becomes a warning node. `hl_lines` are 1-based in `highlight_args`.
- `LiteralInclude` (`literalinclude`) does the directive work, and `LiteralIncludeReader` reads the file.
  - Options are those of `code-block` plus `language`, `encoding`, `tab-width`, `lines`, `start-at/after`, `end-at/before`, `prepend`, `append`, `pyobject`, `lineno-match`, `diff`.
  - It returns a warning node if `file_insertion_enabled` is false. It resolves the path with `env.relfn2path` and records it with `env.note_dependency`.
  - Any exception in `run()` becomes a warning node, so errors do not abort the build.
  - `diff` forces the language `udiff`. An empty `:caption:` uses the filename.
- `LiteralIncludeReader(filename, options, config).read(location) -> (text, nlines)`:
  - With `diff`, it returns the `unified_diff` of the two files. Otherwise it applies filters in this fixed order: `pyobject`, `start`, `end`, `lines`, `dedent`, `prepend`, `append`.
  - The encoding defaults to `config.source_encoding`. `INVALID_OPTIONS_PAIR` lists mutually exclusive options, and the constructor raises `ValueError` for them.
  - Filters raise `ValueError` for: a pattern not found, no lines selected, disjoint `lines` with `lineno-match`, or an unknown `pyobject` (found via `sphinx.pycode.ModuleAnalyzer`).
  - `end-before` ignores a match on the first line.
  - A missing file raises `OSError`, a wrong encoding `UnicodeError`.
- `dedent_lines(lines, dedent, location)`: `None` -> `textwrap.dedent`. An integer cuts that many characters and warns if non-whitespace is lost.
- `container_wrapper(directive, literal, caption)`: wraps the block in a `literal-block-wrapper` container with a `caption` node. It raises `ValueError` if the caption does not parse.

### `other.py`
- `TocTree` (`toctree`): options `maxdepth`, `name`, `caption`, `glob`, `hidden`, `includehidden`, `numbered` (`int_or_nothing`), `titlesonly`, `reversed`.
  - It returns a `compound.toctree-wrapper` holding an `addnodes.toctree` with `parent`, `entries` (`(title|None, ref)`), `includefiles`, `maxdepth` (default -1), `numbered` (default 0), and the other options as attributes.
  - `parse_content` handles glob patterns (sorted, each document matched once), `Title <ref>`, URLs and `self` (kept as they are), and document names (suffix stripped, made absolute).
  - Missing documents warn (type `toc`, subtype `not_readable` or `excluded`) and call `env.note_reread()`. A duplicate entry or an unmatched glob also warns; duplicates are kept.
  - `reversed` reverses `entries` and `includefiles`.
- `Author` (`sectionauthor`, `moduleauthor`, `codeauthor`): returns nothing unless `config.show_authors`.
- `SeeAlso`, `TabularColumns`, `Centered`: produce `seealso`, `tabular_col_spec` and `centered` nodes.
- `Acks` and `HList`: the content must be exactly one bullet list; otherwise they warn and return `[]`. `HList` `columns` defaults to 2, and the first `len % n` columns get one extra item.
- `Only` (`only`): returns an `addnodes.only` with `expr`. It parses with `match_titles=True` and moves sections up to the right ancestor. It restores `memo.title_styles` and `memo.section_level` in `finally`.
- `Include`: resolves the path with `relfn2path`, calls `env.note_included`, then runs docutils' include. `<name>` arguments pass through.
- `setup` also registers docutils' `Class` as `cssclass` and `rst-class`.

### `patches.py`
These override docutils directives.
- `Figure` (`figure`): moves `:name:` onto the figure node. `Meta` (`meta`): converts pending nodes to the picklable `addnodes.meta`.
- `CSVTable` (`csv-table`): an absolute `:file:` is taken as relative to `srcdir`. If that path exists on disk, it only warns and is used as it is.
- `RSTTable` and `ListTable`: deprecated and not registered.
- `Code` (`code`): the content is required. The language falls back as in `CodeBlock`. `number-lines` sets `linenos`, and a non-zero value is the start line.
- `MathDirective` (`math`): options `label`, `name`, `class`, `nowrap`. `add_target` auto-labels `"<docname>:<serial>"` when the label is `''`, or falsy with `math_number_all` on. With a label it registers the equation in `MathDomain`, sets `number`, and inserts a `target` with id `equation-<label>`.

## 2. `sphinx/environment/collectors/`

`EnvironmentCollector` (`__init__.py`) is the base class. `app.add_env_collector(cls)` instantiates it and calls `enable(app)`. `enable` connects these events: `doctree-read` -> `process_doc`, `env-merge-info` -> `merge_other`, `env-purge-doc` -> `clear_doc`, `env-get-updated` -> `get_updated_docs`, `env-get-outdated` -> `get_outdated_docs`. `disable` disconnects them.

- `clear_doc`, `merge_other` (copies data out of a parallel subprocess's environment) and `process_doc` must be implemented. The `get_*` hooks return `[]` by default.
- `application.py` loads the collectors in this order: dependencies, asset, metadata, title, toctree. Each module's `setup` registers its collectors.

- `dependencies.py` `DependenciesCollector`: `env.dependencies[doc]`, from docutils `record_dependencies`, as paths relative to `srcdir`.
- `asset.py` `ImageCollector`, `DownloadFileCollector`: `env.images`, `env.dlfiles`, `env.dependencies`.
- `metadata.py` `MetadataCollector`: `env.metadata[doc]`.
- `title.py` `TitleCollector`: `env.titles`, `env.longtitles`.
- `toctree.py` `TocTreeCollector`: `tocs`, `toc_num_entries`, `toctree_includes`, `glob_toctrees`, `numbered_toctrees`, `files_to_rebuild`, `toc_secnumbers`, `toc_fignumbers`.

Behaviour:
- **Images**: `process_doc` sets `node['candidates']`, a map of mimetype to path.
  - `data:` and `://` URIs use the key `'?'`. Any other plain URI uses `'*'`.
  - A URI ending in `.*` is globbed (language-specific files first), keyed by mimetype. The shortest filename wins.
  - `node['uri']` is rewritten relative to `srcdir`.
  - Unreadable files warn (`type='image'`, `subtype='not_readable'`) and are not registered, but still go into `dependencies`.
- **Downloads**: `download_reference` nodes get `refuri` for `://` targets, otherwise `filename` from `env.dlfiles`. Unreadable files warn (`type='download'`).
- **Metadata**: the docinfo is stored, then removed from the doctree. `tocdepth` becomes an `int`, or 0 on failure.
- **Titles**: a copy of the first section title, filtered by `SphinxContentsFilter`. It falls back to `doctree['title']`, then `'<no title>'`. `longtitles` prefers an explicit `title`.
- **TocTree**:
  - `process_doc` builds a nested `bullet_list` of `list_item > compact_paragraph > reference`. The first entry has an empty `anchorname`.
  - `only` nodes are preserved. `toctree` nodes are copied in and registered via `TocTree(env).note`. A document without sections gets an empty `bullet_list`, never `None`.
  - `get_updated_docs` returns the documents whose section or figure numbers changed, which need a re-read.
  - `assign_section_numbers` walks `numbered_toctrees` and fills `env.toc_secnumbers`. It warns on a document numbered twice. Entries beyond the numbered depth get `None`.
  - `assign_figure_numbers` runs only if `config.numfig`. It starts at `root_doc` and numbers captioned figures per type. The section prefix is cut to `numfig_secnum_depth`.

## 3. `sphinx/environment/adapters/`

- `asset.py`: `ImageAdapter(env).get_original_image_uri(name)` follows `env.original_image_uri` until there is no further mapping. Used by the builders (`builders/__init__.py`, `html`, `latex`, `texinfo`).
- `indexentries.py`: `IndexEntries(env).create_index(builder, group_entries=True)` returns `[(letter, [(entry, [targets, subitems, key])...])...]`. Used by `builders/html`.
  - It reads `IndexDomain.entries`. The types are `single`, `pair`, `triple`, `see` and `seealso`. An unknown type or a malformed value logs a warning with the docname as location. It does not raise.
  - Links use `builder.get_relative_uri('genindex', doc) + '#' + id`. A `NoUri` is skipped silently.
  - Main entries sort first, and symbols sort before letters. Grouping is by uppercase first letter, the entry's explicit `key`, or `Symbols`.
  - With `group_entries`, `f() (in module x)` entries merge under one `f()` heading.
- `toctree.py`: `TocTree(env)`.
  - `note(docname, toctreenode)` updates `glob_toctrees`, `numbered_toctrees`, `files_to_rebuild` and `toctree_includes`.
  - `resolve(docname, builder, toctree, prune=True, maxdepth=0, titles_only=False, collapse=False, includehidden=False)` returns a rendered `bullet_list` or `None`.
    - A hidden toctree gives `None` unless `includehidden` is set.
    - Excluded or missing documents warn. Refuris are made relative with `builder.get_relative_uri`. `only` nodes are filtered with `builder.tags`, and the tree is pruned.
  - `get_toctree_ancestors(docname)` follows `toctree_includes` and is cycle-safe.
  - `get_toc_for(docname, builder)` is the page-local toc, pruned by `tocdepth`. A missing document gives an empty paragraph.
  - `get_toctree_for(docname, builder, collapse, **kwargs)` is the global toctree from the `root_doc`. Defaults: `includehidden=True`, `maxdepth=0`. It returns `None` if there are no toctrees.
  - Callers: `BuildEnvironment.get_and_resolve_doctree` and `resolve_toctree` in `environment/__init__.py`, `builders/html`, `builders/singlehtml`, and `TocTreeCollector`.

## 4. Data flow

Directives produce nodes while reading. `doctree-read` then fires and collectors fill the environment. Builders use the adapters when writing.

## 5. Tests

Run from the repository root:

```
./t python -m pytest tests/test_directive_code.py tests/test_directive_only.py \
    tests/test_directive_other.py tests/test_directive_patch.py \
    tests/test_environment.py tests/test_environment_indexentries.py \
    tests/test_toctree.py -q
```

Related: `tests/test_build_html.py`.
