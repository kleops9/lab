# Spec: `pylint/config/` and `pylint/lint/`

These two packages turn command-line arguments and config files into a configured `PyLinter`. They then run the linter over files, serially or in parallel. `pylint.lint` holds the engine and the `Run` entry point. `pylint.config` holds the argparse-based option machinery.

## Overview of control flow

`pylint` → `pylint.run_pylint()` → `pylint.lint.Run(args)` (`lint/run.py`):

1. `--version` prints `full_version` and exits 0.
2. `_preprocess_options` (`config/utils.py`) pulls out `--init-hook`, `--rcfile`, `--output`, `--load-plugins`, `--verbose` and `--enable-all-extensions`.
   - It sets `Run._rcfile`, `_output`, `_plugins` and `verbose`.
   - A missing value, or a value given to a flag option, raises `ArgumentPreprocessingError`. `Run` prints the error to stderr and exits 32.
   - `--init-hook` is `exec`'d immediately.
3. If no rcfile was given, the first path from `config.find_default_config_files()` is used.
4. `PyLinter(_make_run_options(run), option_groups=..., pylintrc=...)` is built.
5. `load_default_plugins()` and `load_plugin_modules(self._plugins)` run. Then `disable("I")` and `enable("c-extension-no-member")`.
6. `_config_initialization` (`config/config_initialization.py`) runs; see below. It returns the leftover positional args, which are the files or modules to lint.
7. `jobs` is validated and adjusted.
   - A negative value prints an error and exits 32.
   - `0` means `_cpu_count()`, which is cgroup-aware and uses `sched_getaffinity`.
   - If `multiprocessing` is missing, it falls back to 1.
8. `linter.check(args)` and `linter.generate_reports()` run. With `--output`, the reporter writes to that file, and an `OSError` exits 32.
9. If `exit=True` (the default), `Run` calls `sys.exit()`:
   - `exit_zero` → 0.
   - `any_fail_on_issues()` → `msg_status or 1`.
   - A score below `fail_under` → `msg_status or 1`.
   - Otherwise → `msg_status`.
   - The `do_exit` argument is deprecated. It overrides `exit` and emits a `DeprecationWarning`.

`Run.LinterClass` can be overridden. `Run` is also exposed as `pylint.lint.Run`.

### `_config_initialization`

It is `(linter, args_list, reporter=None, config_file=None, verbose_mode=False) -> list[str]`. In order, it:

1. Sets the current module to the config file, so config-related messages attach to it.
2. Parses the config file with `_ConfigurationFileParser`. A missing file raises `OSError`; this prints the error and exits 32.
3. Runs `init-hook` from the file (`exec`) and loads `load-plugins` from the file.
4. Applies the file options with `linter._parse_configuration_file`. Unknown options are reported as the `unrecognized-option` message (line 0). They do not abort.
5. Re-applies the `reporter` argument, so the file cannot override it but the command line can.
6. Parses the command line with `_parse_command_line_configuration`. Leftover tokens that start with `-` are unknown options. These add the `unrecognized-option` message and **raise `_UnrecognizedOptionError`**.
7. Calls `load_plugin_configuration()`.
8. If no files remain, prints help and exits 32.
9. Calls `enable_fail_on_messages()` and `_parse_error_mode()`.

Precedence is defaults < config file < command line.

## `pylint/config/`

**Config file discovery and parsing**

- `find_default_config_files.py`: `find_default_config_files()` is a generator. It yields resolved paths in this order:
  1. `pylintrc`, `.pylintrc`, `pyproject.toml` and `setup.cfg` in the cwd. `pyproject.toml` counts only if it has `[tool.pylint]`. `setup.cfg` counts only if it has a `pylint.*` section.
  2. `pylintrc` or `.pylintrc` in each parent directory, walking up while `__init__.py` exists (only when the cwd is a package).
  3. `$PYLINTRC` if it is an existing file. Otherwise `~/.pylintrc` and `~/.config/pylintrc`; the home check is skipped when home is `~` or `/root`.
  4. `/etc/pylintrc`.
  - `find_pylintrc()` is deprecated.
- `config_file_parser.py`: `_ConfigurationFileParser.parse_config_file(path)` returns `(config_dict, ["--opt", "value", ...])`. It dispatches on the suffix: `.toml` reads `[tool.pylint]`, with sub-tables flattened and rich values stringified by `_parse_rich_type_value`; anything else is INI (`ConfigParser`, BOM-safe, inline `#`/`;` comments, newlines stripped). `None` returns `({}, [])`. Parse errors add the `config-parse-error` message and return empty results. A nonexistent path raises `OSError`. Env vars and `~` in the path are expanded.

**Argument model and manager**

- `arguments_manager.py`: `_ArgumentsManager` is the base class of `PyLinter`. It owns one `argparse.ArgumentParser`, the `config` namespace, argument groups and `_option_dicts`.
  - `_register_options_provider(provider)` converts each `(name, optdict)` into an `_Argument`, adds it to a section group, and reloads the defaults.
  - Other methods: `_parse_configuration_file`, `_parse_command_line_configuration` (defaults to `sys.argv[1:]`; uses `parse_known_args` and returns leftovers), `help()`, `_generate_config_file` (`--generate-rcfile`) and `set_option(optname, value)`.
  - Many legacy optparse-style methods remain, each emitting a `DeprecationWarning`.
  - An unknown argument class raises `UnrecognizedArgumentAction`.
- `arguments_provider.py`: `_ArgumentsProvider` is the base class of checkers. It has class attributes `name`, `options` and `option_groups_descs`. Its constructor registers itself with the manager. `UnsupportedAction` is deprecated.
- `argument.py`: `_Argument` and subclasses `_StoreArgument`, `_StoreTrueArgument`, `_ExtendArgument`, `_CallableArgument`, `_StoreOldNamesArgument` and `_StoreNewNamesArgument`. It also holds the `_TYPE_TRANSFORMERS` registry (`csv`, `yn`, `confidence`, `regexp`, `regexp_csv`, `regexp_paths_csv`, `py_version`, `non_empty_string`, …). Transformers raise `argparse.ArgumentTypeError` on bad input.
- `utils.py`: `_convert_option_to_argument(opt, optdict)` maps the legacy optdict format (`type`, `action`, `default`, `choices`, `kwargs`, `old_names`, `new_names`, `deprecated`, …) to `_Argument` objects. It also holds the preprocessing helpers above.
- `callback_actions.py`: argparse actions for the command-like options (`--help-msg`, `--list-msgs`, `--generate-rcfile`, `--errors-only`, `--disable`, `--enable`, `--output-format`, …). `_AccessRunObjectAction` and `_AccessLinterObjectAction` hold a reference to `Run` or the linter. Most callbacks `sys.exit(0)` after printing.
- `deprecation_actions.py`: `_OldNamesAction` and `_NewNamesAction` warn when a renamed option is used.
- `help_formatter.py`: `_HelpFormatter`. `exceptions.py`: `_UnrecognizedOptionError` (has `.options`), `UnrecognizedArgumentAction` and `ArgumentPreprocessingError`. `environment_variable.py`: the deprecated `PYLINTRC`.

**`config/__init__.py`**

- It computes `PYLINT_HOME` (`$PYLINTHOME` or the default), and prints a one-time-per-day note about an old `~/.pylint.d`.
- `load_results(base)` / `save_results(results, base)` pickle `LinterStats` as `<PYLINT_HOME>/<base>1.stats`. `load_results` returns `None` on any failure; `save_results` only prints on `OSError`.
- It re-exports the deprecated optparse API: `option.py`, `option_manager_mixin.py`, `options_provider_mixin.py`, `option_parser.py` and `configuration_mixin.py`. Do not build new code on these.

## `pylint/lint/`

- `pylinter.py`: `PyLinter(_ArgumentsManager, ReportsHandlerMixIn, BaseTokenChecker)`. It is the "master" checker, named `MAIN_CHECKER_NAME`. Constructor: `(options=(), reporter=None, option_groups=(), pylintrc=None)`. Its default reporter is `TextReporter`.
  - Plugins: `load_default_plugins`, `load_plugin_modules` (calls each module's `register(linter)`) and `load_plugin_configuration`.
  - Registration and reporters: `register_checker`, `_load_reporters` and `set_reporter`.
  - Message control: `enable`, `disable`, `disable_next`, `is_message_enabled`, `add_message` (also `add_ignored_message`), `enable_fail_on_messages` and `any_fail_on_issues`.
  - Checking: `initialize()`, `check(files_or_modules)`, `check_single_file_item`, `_check_files`, `_check_file`, `_astroid_module_checker`, `get_ast`, `generate_reports` and `should_analyze_file`.
  - `check()` calls `initialize()` first.
  - `check()` with a bare `str` works, with a `DeprecationWarning`.
  - `--recursive` expands directories through `_discover_files`.
  - `--from-stdin` needs exactly one filename, otherwise `InvalidArgsError`.
  - `jobs == 1` runs serially inside `fix_import_path`. Any other value goes to `check_parallel`.
  - An exception while checking one file does not stop the run. It becomes an `astroid-error` or `fatal` message, and a crash report file is written (`crash_file_path`, `lint/utils.prepare_crash_report`).
  - `msg_status` is a bitmask of the message categories emitted. It is the basis of the exit code.
  - `stats` is a `LinterStats`.
  - The linter must stay picklable, because it is serialised with `dill` for workers.
- `base_options.py`: `_make_linter_options(linter)` returns the option definitions: `ignore`, `ignore-patterns`, `ignore-paths`, `jobs`, `disable`/`enable`, `output-format`, `reports`, `fail-on`, `fail-under`, `recursive`, `py-version`, `from-stdin`, and more. `_make_run_options(run)` returns the command-style options (`--help-msg`, `--list-msgs`, `--generate-rcfile`, `--errors-only`, …).
- `expand_modules.py`: `expand_modules(files_or_modules, ignore_list, ignore_list_re, ignore_list_paths_re)` returns `(result, errors)`.
  - Each result dict has `path`, `name`, `isarg`, `basepath` and `basename`.
  - Names that match an ignore list are skipped. Package contents are expanded, and namespace packages are not emitted themselves.
  - Import failures go in `errors` as `{"key": "fatal", "mod", "ex"}`.
  - `get_python_path(filepath)` finds the first directory without `__init__.py`, walking up.
- `parallel.py`: `check_parallel(linter, jobs, files, arguments)` creates a `multiprocessing.Pool` whose initializer unpickles the linter with `dill`, swaps in a `CollectingReporter` and patches `sys.path`. Workers run `_worker_check_single_file` and return messages, stats, `msg_status` and checker map data. The parent replays the messages into its reporter, ORs `msg_status`, then `_merge_mapreduce_data` calls each checker's `reduce_map_data`. Checkers needing cross-file data use `get_map_data` and `reduce_map_data`.
- `utils.py`: `fix_import_path(args)` is a context manager that prepends each argument's python path to `sys.path`, de-duplicated, and restores it. Also `_patch_sys_path`, `prepare_crash_report` and `get_fatal_error_message`.
- `report_functions.py`: the report callbacks for RP0001, RP0002 and RP0003.
- `__init__.py` re-exports `Run`, `PyLinter`, `check_parallel`, `fix_import_path` and the report functions. Running `python -m pylint.lint` calls `Run`.

## Who calls this

- Inside: `checkers/base_checker.py` (via `_ArgumentsProvider`), `pylint/__init__.py` (`run_pylint`, `modify_sys_path`), `testutils/*` (`UnittestLinter`, `LintModuleTest`, `configuration_test`), `reporters/*`, `extensions/*`, `pyreverse/main.py` (`_ArgumentsManager`), `epylint.py` and `utils/*`.
- Outside: the `pylint` console script, and third-party code using `pylint.lint.Run`, `PyLinter`, `pylint.config.find_default_config_files` and the deprecated `Option` classes.

## Tests

Run from the repo root, through `./t` in this environment:

```
./t python -m pytest tests/config tests/lint -q
./t python -m pytest tests/test_check_parallel.py tests/test_self.py tests/test_pylint_runners.py -q
./t python -m pytest tests/config/test_find_default_config_files.py -q
```

- `tests/config/`: `test_argparse_config.py`, `test_deprecations.py`, `test_find_default_config_files.py`, `unittest_config.py` and `test_functional_config_loading.py`, which loads configs from `tests/config/functional/` and compares them with the expected output.
- `tests/lint/`: `unittest_lint.py`, `unittest_expand_modules.py`, `test_pylinter.py` and `test_utils.py`.
- `tests/test_self.py` is the end-to-end CLI test and checks exit codes. `tests/test_check_parallel.py` covers the parallel path.

Changing option definitions can affect the generated docs and the `--generate-rcfile` output. Run `tests/test_self.py` and `tests/config` after such changes.
