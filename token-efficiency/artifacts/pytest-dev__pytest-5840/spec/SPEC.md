# Spec: `src/_pytest/` and `src/_pytest/config/`

Pytest ~5.1 era (Python 3.5+). Everything is a pluggy plugin: a module of `pytest_*` hook functions (specs in `hookspec.py`). Subpackages `_code/`, `_io/`, `assertion/`, `mark/` are outside this spec, but are loaded by it. The public API is re-exported from `src/pytest.py`; `_pytest.*` is private.

## Startup flow

`pytest.main()` / `python -m pytest` / the `pytest` script → `config.main(args, plugins)` (`config/__init__.py`):
1. `_prepareconfig` → `get_config` builds a `PytestPluginManager` and `Config`, then imports each name in `default_plugins`. `essential_plugins` (mark, main, runner, fixtures, helpconfig) can never be disabled (`-p no:x` raises `UsageError`). Env var `PYTEST_ADDOPTS` is prepended to args. `PYTEST_PLUGINS` and `-p` load extra plugins; setuptools `pytest11` entry points are loaded unless `PYTEST_DISABLE_PLUGIN_AUTOLOAD` is set.
2. `config.hook.pytest_cmdline_parse` → `Config._preparse` (ini lookup, conftest loading, plugin loading) → `parse`.
3. `config.hook.pytest_cmdline_main(config)` → `main.pytest_cmdline_main` → `wrap_session(config, _main)`.
4. `_main`: `pytest_collection`, then `pytest_runtestloop` if not `--collect-only`.

Return value: an `ExitCode` (`main.py`): OK 0, TESTS_FAILED 1, INTERRUPTED 2, INTERNAL_ERROR 3, USAGE_ERROR 4, NO_TESTS_COLLECTED 5. `config.main` catches `ConftestImportFailure` and `UsageError` (prints the message, returns USAGE_ERROR). `wrap_session` maps `KeyboardInterrupt`/`exit.Exception` to INTERRUPTED and any other exception to INTERNAL_ERROR (calling `pytest_internalerror`). It always runs `pytest_sessionfinish` and `pytest_unconfigure`. The exit status is TESTS_FAILED if `session.testsfailed` is set, and NO_TESTS_COLLECTED if nothing was collected. `-x`/`--maxfail` raises `session.Failed`; collection errors raise `Interrupted` unless `--continue-on-collection-errors`.

## `config/`

- `__init__.py`:
  - `PytestPluginManager` (pluggy subclass) handles conftest discovery (`_getconftestmodules`, `_importconftest`, cached per directory, honours `--confcutdir`, `--noconftest`), `consider_*` (env, preparse, conftest `pytest_plugins`), `import_plugin` (registers assertion rewriting for plugin modules) and `-p no:` blocking. `pytest_plugins` in a non-top-level conftest is an error (`_fail_on_non_top_pytest_plugins`).
  - `Config`:
    - Attributes: `.pluginmanager`, `.option` (argparse Namespace), `.hook`, `.invocation_params` (args, plugins, dir), `.rootdir`, `.inifile`, `.cache`.
    - Methods: `getini(name)` (typed by registration: `string`, `pathlist`, `args`, `linelist`, `bool`; values come from the ini file or the registered default), `getoption(name, default=notset, skip=False)` (raises `ValueError` if unknown, `pytest.skip` when `skip=True`), `getvalue`, `getvalueorskip`, `addinivalue_line`, `issue_config_time_warning`, `notify_exception`, `fromdictargs`, and `_do_configure` / `_ensure_unconfigure`. `parse` handles `-o name=value` overrides, and `_checkversion` (`minversion`). `--strict-markers` (`--strict` is an alias) makes unregistered marks an error.
  - Helpers: `get_config`, `get_plugin_manager`, `filename_arg`, `directory_arg`, `create_terminal_writer`, `_strtobool`, `ConftestImportFailure`, `cmdline` (legacy `cmdline.main`).
- `argparsing.py`: `Parser` (`getgroup`, `addoption`, `addini(name, help, type=None, default=None)`, `parse`, `parse_known_args`, `parse_known_and_unknown_args`), `OptionGroup`, `Argument` (wraps optparse-style option with `names()`, `attrs()`), `MyOptionParser` (argparse subclass; unknown args → error `UsageError`; prefix-matching abbreviation handling), `DropShorterLongHelpFormatter`. Option destinations must be unique; a bad `type` for `addini` is an error.
- `findpaths.py`: `determine_setup(inifile, args, rootdir_cmd_arg, config)` returns `(rootdir, inifile, inicfg)`. Ini files are looked for in the common ancestor of the args and its parents, in this order: `pytest.ini` (may be empty, always matches), `tox.ini` (`[pytest]`), `setup.cfg` (`[tool:pytest]`; a `[pytest]` section there is an error). There is no `pyproject.toml` support. Without an ini file, it looks for `setup.py` upwards, else uses the common ancestor. `--rootdir` overrides this and must be an existing directory. Helpers: `getcfg`, `get_common_ancestor`, `get_dirs_from_args`.
- `exceptions.py`: `UsageError` (a `Exception`; causes exit code 4) and `PrintHelp`.

## Collection and running

- `main.py`: `ExitCode`, core options (`--maxfail`, `--rootdir`, `--collect-only`, `--ignore`, `--confcutdir`, `--keep-duplicates`…), `Session` (a `nodes.FSCollector`; `perform_collect(args, genitems)`, `_collectfile`, `_parsearg`; raises `UsageError` "file not found" for an unresolvable arg), `pytest_ignore_collect` (`--ignore`, `collect_ignore`, virtualenv skipping), `NoMatch`, `Failed`, `Interrupted`, `FSHookProxy`.
- `nodes.py`: `Node` (`name`, `parent`, `config`, `session`, `nodeid`, `keywords`, `own_markers`, `add_marker`, `iter_markers`, `listchain`, `addfinalizer`, `warn`, `repr_failure`), `Collector` (`collect()`, `CollectError`), `FSCollector`, `File`, `Item` (`runtest()`, `reportinfo()`, `location`). Node ids are `path::name[::name]`; nodes are built by direct constructor calls (no `from_parent` yet).
- `python.py`: Python collectors/items: `Module`, `Package`, `Class`, `Instance`, `Function`, `FunctionDefinition`, `PyCollector`, `PyobjMixin`; `pytest_pycollect_makeitem`, `pytest_generate_tests`/`Metafunc.parametrize` (ids, indirect, scopes), `pytest_pyfunc_call`, `pytest.fixture` hooks, `--fixtures`, `python_files`/`python_classes`/`python_functions` ini options, and `_idval` id generation.- `fixtures.py`: `FixtureManager` (`parsefactories`, `getfixtureinfo`, `getfixturedefs`; a parent-node-visible lookup), `FixtureDef` (`execute`, `finish`, caching by `cache_key`, scope ordering), `FixtureRequest` / `SubRequest` (`getfixturevalue`, `request.param`, `addfinalizer`, `node`), `FuncFixtureInfo`, `fixture()` decorator (`scope`, `params`, `autouse`, `ids`, `name`), `yield_fixture`, `pytestconfig`, scope helpers (`scopes`, `scopenum_function`). Direct calls of fixtures raise an error. Misuse yields `FixtureLookupError`.
- `runner.py`: `runtestprotocol(item, log, nextitem)` runs setup/call/teardown via `call_runtest_hook`, wrapped in `CallInfo.from_call` (`excinfo`, `when`, `result`, `start/stop`). `SetupState` (a stack that prepares and tears down collectors and finalizers in LIFO order). `pytest_runtest_makereport` → `TestReport.from_item_and_call`. Skips from setup are reported as `skipped`. `collect_one_node`, `show_test_item`, `--durations`.
- `reports.py`: `BaseReport`, `TestReport`, `CollectReport` (`outcome` in `passed|failed|skipped`, `longrepr`, `when`, `sections`, `duration`, `nodeid`, `location`), `pytest_report_to_serializable` / `_from_serializable` (xdist-compatible dict conversion), `getslaveinfoline`.
- `outcomes.py`: `skip`, `fail`, `xfail`, `exit`, `importorskip`, and exceptions `Skipped`, `Failed`, `Exit`, `XFailed`, and the `OutcomeException` base (deliberately a `BaseException`). `pytrace=False` hides the traceback; `allow_module_level` is needed to skip from module level.
- `skipping.py`: `skip`/`skipif`/`xfail` marks (`reason`, `run`, `raises`, `strict`, `condition` as string eval or bool), `--runxfail`, `xfail_strict` ini; it sets `rep.wasxfail`.
- `unittest.py` (`UnitTestCase`, `TestCaseFunction`), `nose.py` (setup compatibility), `python_api.py` (`approx`, `raises`, `RaisesContext`, `ApproxBase` types), `recwarn.py` (`WarningsRecorder`, `warns`, `recwarn`), `warnings.py` (`catch_warnings_for_item`; `-W`, `filterwarnings` ini), `warning_types.py` (`PytestWarning` family, `UnformattedWarning`), `deprecated.py` (deprecation constants).

## Plugins/Fixtures for the user

- `terminal.py`: `TerminalReporter` (output; `-v/-q`, `-r` summary chars, `--tb`, `--color`), `_get_line_with_reprcrash_message`; `pytest_report_teststatus` mapping (letter, word, markup).
- `capture.py`: `CaptureManager` (`-s`, `--capture=fd|sys|no`), `capfd`/`capsys`/`capfdbinary`/`capsysbinary` (`CaptureFixture`), `MultiCapture`, `FDCapture`, `SysCapture`. `logging.py`: `LogCaptureFixture` (`caplog`), `--log-*` options, `LoggingPlugin`. `monkeypatch.py`: `MonkeyPatch` (`setattr`, `delattr`, `setitem`, `delitem`, `setenv`, `syspath_prepend`, `chdir`, `undo`, `context`). `tmpdir.py`: `TempPathFactory`, `TempdirFactory`, `tmp_path`, `tmpdir`, basetemp `pytest-of-<user>/pytest-N` (or `--basetemp`). `pathlib.py`: `Path` utilities, `make_numbered_dir`, `import_path`, `ensure_deletable`, `rm_rf`, `fnmatch_ex`, `visit`. 
- `cacheprovider.py`: `Cache` (`get(key, default)`, `set`, `makedir`, `.pytest_cache`), `LFPlugin` (`--lf`, `--ff`, `--nf`), `cache_dir` ini; `--cache-show`, `--cache-clear`. `stepwise.py`: `--sw`. `debugging.py`: `--pdb`, `--trace`, `pytestPDB`, `set_trace`. `doctest.py`: `DoctestModule`, `DoctestTextfile`, `--doctest-*`. `junitxml.py`: `LogXML`, `--junitxml`, `record_property`, `record_xml_attribute`. `resultlog.py`: deprecated `--result-log`. `pastebin.py`: `--pastebin`. `faulthandler.py`, `freeze_support.py`, `setuponly.py`/`setupplan.py` (`--setup-only`, `--setup-plan`, `--setup-show`), `helpconfig.py` (`--version`, `--help`, `--trace-config`, `--debug`), `_argcomplete.py`, `compat.py` (`getfuncargnames`, `safe_getattr`, `is_generator`, `NOTSET`, `getimfunc`, `_PytestWrapper`), `_version.py` (generated).
- `pytester.py`: `Testdir`/`Pytester`-style `testdir` fixture (`makepyfile`, `makeconftest`, `runpytest`, `runpytest_inprocess`/`_subprocess`, `inline_run` → `HookRecorder`, `parseoutcomes`, `assert_outcomes`), `LineMatcher` (`fnmatch_lines`, `re_match_lines`), `RunResult`. Loaded only via `-p pytester` (a builtin but not default plugin).

## Callers

Inside: all modules call `config.hook.*`, `config.getini`/`getoption`, `nodes`, `outcomes`. `python.py`/`fixtures.py`/`runner.py` are tightly coupled (`Function` uses `FixtureRequest`; `SetupState` calls collectors). `terminal.py` consumes reports from `runner.py`. Outside: `src/pytest.py` (public API re-exports), `src/_pytest/assertion` and `mark` (hooks, `Config`, `nodes`), third-party plugins (xdist uses `reports` serialization), and the `testing/` suite.

## Invariants and edge cases

- Hook implementations named `pytest_*` are validated against `hookspec.py` on registration; unknown names raise. `firstresult` hooks stop at the first non-None result. Teardown runs even after a failed setup. Fixtures finalize in reverse order.
- A fresh `Config` and plugin manager are created per `main()` call. `Config.getoption` returns the default for unset options only if a default is passed.
- Unknown ini keys only produce a warning; unknown `-o` keys are ignored; unknown command-line options → `UsageError`.

## Running the tests

Tests live in `testing/` (`testpaths = testing`; `tox.ini` `addopts = -ra -p pytester --strict-markers`). Run from the repo root:

`./t python -m pytest testing/test_config.py testing/test_runner.py testing/test_main.py`

Other relevant files: `testing/test_collection.py`, `testing/python/` (fixtures, collect, metafunc, raises, approx), `testing/test_capture.py`, `testing/test_terminal.py`, `testing/logging/`, `testing/test_skipping.py`, `testing/test_pytester.py`. Use `-k` and `-x`. Full run: `./t python -m pytest testing -n auto` (needs xdist). Some tests need pexpect, and are skipped otherwise. Tox: `tox -e py37`.
