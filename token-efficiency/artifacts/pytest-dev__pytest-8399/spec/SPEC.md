# Specification: `src/_pytest/` (and `src/pytest/`)

`_pytest` is the implementation of pytest. `src/pytest/` is the public facade: `__init__.py` re-exports the public API (`fixture`, `mark`, `raises`, `skip`, `main`, `ExitCode`, `Session`, `Config`, ...); `__main__.py` runs `pytest.console_main()`; `collect.py` is a deprecated fake `pytest.collect` module. Anything not re-exported is private.

## Architecture

pytest is a set of **pluggy plugins** over a hook-based pipeline. Every module below is a plugin (module-level `pytest_*` functions are hook implementations) unless noted.

Flow: `console_main()` → `main()` → `_prepareconfig()` builds a `Config` and loads plugins → `pytest_cmdline_main` (`main.py`) → `wrap_session` → `_main`: `pytest_collection` (`Session.perform_collect`) → `pytest_runtestloop` → per item `pytest_runtest_protocol` (`runner.py`: setup, call, teardown, each via `pytest_runtest_makereport` → `TestReport`) → `pytest_sessionfinish`. The terminal reporter, junitxml, cacheprovider etc. observe hooks and the reports.

### Core (`config/`, `main.py`, `hookspec.py`)
- `config/__init__.py`
  - `main(args=None, plugins=None)` returns an `ExitCode` (or int), never calls `sys.exit`. `console_main()` is the CLI entry and returns an int; it swallows BrokenPipeError.
  - `ExitCode`: OK=0, TESTS_FAILED=1, INTERRUPTED=2, INTERNAL_ERROR=3, USAGE_ERROR=4, NO_TESTS_COLLECTED=5.
  - `main` catches `ConftestImportFailure` and `UsageError`, prints the error to stderr and returns USAGE_ERROR.
  - `Config` holds options, ini values, the plugin manager and `hook`. Key methods are `getoption`, `getini`, `addinivalue_line`, `_do_configure`/`_ensure_unconfigure`, and `issue_config_time_warning`. `config.invocation_params` is frozen.
  - `PytestPluginManager` handles conftest loading (`_getconftestmodules`, `_importconftest`), `consider_*` for `-p`, `PYTEST_PLUGINS`, `pytest_plugins` and setuptools `pytest11` entry points, and assertion-rewrite registration.
  - Plugin tuples: `essential_plugins` (mark, main, runner, fixtures, helpconfig; these cannot be disabled with `-p no:x`, which raises `UsageError`) and `default_plugins` (the other built-in modules listed below).
  - `get_config`, `get_plugin_manager`, `hookimpl`/`hookspec` markers, `UsageError`, and `cmdline` (a compat namespace).
- `config/argparsing.py`: `Parser` (`addoption`, `getgroup`, `addini`), `OptionGroup`, and `MyOptionParser`, an argparse subclass that raises `UsageError` instead of exiting. Ini types: string, pathlist, args, linelist, bool.
- `config/findpaths.py`: `determine_setup` and `locate_config`. The ini file is searched upward in the order pytest.ini, pyproject.toml (`[tool.pytest.ini_options]`), tox.ini, setup.cfg. rootdir is derived from the ini file, the args' common ancestor, `setup.py`, or `--rootdir`. `config/exceptions.py` defines `UsageError`.
- `hookspec.py`: all hook specifications (docs and signatures). Changing a hook's signature is a public API change.
- `main.py`
  - `wrap_session`: the exit-status state machine.
    - `UsageError` → 4 and re-raised.
    - `Failed` → 1.
    - `KeyboardInterrupt` or `outcomes.exit` → 2, or the `returncode` given to `exit`.
    - Any other exception → 3, reported via `config.notify_exception`.
    - `pytest_sessionfinish` runs only if the session started (`initstate >= 2`). `config._ensure_unconfigure` always runs, and the cwd is restored.
  - `Session` (a `FSCollector`): `perform_collect(args, genitems)`, `collect`, `_collectfile`, resolution of arguments of the form `path::name` (`resolve_collection_argument`), and `shouldfail`/`shouldstop` (the `-x` and `--maxfail` mechanism).
  - Also `pytest_runtestloop` (`NO_TESTS_COLLECTED` handling and `--collect-only`), `--deselect`, `--ignore`, `--ignore-glob`, `FSHookProxy`, and the `Failed`/`Interrupted` exceptions.

### Collection and node tree (`nodes.py`, `python.py`, `fixtures.py`, `mark/`)
- `nodes.py`: `Node` (parent/session/config, `nodeid`, `keywords`, `own_markers`, `iter_markers`, `listchain`, `add_marker`, `addfinalizer`, `warn`; its metaclass blocks direct construction, so use `from_parent`), `Collector` (`collect`), `FSCollector`, `File`, `Item` (`runtest`, `reportinfo`). Node ids are `path::Class::name[param]`.
- `python.py`: `Module`, `Package`, `Class`, `Instance`, `Function`, and `FunctionDefinition`. The collector `PyCollector` collects names matching the `python_files`, `python_classes` and `python_functions` ini options. It also provides `Metafunc` and `CallSpec2` (parametrization via `pytest_generate_tests` and `@pytest.mark.parametrize`), the `pytest.raises` hooks, and `pytest_pyfunc_call`. A fixture cannot be called directly. A class with `__init__` is skipped with a warning.
- `fixtures.py`: `fixture()` decorator, `FixtureDef`, `FixtureManager` (registers fixtures per baseid, resolves by name, scope and override), `FixtureRequest`/`SubRequest` (`getfixturevalue`, `request.node`), `FuncFixtureInfo`, and `FixtureLookupError`. Scopes are function < class < module < package < session. Higher-scoped fixtures are ordered first (`reorder_items`). Fixture values are cached per scope and param key. Finalizers run in reverse setup order. Built-in fixtures are defined in their own modules (`request`, `pytestconfig`, ...).
- `mark/`: `__init__.py` (`-m` and `-k` deselection via `deselect_by_keyword_items` and `deselect_by_mark`, `--markers`, `--strict-markers`, `MARK_GEN`, `param`), `structures.py` (`Mark`, `MarkDecorator`, `MarkGenerator`, `ParameterSet`, `NodeKeywords`), and `expression.py` (parser for `-k` and `-m` expressions: `and`/`or`/`not`/parentheses; raises `ParseError`).

### Running and reporting
- `runner.py`: `runtestprotocol`, `call_and_report`, `CallInfo.from_call` (captures the exception, start/stop times and `when`), `SetupState` (the node stack and finalizers), and `pytest_runtest_makereport`. `--durations` is implemented here.
- `reports.py`: `TestReport`, `CollectReport`, `BaseReport` (`passed`, `failed`, `skipped`, `longreprtext`, `head_line`), and JSON (de)serialization used by xdist (`pytest_report_to_serializable`).
- `terminal.py`: `TerminalReporter` (registered as the `terminalreporter` plugin; progress, summary, `-q`/`-v`, `-r` flags), and `_pytest._io` (`TerminalWriter`, `saferepr`, `wcwidth`).
- `outcomes.py`: `skip`, `fail`, `xfail`, `exit`, `importorskip`, and the exceptions `Skipped`, `Failed`, `XFailed`, `Exit`. `OutcomeException` derives from `BaseException`, so a bare `except Exception` does not catch it.
- `skipping.py`: the `skip`, `skipif` and `xfail` marks (conditions are strings evaluated in a namespace or booleans; `raises=`, `strict=`; `xfail_strict` ini). `unittest.py` and `nose.py` collect `TestCase` classes and the legacy nose idioms.
- `capture.py`: `CaptureManager` (`--capture=fd|sys|no|tee-sys`, `-s`), `FDCapture`/`SysCapture`, and the `capsys`, `capfd`, `capsysbinary` and `capfdbinary` fixtures. `logging.py`: `caplog`, `LogCaptureFixture`, and the `--log-*` options. `warnings.py` and `recwarn.py` (`catch_warnings_for_item`, `WarningsRecorder`, `pytest.warns`/`recwarn`) turn warnings into a summary; `-W` and `filterwarnings` are applied per test. `threadexception.py` and `unraisableexception.py` warn on unhandled thread and unraisable exceptions (Python ≥ 3.8). `faulthandler.py` enables faulthandler.
- `cacheprovider.py`: `Cache` (`get`/`set` JSON under `.pytest_cache`), `--lf`, `--ff`, `--nf`, `--cache-clear`. `stepwise.py`: `--sw`.
- `junitxml.py`: `--junitxml`. `pastebin.py`: `--pastebin`. `doctest.py`: `--doctest-modules`, `--doctest-glob`. `debugging.py`: `--pdb`, `--trace`, `breakpoint()`. `setuponly.py` and `setupplan.py`: `--setup-only`, `--setup-show`, `--setup-plan`. `helpconfig.py`: `--version`, `-h`, `-p` and `--debug`. `freeze_support.py`, `_argcomplete.py`, `compat.py` (`getfuncargnames`, `safe_getattr`, `NOTSET`), `store.py` (`Store`, `StoreKey`), `timing.py`, `deprecated.py`, `warning_types.py` (`PytestWarning` family), and `_version.py` (generated, do not edit).
- `assertion/`: `__init__.py` installs the `AssertionRewritingHook` and registers `pytest_assertrepr_compare`. `rewrite.py` rewrites the AST of test modules, conftest files and plugins registered via `register_assert_rewrite`, and caches `.pyc` files in `__pycache__` tagged `-pytest-<version>`. `util.py` builds the diff and comparison explanations (`assertrepr_compare`), and `truncate.py` truncates the output unless `-vv`. The `--assert=plain` option disables rewriting. A module is rewritten only if it is imported after the hook is installed.
- `_code/`: `code.py` (`ExceptionInfo`, `Traceback`, `TracebackEntry`, `FormattedExcinfo`, `ReprFileLocation` and related Repr classes) and `source.py` (`Source`, `getstatementrange_ast`). These are the basis of the traceback formatting.
- `python_api.py`: `approx` (`ApproxBase` and subclasses; default `rel=1e-6`, `abs=1e-12`; NaN is unequal unless `nan_ok`) and `raises` (`RaisesContext`; `match=` uses `re.search`; raises `Failed` if nothing is raised).
- `monkeypatch.py` (`MonkeyPatch`: `setattr`, `setitem`, `setenv`, `chdir`, `syspath_prepend`, `context()`, `undo()`, and the `raising=True` default), `tmpdir.py` (`TempPathFactory`, `tmp_path`, `tmp_path_factory`, `tmpdir`; the base is `--basetemp` or `pytest-of-<user>`, and the last 3 runs are kept), `pathlib.py` (`import_path`, `make_numbered_dir`, `rm_rf`, `ensure_deletable`, import modes prepend/append/importlib), and `pytester.py` with `pytester_assertions.py` (the `pytester`/`testdir` fixtures, `Pytester.runpytest`, `RunResult.assert_outcomes`, `LineMatcher`; enabled via `-p pytester`, and `pytester` is in `builtin_plugins` but not `default_plugins`).

## Callers
- Inside: the plugin modules call each other through `config.hook` and `config.pluginmanager.getplugin(...)` (for example `capture` ↔ `terminal`, and `skipping` writes `item._store`). Most code is called via hooks, not directly.
- Outside: the `pytest` and `py.test` console scripts (`pytest:console_main`), `python -m pytest`, third-party plugins (via `pytest11` entry points, conftest files, and the `pytest.*` public API), and pytest-xdist, which uses the report serialization and `Config`.

## Invariants and gotchas
- Hooks marked `firstresult` stop at the first non-None result. `tryfirst`/`trylast`/`hookwrapper` control ordering.
- Nodes use `from_parent`. Direct construction raises a `Failed` error.
- Config options are registered only in `pytest_addoption`. Unknown ini keys produce a warning, or an error with `--strict-config`. Unknown marks produce a warning, or an error with `--strict-markers`.
- An internal error returns exit code 3, and a conftest import error returns 4.
- Importing `_pytest` modules at import time must stay cheap and must not import `pytest` in a way that creates cycles. The `typing` imports guarded by `TYPE_CHECKING` exist to avoid cycles.
- Python ≥ 3.6 is supported, and the code is typed (mypy runs via pre-commit).

## Running the tests
Tests live in `testing/` (unit and acceptance tests, with plugin-level tests using the `pytester` fixture) and are configured in `tox.ini` and `pyproject.toml`.
- Run all: `./t python -m pytest testing` (optionally `-n auto` if xdist is installed).
- One file: `./t python -m pytest testing/test_main.py -q`.
- One test: `./t python -m pytest testing/test_runner.py -k name`.
- Docstring tests: `./t python -m pytest --doctest-modules --pyargs _pytest`.
- Tox: `tox -e py37`, `tox -e linting`.
- In this environment the `pytester`-based tests that import `pkg_resources` can fail at setup with a `DeprecationWarning` that has nothing to do with the code, for example `testing/test_main.py::TestResolveCollectionArgument`. Rerun with `-W ignore::DeprecationWarning` to check.
