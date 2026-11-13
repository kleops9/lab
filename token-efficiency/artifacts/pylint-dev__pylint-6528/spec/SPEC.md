# Specification: `pylint/lint/`

This package is pylint's orchestration layer. It parses the command line, builds the `PyLinter`, expands files and modules, runs the checkers (serially or in parallel), produces reports, and computes the exit code.

`pylint/lint/__init__.py` re-exports `PyLinter`, `Run`, `check_parallel`, the three `report_*_stats` functions, `load_results`, `save_results`, `fix_import_path`, `_patch_sys_path` and `ArgumentPreprocessingError`. `python -m pylint.lint` calls `Run(sys.argv[1:])`.

## Modules

### `run.py`
- `Run(args, reporter=None, exit=True, do_exit=UNUSED_PARAM_SENTINEL)` is the CLI entry point. All the work happens in `__init__`. `do_exit` is deprecated: it emits `DeprecationWarning` and overrides `exit`.
- Steps, in order:
  1. `--version` prints the version and exits 0.
  2. `_preprocess_options` (`pylint/config/utils.py`) handles `--rcfile`, `--output`, `--load-plugins` and `--verbose`. An `ArgumentPreprocessingError` prints to stderr and exits 32.
  3. It finds the rcfile with `config.find_default_config_files`.
  4. It builds `LinterClass(_make_run_options(self), ...)`. `LinterClass` defaults to `PyLinter` and can be overridden in a subclass.
  5. It loads the default and `--load-plugins` plugins.
  6. It calls `linter.disable("I")` and `linter.enable("c-extension-no-member")`.
  7. `_config_initialization` (`pylint/config/config_initialization.py`) returns the positional args.
  8. It validates jobs.
  9. It runs `linter.check(args)` then `linter.generate_reports()`, which gives `score_value`. With `--output`, the reporter writes to that file, and an `OSError` on opening it exits 32.
  10. If `exit` is true, it calls `sys.exit` (see Exit code below).
- `_query_cpu()` and `_cpu_count()` combine the cgroup v1 CPU quota/shares with `sched_getaffinity` and take the smaller value.
- `multiprocessing` is imported in a guard; it is `None` if unavailable.

### `pylinter.py`
`PyLinter(_ArgumentsManager, _MessageStateHandler, ReportsHandlerMixIn, BaseChecker)` is the central object. It is also the main checker (`MAIN_CHECKER_NAME`, `MSGS`), registers itself, and provides reports RP0001 to RP0003.

Constructor: `PyLinter(options=(), reporter=None, option_groups=(), pylintrc=None)`. The default reporter is `TextReporter`.

State: `msgs_store`, `msg_status`, `stats` (`LinterStats`), `file_state`, `current_name`, `current_file`, `fail_on_symbols`, `_ignore_file`.

Methods by group:
- **Plugins and checkers**: `load_default_plugins`, `load_plugin_modules`, `load_plugin_configuration`, `register_checker`, `get_checkers`, `get_checker_names`, `report_order`.
  - `prepare_checkers` returns the checkers that have at least one enabled message, with the main checker first.
- **Reporters**: `set_reporter`, `register_reporter`, `_load_reporters`, `disable_reporters`. Several reporters can be combined through `MultiReporter`, and `module.Class` names are accepted.
- **Checking**:
  - `check(files_or_modules)` is the main entry point.
  - `initialize()` disables messages whose `may_be_emitted()` is false.
  - `_discover_files` handles `--recursive`.
  - `_expand_files` and `_iterate_file_descrs` call `expand_modules`, turn its errors into messages, filter with `should_analyze_file`, and yield `FileItem(name, filepath, basename)`.
  - `_check_files` and `_check_file` set the current module, call `get_ast`, run the checker callback, then emit spurious-suppression messages from `file_state`.
  - `check_single_file_item(FileItem)` checks one file. Workers use it, and `initialize()` must already have been called.
  - `_astroid_module_checker()` is a context manager. It builds an `ASTWalker`, calls `open()` on all checkers and yields a callable. On exit it records `stats.statement` and calls `close()` in reverse order.
  - `_check_astroid_module` tokenizes, processes pragmas, runs the raw and token checkers, then walks the AST. It returns `True` if checked, `False` if the file was skipped (`# pylint: skip-file`), and `None` on a tokenize error (`syntax-error`). A non-pure-Python module emits `raw-checker-failed`.
  - `get_ast(filepath, modname, data=None)` builds the AST from the file or from `data`. A syntax error emits `syntax-error` and any other astroid building error emits `parse-error`; both return `None`. Any other exception is re-raised as `AstroidBuildingError`.
  - `set_current_module(modname, filepath=None)` does nothing if both are empty. Otherwise it sets `current_name` and `current_file` and calls `stats.init_single_module`.
- **Output**:
  - `open()` resets `stats` and configures astroid's `MANAGER` and `_ignore_paths`.
  - `generate_reports()` flushes messages and calls `reporter.on_close`. It makes reports if `--reports` is set and saves stats if `--persistent` is set. It returns the score, or `None` if there is none.
  - `_report_evaluation` evaluates `config.evaluation` and returns `None` if `stats.statement == 0`.
- **Messages**: `add_message(msgid, line, node, args, confidence, col_offset, end_lineno, end_col_offset)` goes through `_add_one_message`. That function checks whether the message is enabled, applies `--confidence`, updates `msg_status` and `stats`, and sends it to the reporter. `add_ignored_message` records suppressed messages.
- **Failure options**: `enable_fail_on_messages` and `any_fail_on_issues`.

Behaviours of `check()`:
- `--from-stdin` needs exactly one filename, otherwise it raises `InvalidArgsError`. The source is read from stdin.
- `jobs == 1` runs `_check_files` inside `fix_import_path`. Any other value calls `check_parallel`.
- A bare string argument works but emits `DeprecationWarning`.
- `_check_files` catches any exception raised for a file. `prepare_crash_report` writes an issue template, and the file is reported as `astroid-error` (for `AstroidError`) or `fatal`. Checking then continues with the next file.

### `message_state_handler.py`
`_MessageStateHandler` is a mixin of `PyLinter` that owns message enable/disable state.
- Public: `enable`, `disable`, `disable_next`, `disable_noerror_messages`, `is_message_enabled(msg_descr, line=None, confidence=None)`, `list_messages_enabled`, `process_tokens` (parses `# pylint:` pragmas).
- State is held at three scopes: global config, module (`file_state`) and per-line. Names can be message ids, symbols, categories, checker names or `all`.
- Unknown names produce `unknown-option-value` (or `bad-option-value`). Use of ids instead of symbols is recorded for `use-symbolic-message-instead`.

### `base_options.py`
- `_make_linter_options(linter)` returns the linter's own options, such as `ignore`, `ignore-patterns`, `ignore-paths`, `persistent`, `jobs`, `recursive`, `from-stdin`, `fail-under`, `fail-on`, `exit-zero`, `evaluation`, `reports`, `enable` and `disable`.
- `_make_run_options(run)` returns the CLI-only options (`rcfile`, `output`, `help-msg`, `list-msgs`, `generate-rcfile`, `errors-only`, `verbose`, `enable-all-extensions`). Several have callbacks that act on the `Run` object.
- Changing a name or default here changes the CLI and the rcfile format.

### `expand_modules.py`
- `expand_modules(files_or_modules, ignore_list, ignore_list_re, ignore_list_paths_re)` returns `(result, errors)`.
  - `result` is a list of dicts with the keys `path`, `name`, `isarg`, `basepath` and `basename`.
  - `errors` is a list of dicts with `key`, `mod` and `ex`.
  - Ignores match the argument basename (literals and regexes) and the full path (paths regex).
  - An existing path gets its module name through astroid, falling back to the file stem. A directory maps to its `__init__.py`.
  - A name that is not on disk is treated as a module name. An `ImportError` or `SyntaxError` becomes a `fatal` error and that item is skipped.
  - Packages, namespace packages and directories are expanded into submodules with `isarg=False`. Namespace packages are not themselves listed.
- `get_python_path(filepath)` walks up while `__init__.py` exists and returns the directory above the package root. For a plain directory it returns that directory, and it falls back to `os.getcwd()` at the filesystem root.

### `parallel.py`
- `check_parallel(linter, jobs, files, arguments=None)` uses a `multiprocessing.Pool`.
  - The linter is pickled with **dill**, so attributes must be dill-picklable. Each worker swaps in a `CollectingReporter`.
  - Files are dispatched with `imap_unordered`, so result order is not deterministic.
  - The parent replays the messages into its reporter, ORs the `msg_status` values, and merges stats with `merge_stats`.
- `_worker_initialize` loads the linter, sets the reporter, calls `open()` and patches `sys.path`.
- `_worker_check_single_file` returns `(process id, module, path, base name, messages, stats, msg_status, mapreduce data)`. It raises `Exception` if the worker is not initialised.
- `_merge_mapreduce_data` handles checkers that implement `get_map_data` and `reduce_map_data(linter, data)`. The similarity checker depends on this.

### `caching.py`
- `load_results(base, pylint_home=PYLINT_HOME)` returns a `LinterStats` or `None`. It returns `None` if the file is missing or unreadable. A pickle that is not a `LinterStats` gives a `UserWarning` and `None`.
- `save_results(results, base, pylint_home=PYLINT_HOME)` pickles the stats. Failures go to stderr and are not raised.
  - Gotcha: it calls `_get_pdata_path(base, 1)` without `pylint_home`, so it always writes under the default `PYLINT_HOME`.
- `_get_pdata_path` names the file `<base parts joined by _>_1.stats`, replacing `:`, `/` and `\`.

### `report_functions.py`
The report callbacks `report_total_messages_stats`, `report_messages_stats` and `report_messages_by_module_stats` take `(sect, stats, old_stats)`. The by-module report raises `EmptyReportError` when there is nothing to show.

### `utils.py`
- `prepare_crash_report(ex, filepath, crash_file_path)` expands the strftime template under `PYLINT_HOME` and appends the issue template to that file. If it cannot write, it prints the template instead.
- `get_fatal_error_message(filepath, template_path)`.
- `_patch_sys_path(args)` prepends one `get_python_path` entry per argument without duplicates and returns the original `sys.path`.
- `fix_import_path(args)` is a context manager around it. It restores `sys.path` on exit, even if an exception is raised.

## Callers
- **Outside the package**:
  - `pylint/__init__.py` (`run_pylint`) and `epylint` call `Run`.
  - `pylint/config/*` use `PyLinter` and `Run` for option handling and callbacks.
  - Every checker and extension takes a `PyLinter` in `register(linter)`.
  - `pylint.testutils` and the tests drive `PyLinter` directly.
- **Inside the package**:
  - `Run` calls `PyLinter`.
  - `PyLinter` calls `expand_modules`, `check_parallel`, `fix_import_path`, `load_results`, `save_results` and `prepare_crash_report`.
  - `PyLinter` gets its options from `base_options`.
  - `parallel` calls `_patch_sys_path`.

## Behaviour callers rely on

### Exit code
This applies when `Run(exit=True)`:
1. `--exit-zero` gives 0.
2. If a `--fail-on` message was emitted, the code is `msg_status or 1`.
3. Otherwise, if a score exists, the code is 0 when `score >= fail_under`, else `msg_status or 1`.
4. Otherwise the code is `msg_status`.

`msg_status` is a bitmask: fatal 1, error 2, warning 4, refactor 8, convention 16. Usage errors exit with 32.

### Edge cases
- **Jobs**: a negative `--jobs` value exits 32. `0` means auto (`_cpu_count()`). If `multiprocessing` is missing, it falls back to 1 job with a message on stderr.
- **Persistence**: stats are keyed by the base name of the last file checked.
- **Deprecated**: `check_single_file`, a non-sequence argument to `check`, and a `None` module name all emit `DeprecationWarning`.

## Tests
```
./t python -m pytest tests/lint tests/test_check_parallel.py -q
```
- `tests/lint/` contains `unittest_lint.py`, `unittest_expand_modules.py`, `test_pylinter.py`, `test_caching.py` and `test_utils.py`.
- `tests/test_check_parallel.py` covers the parallel runner.
- `tests/test_pylint_runners.py` covers the runner entry points.
