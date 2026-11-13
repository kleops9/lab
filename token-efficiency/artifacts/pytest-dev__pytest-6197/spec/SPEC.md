# Specification: `src/_pytest/` (pytest ~5.2.x)

`src/pytest.py` is the public facade: it re-exports names from `_pytest.*` (`main`, `fixture`, `mark`, `raises`, `skip`, `Item`, `Session`, etc.). `src/_pytest/` holds the implementation. Everything is built on **pluggy**: almost every module is a plugin exposing `pytest_*` hook implementations. Hook specs live in `hookspec.py`.

## Entry and control flow

1. `config/__init__.py:main(args, plugins)` returns an exit code (never raises for usage or conftest errors). It calls `_prepareconfig`, then `config.hook.pytest_cmdline_main`, then `config._ensure_unconfigure()`.
   - A `ConftestImportFailure` prints the error and returns `4`.
   - A `UsageError` prints `ERROR: ...` and returns `ExitCode.USAGE_ERROR`.
2. `_prepareconfig` calls `get_config`, which builds a `PytestPluginManager` and imports every name in `default_plugins`. `essential_plugins` (`mark`, `main`, `runner`, `fixtures`, `helpconfig`) cannot be blocked with `-p no:x`; trying raises `UsageError`. Blocking `cacheprovider` also blocks `stepwise`.
3. `main.py:pytest_cmdline_main` calls `wrap_session(config, _main)`. `wrap_session` runs `pytest_sessionstart`, then the work, then `pytest_sessionfinish`. `_main` runs `pytest_collection` and then `pytest_runtestloop`.
4. `pytest_runtestloop` calls `pytest_runtest_protocol(item, nextitem)` for each item. It stops early on `session.shouldfail` or `shouldstop`.
5. `runner.py:runtestprotocol` runs setup, call and teardown. For each phase, `call_and_report` runs `call_runtest_hook`, which wraps the call in a `CallInfo`. `pytest_runtest_makereport` then builds a `TestReport`, and `pytest_runtest_logreport` is fired.

Callers from outside: the `pytest` and `py.test` console scripts, `python -m pytest` (`src/pytest.py`), and plugins (`pytest_*` hooks, `pytester`). `_pytest/_version.py` is generated.

### Exit codes (`main.ExitCode`, IntEnum)
- `OK=0`
- `TESTS_FAILED=1`
- `INTERRUPTED=2`
- `INTERNAL_ERROR=3`
- `USAGE_ERROR=4`
- `NO_TESTS_COLLECTED=5`

`wrap_session` maps `Failed` to 1 and `Interrupted` or `KeyboardInterrupt` to 2. Other exceptions become 3, with the traceback written to stderr. `main()` returns a plain int `4` for a conftest import failure.

## Modules

### Configuration (`config/`)
- `config/__init__.py`
  - `Config`: holds `option`, `pluginmanager`, `hook`, `invocation_params`, `rootdir` and `inifile`.
    - `getini(name)` returns the value converted by the ini type declared with `addini`.
    - `getoption(name, default, skip=False)` raises `ValueError` for an unknown option unless a default is given. With `skip=True` it skips the test instead.
    - `getvalue` is a deprecated alias.
    - `addinivalue_line` appends a line to a linelist ini value.
    - `_preparse` and `parse` handle `-c`, `-p`, `PYTEST_ADDOPTS`, conftest loading and `addopts` from the ini file.
  - `PytestPluginManager`: `consider_*` methods, `import_plugin`, `_importconftest` (conftests are cached per directory), and registration of assertion-rewrite hooks.
    - `pytest_plugins` is only allowed in top-level conftests.
  - `get_config`, `get_plugin_manager`, `create_terminal_writer`, `Notset`.
- `config/argparsing.py`: `Parser`, `OptionGroup`, `MyOptionParser` (wraps argparse; error messages become `UsageError`), and `Argument`. `addini(name, help, type, default)` accepts `type` in `pathlist`, `args`, `linelist`, `bool` or `None`.
- `config/findpaths.py`: `getcfg` and `determine_setup` find `pytest.ini`, `pyproject.toml`, `tox.ini` or `setup.cfg` and compute `rootdir` and `inifile` from the args.
  - Lookup order: `pytest.ini`, `pyproject.toml`, `tox.ini`, then `setup.cfg`.
  - `tox.ini` and `setup.cfg` only count if they contain a pytest section.
- `config/exceptions.py`: `UsageError`.

### Collection and nodes
- `main.py`: `Session` (the root `FSCollector`). It resolves command-line args (`path::name` node ids), applies `norecursedirs`, `--ignore` and `--deselect`, and honours `--maxfail` (`shouldfail`) and `--collect-only`.
  - Also holds `pytest_addoption`, `FSHookProxy`, `NoMatch`, `Interrupted` and `Failed`.
  - `_bestrelpath_cache` caches relative paths.
- `nodes.py`: `Node` (name, parent, `nodeid`, `keywords`, `own_markers`, `add_marker`, `iter_markers`, `listchain`, `warn`, `addfinalizer`), `Collector` (`collect`, `repr_failure`), `FSCollector`, `File` and `Item` (`runtest`, `reportinfo`).
  - Node ids are `relpath::Class::func[param]`.
  - `ischildnode` compares node ids.
- `python.py`: `Module`, `Package`, `Class`, `Instance`, `Function`, `FunctionDefinition` and `Metafunc`.
  - `Metafunc.parametrize` validates its arguments and calls `idmaker` to make ids.
  - Collection is driven by the ini options `python_files`, `python_classes` and `python_functions`.
  - Classes with `__init__` or `__new__` are skipped with a warning.
  - Also holds `pytest_pyfunc_call`, `--fixtures` and `--fixtures-per-test`.
- `python_api.py`: `approx` (`ApproxBase` subclasses for scalars, sequences, mappings and numpy), `raises` (a context manager and callable form returning `ExceptionInfo`; fails with "DID NOT RAISE"), and `_pytest.python_api.RaisesContext`.
- `fixtures.py`: `fixture` decorator and `FixtureFunctionMarker`, `FixtureDef`, `FixtureRequest`, `SubRequest`, `FixtureManager` (`parsefactories`, `getfixtureclosure`, `getfixturedefs`) and `FuncFixtureInfo`.
  - Scopes: `function`, `class`, `module`, `package`, `session`.
  - A fixture may not depend on a narrower scope (`ScopeMismatch`).
  - Calling a fixture function directly raises.
  - `reorder_items` groups items to minimise setup of parametrized higher-scope fixtures.
  - `FixtureLookupError` reports the available fixtures.
- `mark/`: `__init__.py` (`-k` and `-m` selection, `MarkMatcher`, `pytest_collection_modifyitems`), `structures.py` (`Mark`, `MarkDecorator`, `MarkGenerator` as `pytest.mark`, `ParameterSet`, `get_unpacked_marks`), `evaluate.py` (`MarkEvaluator`, used by skipif and xfail) and `legacy.py` (keyword and mark expression matching).
  - `--strict-markers` makes unregistered markers an error.
- `runner.py`: `runtestprotocol`, `CallInfo` (`.when`, `.excinfo`, `.result`, `.start/.stop`), `SetupState` (a stack of nodes with finalizers; `prepare` and `teardown_exact`), `pytest_make_collect_report`, `collect_one_node` and the `--durations` summary.
- `reports.py`: `BaseReport`, `TestReport`, `CollectReport`, and serialization via `_to_json` and `_from_json` (used by xdist).
- `outcomes.py`: `skip`, `fail`, `xfail`, `exit` and `importorskip`, plus the exceptions `Skipped`, `Failed`, `Exit` and `XFailed`. The exception classes derive from `OutcomeException`, which derives from `BaseException`. `pytrace=False` hides the traceback.

### Built-in behaviour plugins
- `skipping.py`: the `skip`, `skipif` and `xfail` marks and `--runxfail`. With `xfail_strict`, an unexpected pass is a failure.
- `unittest.py`: `UnitTestCase` and `TestCaseFunction` (stdlib `unittest` support). `nose.py` adds nose-style setup.
- `doctest.py`: `DoctestItem`, `DoctestModule` and `DoctestTextfile`, enabled by `--doctest-modules` and `--doctest-glob`.
- `capture.py`: `CaptureManager`, `capsys`, `capfd`, `capsysbinary` and `capfdbinary`, and `--capture=fd|sys|no`. The default is `fd`.
- `logging.py`: `caplog` (`LogCaptureFixture`), `LoggingPlugin` and the `log_*` options.
- `warnings.py` and `recwarn.py`: `catch_warnings_for_item` (applies `filterwarnings`), and `WarningsRecorder`, `recwarn`, `pytest.warns` and `deprecated_call`. `warning_types.py` defines `PytestWarning` and its subclasses. `deprecated.py` holds deprecation messages.
- `monkeypatch.py`: `MonkeyPatch` (`setattr`, `delattr`, `setitem`, `setenv`, `syspath_prepend`, `chdir`, `undo`, `context`).
- `tmpdir.py`: `TempPathFactory`, `tmp_path_factory`, `tmp_path` and `tmpdir`. The base is `<system temp>/pytest-of-<user>/`, and only the last 3 base dirs are kept (`pathlib.py: make_numbered_dir_with_cleanup`).
- `cacheprovider.py`: `Cache` (`config.cache`, stored in `.pytest_cache`), `LFPlugin` (`--lf`, `--ff`) and `NFPlugin` (`--nf`). `stepwise.py` provides `--sw`.
- `assertion/`: `__init__.py` (`--assert=plain|rewrite`, which installs the import hook), `rewrite.py` (`AssertionRewritingHook` and the AST rewriter for `assert` statements in test modules, conftests and registered modules, via `pytest.register_assert_rewrite`), `util.py` (`assertrepr_compare` diffs) and `truncate.py`.
- `terminal.py`: `TerminalReporter`, and `-v`, `-q`, `-r`, `--tb`, `--no-header` and `--color`. It pulls its output from `pytest_report_teststatus`. `junitxml.py`, `resultlog.py`, `pastebin.py`, `debugging.py` (`--pdb`, `--trace`, `breakpoint()` support), `faulthandler.py`, `setuponly.py` and `setupplan.py` (`--setup-only`, `--setup-plan`, `--setup-show`), `helpconfig.py` (`--help`, `--version`, `-p`) and `freeze_support.py` are the other reporters and tools.
- `pytester.py`: the `testdir` and `pytester` fixtures (`Testdir.runpytest`, `runpytest_inprocess`, `runpytest_subprocess`, `makepyfile`, `inline_run`, `RunResult.assert_outcomes`, `LineMatcher`). Loaded explicitly with `-p pytester`; it is in `builtin_plugins` but not `default_plugins`.
- Support: `_code/` (`ExceptionInfo`, `Traceback`, `Source`, and the traceback formatters `FormattedExcinfo`, `ReprExceptionInfo`, `TerminalRepr`), `_io/saferepr.py` (`saferepr`, which never raises and truncates), `compat.py` (`getfuncargnames`, `safe_getattr`, `NOTSET`), `pathlib.py` (`Path` helpers, `fnmatch_ex`, `visit`), `_argcomplete.py` and `hookspec.py`.

## Behaviour callers rely on
- Hook names are the `pytest_*` specs in `hookspec.py`. Changing a hook signature breaks third-party plugins.
- `firstresult` hooks stop at the first non-None result. Hook wrappers use `hookwrapper=True`.
- `Config.getoption` and `getini` need `parse()` to have run.
- Items run in collection order, except where fixture reordering (`reorder_items`) or `-p` plugins change it. `pytest_collection_modifyitems` may reorder or deselect items.
- Teardown always runs for what was set up, via `SetupState`. A `Skipped` raised in setup counts as skipped, and `Exit` aborts the session.
- Option conflicts raise `ValueError` at `addoption` time.
- A conftest import error gives exit code 4. No collected tests gives 5. A collection error gives "Interrupted: N errors during collection" and exit code 2 unless `--continue-on-collection-errors` is given.
- Messages for `UsageError` are plain text, not tracebacks.

## Running tests

Tests are in `testing/`, one `test_<module>.py` per module (e.g. `testing/test_runner.py`, `testing/python/`, `testing/code/`, `testing/logging/`, `testing/io/`).
- All: `./t python -m pytest testing`
- One file: `./t python -m pytest testing/test_runner.py -q` (58 passed, 11 skipped, 1 xfailed here).
- One test: `./t python -m pytest testing/test_mark.py -k name`

`tox.ini` `[pytest]` sets `addopts = -ra -p pytester --strict-markers`, `xfail_strict=true` and `filterwarnings = error`, so new warnings fail tests. The `testdir` fixture comes from `pytester`. Several tests skip if optional packages (xdist, pexpect, numpy, twisted) are missing. Full matrix: `tox` (`py37`, `linting`, `docs`, `doctesting`).
