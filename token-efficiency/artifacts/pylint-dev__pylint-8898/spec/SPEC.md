# Spec: `pylint/config/` and `pylint/utils/`

Almost everything in `config/` is private (underscore-prefixed) and is used by `pylint/lint`. `utils/` is a grab-bag of helpers, with a public re-export surface in `pylint/utils/__init__.py`.

## `pylint/config/`

Wraps `argparse` and turns pylint "option dicts" into parser arguments.

| File | Purpose / main names |
|---|---|
| `argument.py` | `_Argument` and subclasses: `_StoreArgument`, `_StoreTrueArgument`, `_ExtendArgument`, `_StoreOldNamesArgument`, `_StoreNewNamesArgument`, `_CallableArgument`, `_DeprecationArgument`. Also the type transformers (`_csv_transformer`, `_yn_transformer`, `_regex_transformer`, `_regexp_csv_transfomer`, `_regexp_paths_csv_transfomer`, `_glob_paths_csv_transformer`, `_py_version_transformer`, `_path_transformer`, `_non_empty_string_transformer`, `_confidence_transformer`) and the `_TYPE_TRANSFORMERS` table (keyed by the optdict `"type"` string). |
| `arguments_manager.py` | `_ArgumentsManager`: owns the `argparse.ArgumentParser` (`_arg_parser`, `conflict_handler="resolve"`), the `config` Namespace, `_base_config`, `_option_dicts`, `_directory_namespaces` (per-directory configs). `PyLinter` inherits from it. |
| `arguments_provider.py` | `_ArgumentsProvider`: base of `BaseChecker`. Its `__init__` registers `self.options` with the manager. It has `_option_value`, `_options_by_section` and `_options_and_values`. |
| `utils.py` | `_convert_option_to_argument(opt, optdict)`: optdict → `_Argument`. It picks the class from `optdict["action"]` and raises `UnrecognizedArgumentAction` for unknown actions. Also `_parse_rich_type_value` (TOML values → str), `_preprocess_options`, and the `PREPROCESSABLE_OPTIONS` table. |
| `callback_actions.py` | argparse actions for options that act on the `Run` or the linter: `_DisableAction`/`_EnableAction` (via `_XableAction`), `_OutputFormatAction`, `_ErrorsOnlyModeAction`, the `--list-*` and `--help-msg` actions, `_GenerateRCFileAction`, `_GenerateConfigFileAction`, `_LongHelpAction`, `_AccessParserAction`, and others. Base classes are `_CallbackAction`, `_AccessRunObjectAction` and `_AccessLinterObjectAction`. |
| `deprecation_actions.py` | `_OldNamesAction`, `_NewNamesAction`. They emit warnings for deprecated option names and forward the value to the new name. |
| `config_file_parser.py` | `_RawConfParser` (`parse_ini_file`, `parse_toml_file`, `parse_config_file`) and `_ConfigurationFileParser`. Result type is `PylintConfigFileData = (dict[str,str], list[str])`: the raw key/values plus a flat `["--opt", "val", ...]` list. |
| `config_initialization.py` | `_config_initialization(linter, args_list, reporter=None, config_file=None, verbose_mode=False) -> list[str]`: the orchestrator. `_order_all_first` is a helper. |
| `find_default_config_files.py` | `find_default_config_files()` (public) yields candidate rc files in priority order. |
| `help_formatter.py` | `_HelpFormatter`, the argparse formatter with a custom long description. |
| `exceptions.py` | `UnrecognizedArgumentAction`, `_UnrecognizedOptionError(options)`, `ArgumentPreprocessingError`. |
| `_pylint_config/` | The `pylint-config` sub-command. `_handle_pylint_config_commands(linter)` returns an exit code; `_register_generate_config_options` adds the subparser. `generate_command.py` has `handle_generate_command` and the interactive questions (`utils.py`: `validate_yes_no`, `get_and_validate_format`, `get_and_validate_output_file`; retry on `InvalidUserInput` via `should_retry_after_invalid_input`). `help_message.py` renders the help. |

`pylint/config/__init__.py` exports only `find_default_config_files`. Everything else is imported by module path.

### Config flow (`_config_initialization`)

The caller is `Run.__init__` in `pylint/lint/run.py`. Before it runs, `Run` calls `_preprocess_options` on `sys.argv` to handle options that must act early (`--rcfile`, `--init-hook`, `--load-plugins`, `--output`, `-v`/`--verbose`, `--enable-all-extensions`).

1. `config_file` → `Path`. `linter.set_current_module` is set to the config path.
2. The config file is parsed. A missing file prints to stderr and does `sys.exit(32)`. A parse error (`configparser.Error` or `TOMLDecodeError`) adds a `config-parse-error` message and yields empty data.
3. `--enable=all`/`--disable=all` are moved first (`_order_all_first`).
4. `init-hook` is `exec`'d, then `load-plugins` is loaded.
5. File args go to `linter._parse_configuration_file`. Unknown `--opts` raise `_UnrecognizedOptionError`, which is deferred and emitted later as the `unrecognized-option` message. An argparse error becomes `sys.exit(32)`.
6. The reporter is re-set. Command-line args are then parsed (`parse_known_args`), so they override the file.
7. Leftover args beginning with `-` give `Unrecognized option found: ...` and exit 32. A lone `--` is dropped.
8. Unqualified `overgeneral-exceptions` values give a `UserWarning`. Then stashed messages are emitted, plugin configuration is loaded, `enable_fail_on_messages` and `_parse_error_mode` run, and `_directory_namespaces[cwd] = (config, {})`.
9. It returns the remaining inputs, each glob-expanded with `glob(arg, recursive=True) or [arg]`. Nonexistent paths are kept so a fatal import error can be reported later.

### Config file formats

- TOML: reads `[tool.pylint]`. Sub-tables are flattened, so the section name is ignored (`[tool.pylint.format] max-line-length` → `--max-line-length`). A missing section gives `{}, []`. Values go through `_parse_rich_type_value`: lists are comma-joined, dicts become `k:v` pairs, regex patterns become their pattern, and anything else is `str(value)` (a bool becomes `"True"`).
- INI: read with `utf_8_sig` and inline comments `#`/`;`. In `setup.cfg` and `tox.ini` only sections starting with `pylint` are used. In other files (`pylintrc`, `.pylintrc`) all sections are used.
- The file path gets `expandvars` and `expanduser`. The `.toml` suffix selects TOML; anything else is INI.

### `find_default_config_files` order

1. cwd: `pylintrc`, `.pylintrc`, `pyproject.toml` (only if it has `[tool.pylint]`), `setup.cfg` (only if it has a `pylint.*` section).
2. If cwd is a package: `RC_NAMES` in each parent directory while `__init__.py` is present.
3. The nearest `pyproject.toml` walking up (stops at `.git`/`.hg`/root), if it has pylint config.
4. `$PYLINTRC` if it exists, otherwise `~/.pylintrc` and `~/.config/pylintrc`. The home lookup is skipped if home is `~` or `/root`.
5. `/etc/pylintrc`.

All paths are resolved. `OSError`s are swallowed. The caller uses the first yielded file. Duplicates are possible.

### Manager invariants

- Registering a provider adds its options and then re-parses `[]` into the Namespace, so defaults are always loaded.
- Option names use `-` on the CLI and `_` as Namespace attributes.
- `_generate_config` skips deprecated options and `--help`, puts the `Main` section first, and sorts options.
- Each `_Argument` carries `section`/`group`, `default`, `help`, `hide_help` and `metavar`.
- Transformers raise `argparse.ArgumentTypeError`:
  - bad yes/no values;
  - an empty string for `non_empty_string`;
  - a bad regex;
  - a bad `py_version`.
- `_yn_transformer` is case-insensitive and accepts the `YES_VALUES`/`NO_VALUES` sets (e.g. y/yes/true, n/no/false). `_py_version_transformer` parses `"3.8"` into `(3, 8)`.
- Exit code 32 is the usage/config-error code.

## `pylint/utils/`

| File | Contents |
|---|---|
| `utils.py` | Text and option helpers. `normalize_text`, `diff_string`, `cmp`, `get_module_and_frameid`, `get_rst_title`/`get_rst_section`, `decoding_stream`, `tokenize_module`. `register_plugins(linter, directory)` imports every `.py` module or package in the directory and calls its `register(linter)`; import errors are printed to stderr and skipped. `_splitstrip` splits on `,` and drops empty items. `_unquote` strips one leading and one trailing quote. `_check_csv` passes lists through. `format_section` / `_ini_format` write rc-file sections. `IsortDriver` wraps isort 4/5 (`HAS_ISORT_5`) as `place_module`. |
| `ast_walker.py` | `ASTWalker(linter)`: `add_checker` collects `visit_*`/`leave_*` methods (only if one of their `checks_msgs` is enabled; `visit_default` is used for node types with no specific visit). `walk(node)` visits, recurses, then leaves. It counts `nbstatements`. On any exception it prints the node and traceback once, then re-raises. |
| `file_state.py` | `FileState(modname, msg_store, node=None, *, is_base_filestate=False)`: per-file message enable/disable state. `set_msg_status(msg, line, status, scope="package")` requires `line > 0`; `scope="line"` affects one line, otherwise the whole block. It also has `handle_ignored_message`, `iter_spurious_suppression_messages` (feeds `useless-suppression`) and `get_effective_max_line_number`. |
| `linterstats.py` | `LinterStats`: counts of by_module, by_msg, bad_names, code_type_count, dup lines, node_count, undocumented, and per-category message counts. Has `get_*`, `increase_*` and `reset_*` methods. `merge_stats(list)` combines stats from parallel jobs. TypedDicts: `BadNames`, `CodeTypeCount`, `DuplicatedLines`, `NodeCount`, `UndocumentedNodes`, `ModuleStats`. |
| `pragma_parser.py` | Parses `# pylint: disable=a,b` comments. `OPTION_PO` regex, `parse_pragma(str)` yields `PragmaRepresenter(action, messages)`. It raises `UnRecognizedOptionError` for an unknown keyword and `InvalidPragmaError` for a missing keyword or a missing `=`. Both derive from `PragmaParserError`. |
| `docs.py` | `print_full_documentation(linter, stream=sys.stdout, show_options=True)` renders the options and checkers as RST. |
| `__init__.py` | Re-exports the names above, including `HAS_ISORT_5`, `_splitstrip`, `_unquote` and `_check_csv`. |

## Who uses them

- `pylint/lint/run.py`: `_preprocess_options`, `_config_initialization`, `_pylint_config`, `ArgumentPreprocessingError`.
- `pylint/lint/pylinter.py`: `_ArgumentsManager` (base class), `ASTWalker`, `FileState`, `LinterStats`, `utils`. It also uses `_directory_namespaces` for per-directory config.
- `lint/base_options.py`: callback actions.
- `lint/message_state_handler.py`: `pragma_parser`.
- `lint/parallel.py`: `merge_stats`.
- `checkers/base_checker.py`: `_ArgumentsProvider`, `get_rst_*`.
- `checkers/format.py`: `pragma_parser`.
- `checkers/imports.py`: `IsortDriver`.
- `pyreverse/main.py`: manager and provider.
- `testutils/lint_module_test.py`: `_config_initialization`.
- `reporters` and `checkers/__init__.py`: `LinterStats`, `diff_string`, `register_plugins`.
- `extensions/__init__.py`: `register_plugins`.

## Tests

```
./t python -m pytest tests/config tests/utils -q
./t python -m pytest tests/config/test_find_default_config_files.py -q
./t python -m pytest tests/config/pylint_config -q
```

- `tests/config/` holds argparse config, per-directory config, default-file discovery and the `pylint_config` sub-command tests. `functional/` holds data-driven cases for ini, setup_cfg, toml and tox, run by `test_functional_config_loading.py`.
- `tests/utils/` holds `unittest_utils.py` and `unittest_ast_walker.py`.
- `tests/test_self.py`, `tests/lint/` and `tests/test_pragma_parser.py` also exercise this code.
