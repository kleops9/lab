# Spec: `sphinx/directives/`

Built-in reST directives. Each module has a `setup(app)` that registers directives with docutils (`directives.register_directive`) and returns `{'version': 'builtin', 'parallel_read_safe': True, 'parallel_write_safe': True}`. They are loaded as builtin extensions through `builtin_extensions` in `sphinx/application.py:82-85`. `sphinx/domains/python.py` also calls `app.setup_extension('sphinx.directives')`.

All directives subclass `SphinxDirective` (`sphinx/util/docutils.py`) unless noted. That gives them `self.env`, `self.config`, `set_source_info`, `add_name` and `get_source_info`.

## `__init__.py` — object descriptions, default role/domain

- `optional_int(argument)` is an option converter. `None` returns `None`. Otherwise it returns `int(argument)`. A negative value raises `ValueError`. Used by `code.py` and `patches.py` for `dedent` and `number-lines`.
- `ObjectDescription(SphinxDirective, Generic[ObjDescT])` is the base class for all domain object directives. It is subclassed by the py, c, cpp, js, rst and std domains and used by `sphinx/util/docfields.py` for typing.
  - It takes one required argument (`final_argument_whitespace=True`) and has content.
  - Options: `no-index`, `no-index-entry`, `no-contents-entry`, `no-typesetting`, and the legacy spellings `noindex`, `noindexentry`, `nocontentsentry`. Domains extend `option_spec`.
  - `doc_field_types` and `domain` are class attributes. `get_field_type_map()` builds a name→(Field, is_typed) map and caches it.
  - Hooks subclasses override:
    - `get_signatures()` splits the argument on newlines. It first joins backslash-newline continuations. If `strip_signature_backslash` is set, it strips `\x` escapes.
    - `handle_signature(sig, signode)` must return a name or raise `ValueError`. The base class always raises.
    - `add_target_and_index(name, sig, signode)`.
    - `before_content`, `transform_content`, `after_content`.
    - `_object_hierarchy_parts` and `_toc_entry_name`, used for ToC entries. They default to `()` and `''`.
  - `run()` splits `self.name` on the first `:` into `self.domain` and `self.objtype`. The domain is `''` if there is no colon.
  - `run()` builds an `addnodes.desc`. The node gets `domain`, `objtype`, `desctype`, the flag attributes (both new and legacy keys), and classes `[domain, objtype]`.
  - It also creates `self.indexnode`, an `addnodes.index(entries=[])`, and one `desc_signature` per signature.
    - If `handle_signature` raises `ValueError`, the signature node is cleared and holds a single `desc_name`. No target or index entry is added.
    - `_toc_parts` and `_toc_name` are always set on the signature node, in a `finally`. They are empty unless `toc_object_entries` is on.
    - A name is passed to `add_target_and_index` only the first time it is seen in the block, and only if `no-index` is not set. `self.names` records the names.
  - Content is parsed with `nested_parse_with_titles`. `env.temp_data['object']` is the first name during parsing and is reset to `None` afterwards.
  - The order is: `before_content`, parse, `transform_content`, `object-description-transform` event (args: domain, objtype, contentnode), `DocFieldTransformer.transform_all`, `after_content`.
  - Return value: `[indexnode, desc]`. With `no-typesetting` it returns `[indexnode, target(ids=all ids found in the node tree)]`, or just `[indexnode]` if no ids exist.
- `DefaultRole` (`default-role`) takes an optional argument. With no argument it unregisters the `''` role. With an unknown role it reports an error and leaves the existing role. Otherwise it registers the role as `''` and sets `env.temp_data['default_role']`.
- `DefaultDomain` (`default-domain`) sets `env.temp_data['default_domain']` to `env.domains.get(name.lower())`. This is `None` for an unknown domain, with no error.
- Its `setup` registers `describe` and `object` (both `ObjectDescription`), `default-role` and `default-domain`. It adds the `strip_signature_backslash` config value (default `False`, rebuild `'env'`) and the `object-description-transform` event.

## `other.py` — structural and misc directives

- `TocTree` (`toctree`) has options `maxdepth`, `name`, `caption`, `glob`, `hidden`, `includehidden`, `numbered`, `titlesonly` and `reversed`.
  - `numbered` uses `int_or_nothing`: an empty value means 999. The default is 0, and `maxdepth` defaults to -1.
  - It returns `[*messages, compound.toctree-wrapper]`. The wrapper holds an `addnodes.toctree` with `entries` (a list of `(title|None, ref)`) and `includefiles`. The wrapper is named via `add_name`.
  - Entry handling in `parse_content`:
    - Blank lines are skipped.
    - `Title <ref>` gives an explicit title.
    - A glob entry is expanded only when `glob` is set, the entry is not a URL, and it has no explicit title. It is sorted and resolved relative to the current doc. Generated docs (`StandardDomain._virtual_doc_names`) are excluded from globs. A glob that matches nothing logs a warning.
    - URLs and `self` are kept verbatim.
    - Source suffixes are stripped, and paths are made absolute with `docname_join`.
    - A missing doc logs a `toc` warning with subtype `excluded` or `not_readable`. It also calls `env.note_reread()` and the entry is dropped.
    - A duplicate entry logs a warning, but is still appended.
    - `reversed` reverses both lists.
  - The current doc is removed from the candidate docs.
- `Author` registers `sectionauthor`, `moduleauthor` and `codeauthor`. It outputs nothing unless `show_authors` is set. The label depends on `self.name`.
- `SeeAlso` is a docutils `BaseAdmonition` with `addnodes.seealso`.
- `TabularColumns` returns a `tabular_col_spec` node with `spec`.
- `Centered` returns an `addnodes.centered` node with inline-parsed text.
- `Acks` and `HList` parse their content into a node. If the content is not exactly one `bullet_list`, they log a warning and return `[]`.
  - `HList` option `columns` defaults to 2. Items are spread over `columns` `hlistcol`s, with earlier columns taking the remainder. `ncolumns` is stored as a string.
- `Only` (`only`) creates an `addnodes.only` node with `expr`. It parses its content with `match_titles=True`.
  - If the content has a section title that matches a surrounding title style, the node is appended to an ancestor section (raised). The directive then returns `[]`.
  - `memo.title_styles` and `memo.section_level` are always restored. Tag evaluation happens later, by `OnlyNodeTransform` in `sphinx/transforms/post_transforms/__init__.py`.
- `Include` extends docutils `Include`. For arguments other than `<...>` it resolves the path with `env.relfn2path`, so a leading `/` is relative to the source dir. It also calls `env.note_included`.
- It re-exports `VersionChange` (compatibility) and registers `Class` under `cssclass` and `rst-class`.

## `code.py` — highlighting and code blocks

- `Highlight` (`highlight`) takes a language, plus options `force` and `linenothreshold` (positive int, default `sys.maxsize`). It sets `env.temp_data['highlight_language']` and returns an `addnodes.highlightlang` node. The writers and `HighlightLanguageTransform` consume that node.
- `dedent_lines(lines, dedent, location)`: `dedent=None` uses `textwrap.dedent`. An int strips that many characters and logs a warning if non-whitespace is removed. A line that becomes empty keeps `\n`.
- `container_wrapper(directive, literal_node, caption)` nested-parses the caption into a `container.literal-block-wrapper` holding a `caption` and the literal. It raises `ValueError` if the caption fails to parse.
- `CodeBlock` registers `code-block` and `sourcecode`. It takes an optional language argument and has content.
  - Options: `force`, `linenos`, `dedent`, `lineno-start`, `emphasize-lines`, `caption`, `class`, `name`.
  - Language defaults to `env.temp_data['highlight_language']`, then `config.highlight_language`.
  - `linenos` is set by `linenos` or `lineno-start`.
  - `emphasize-lines` is turned into 1-based `highlight_args['hl_lines']`. Out-of-range numbers log a warning and are dropped. A bad spec returns a reporter warning node and no block.
  - `lineno-start` goes in `highlight_args['linenostart']`.
  - A bad caption returns a warning node.
- `LiteralIncludeReader(filename, options, config)` reads and filters a file.
  - `__init__` raises `ValueError` for conflicting option pairs (`INVALID_OPTIONS_PAIR`). It sets `lineno_start` (default 1) and the encoding (default `config.source_encoding`).
  - `read(location)` returns `(text, nlines)`. With `diff` it returns a unified diff against the `diff` file. Otherwise it applies the filters in this order: `pyobject`, `start-at`/`start-after`, `end-at`/`end-before`, `lines`, `dedent`, `prepend`, `append`.
  - Filters raise `ValueError` for: a missing pyobject or pattern, `lineno-match` combined with disjoint `lines`, and `lines` selecting nothing.
  - `end-before` on line 0 is ignored.
  - `lineno-match` adjusts `lineno_start`.
  - `read_file` raises `OSError` or `UnicodeError` with friendly messages. `tab-width` expands tabs.
  - `pyobject` uses `sphinx.pycode.ModuleAnalyzer`.
- `LiteralInclude` (`literalinclude`) takes a required path argument. Paths are resolved via `env.relfn2path`, and `diff` paths too. The file is registered with `env.note_dependency`.
  - It returns a `literal_block` with `source`, `force`, `linenos`, `highlight_args` (`hl_lines`, `linenostart`) and classes. `language` is set only if given, or `udiff` for `diff`.
  - `caption` with an empty value uses the filename.
  - Any exception becomes a reporter warning node, so there is no hard failure. If `file_insertion_enabled` is false it returns a warning "File insertion disabled".

## `patches.py` — overrides of docutils directives

- `Figure` pops `name` before calling docutils so that the name is applied to the figure node and not the image. If the docutils result has two nodes or starts with a system_message, it is returned unchanged. It copies the line number from the caption if the figure has none.
- `CSVTable` rewrites an absolute `:file:` path to be relative to the srcdir. If the path exists on disk it keeps it, and logs a deprecation-style warning.
- `Code` (`code`) is compatible with docutils `code`. It has an optional language and options `class`, `force`, `name` and `number-lines` (`optional_int`). It outputs a `literal_block` with `language` (the default as in `CodeBlock`), `linenos` and `highlight_args['linenostart']`.
- `MathDirective` (`math`) has options `label`, `name`, `class` and `nowrap`. The argument is optional and prepended to the content. It returns `[math_block]`, plus a `target` node when a label exists.
  - `add_target` assigns the label `<docname>:<n>` when `label == ''`, or when `math_number_all` is set and there is no label.
  - The equation is registered with `MathDomain.note_equation`. Its number is set from the domain, and the target id is `equation-<label>`.
- It registers `figure`, `meta` (docutils `Meta`), `csv-table`, `code` and `math`.

## Callers and dependencies

- Outside callers: the domain modules (`ObjectDescription`), `sphinx/util/docfields.py`, `sphinx/application.py` (loading), and `tests/test_directive_code.py` (`LiteralIncludeReader`).
- Consumers of the output nodes (`toctree`, `only`, `highlightlang`, `desc`) are the environment collectors, transforms, writers and builders.

## Tests

```
./t python -m pytest tests/test_directive_code.py tests/test_directive_object_description.py \
  tests/test_directive_only.py tests/test_directive_patch.py tests/test_directives_no_typesetting.py -q
```

Currently 89 pass, 7 skipped. Toctree, `only` and `include` behaviour is also covered by `tests/test_build_html.py` and `tests/test_environment_toctree.py`.
