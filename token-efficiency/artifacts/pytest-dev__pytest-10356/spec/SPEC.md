# Spec: `src/_pytest/mark/`

The package implements pytest markers (`@pytest.mark.X`), parametrize parameter sets (`pytest.param`), per-node keyword lookup, and `-k` / `-m` test selection. It has three modules.

## Modules

### `structures.py` – data model
- `Mark` (frozen attrs, `@final`): `name`, `args`, `kwargs`, plus private `_param_ids_from` / `_param_ids_generated` (used by `python.py` for parametrize ids). The constructor requires `_ispytest=True` (via `check_ispytest`).
  - `combined_with(other)` asserts the names are equal. It returns a new Mark with `args` concatenated (self first) and `kwargs` merged (other wins). For `parametrize` it records which mark supplied `ids` (`other` is preferred over `self`).
- `MarkDecorator`: wraps one `Mark` (`.mark`, with `name`, `args`, `kwargs` aliases).
  - `__call__`: if there are positional args and no kwargs, exactly one arg, and that arg is a class or a "test function" (callable and not a lambda, per `istestfunc`), it calls `store_mark` on it and returns the same object. Otherwise it returns a new MarkDecorator via `with_args`.
  - `with_args(*a, **kw)` always returns a new decorator (use it to put a lone callable or class in the args).
- `MarkGenerator` / singleton `MARK_GEN` (exported as `pytest.mark`): `__getattr__(name)` returns a fresh `MarkDecorator(Mark(name, (), {}))`.
  - Names starting with `_` raise `AttributeError`.
  - When `_config` is set (during a session, see `__init__.pytest_configure`), the name is checked against the `markers` ini lines. The marker name is the text before the first `:` or `(`, stripped. The known set is cached in `_markers` and refreshed on a miss.
  - Unknown name with `--strict-markers` or `--strict` → `fail(..., pytrace=False)`.
  - Misspellings `parameterize`, `parametrise`, `parameterise` → `fail`.
  - Any other unknown name → `PytestUnknownMarkWarning`.
  - With no config, nothing is validated.
- `store_mark(obj, mark)` sets `obj.pytestmark = [*existing, mark]`. It always reassigns the list, so marks borrowed from a base class are not mutated. `get_unpacked_marks(obj)` reads `pytestmark` (a single value is wrapped in a list) and yields `Mark`s. `normalize_mark_list` unwraps `MarkDecorator`s to `Mark`s and raises `TypeError` for anything else. It is a generator, so errors surface lazily.
- `ParameterSet` (NamedTuple `values, marks, id`):
  - `param(*values, marks=(), id=None)` accepts a single `MarkDecorator` or a collection. A non-str `id` raises `TypeError`; the id is passed through `ascii_escaped`.
  - `extract_from(x, force_tuple)` returns `x` unchanged if it is already a ParameterSet. With `force_tuple` (single argname) it wraps `x` as one value. Otherwise `x` is used directly as the values sequence, with no marks and no id.
  - `_parse_parametrize_args(argnames, argvalues)` splits a comma-separated string into stripped, non-empty names. `force_tuple` is True only when the argnames were a string with exactly one name. A sequence of names is returned as is.
  - `_for_parametrize(argnames, argvalues, func, config, nodeid)` returns `(argnames, [ParameterSet])`. A length mismatch between values and names calls `fail(..., pytrace=False)`. An empty `argvalues` yields one ParameterSet of `NOTSET` values carrying the mark from `get_empty_parameterset_mark`.
- `get_empty_parameterset_mark(config, argnames, func)` reads the ini `empty_parameter_set_mark`:
  - `""`, unset or `skip` → `MARK_GEN.skip(reason=...)`.
  - `xfail` → `xfail(run=False)`.
  - `fail_at_collect` → raises `Collector.CollectError`.
  - Anything else → `LookupError`. `pytest_configure` rejects bad values earlier, with a `UsageError`.
- `NodeKeywords` (MutableMapping, `@final`): the backing store for `Node.keywords`. It starts as `{node.name: True}` and falls back to `parent.keywords` for lookup, `in` and iteration. Iteration yields own keys first, then parent keys not already seen. Writes go only to the node's own dict. `__delitem__` raises `ValueError`. `__len__` is computed by iterating.

### `expression.py` – `-k`/`-m` mini-language
- Grammar: `expr := and_expr ('or' and_expr)*`, `and_expr := not_expr ('and' not_expr)*`, `not_expr := 'not' not_expr | '(' expr ')' | ident`. `not` binds tighter than `and`, which binds tighter than `or`.
- An identifier matches `(:?\w|:|\+|-|\.|\[|\]|\\|/)+`. Only space and tab count as whitespace. The words `and`, `or` and `not` are always keywords, so `True`, `None` and so on are ordinary identifiers.
- An empty or whitespace-only expression is valid and evaluates to **False**.
- `Expression.compile(str)` builds a Python AST (identifiers become `Name("$"+ident)`), compiles it with `mode="eval"`, and returns an `Expression`. `evaluate(matcher)` runs the code with empty `__builtins__` and a `MatcherAdapter`, which calls `matcher(ident)` on each lookup. `and`/`or` short-circuit, so the matcher is only called for names that are reached.
- `ParseError(column, message)` has a 1-based column, and `str()` gives `at column N: message`. Raised for an unexpected character (for example `!`, `"`, `=`) and for unexpected tokens or end of input (`expected ...; got ...`). Trailing tokens are also an error.
- Internals: `Scanner`, `Token`, `TokenType`, `expression/expr/and_expr/not_expr`.

### `__init__.py` – plugin hooks and selection
This is a built-in plugin (registered by `_pytest.config` as `_pytest.mark`). Public re-exports: `MARK_GEN`, `Mark`, `MarkDecorator`, `MarkGenerator`, `ParameterSet`, `get_empty_parameterset_mark`. `Expression` and `ParseError` are also imported here. The module defines `param()`, which is `pytest.param`.
- `pytest_addoption`:
  - `-k EXPR` (dest `keyword`, default `""`)
  - `-m MARKEXPR` (dest `markexpr`, default `""`)
  - `--markers`
  - ini `markers` (linelist)
  - ini `empty_parameter_set_mark`
- `pytest_cmdline_main` (tryfirst): with `--markers` it configures, prints each `markers` ini line as `@pytest.mark.NAME:rest`, unconfigures, and returns 0. It returns None otherwise.
- `pytest_collection_modifyitems`: runs `deselect_by_keyword`, then `deselect_by_mark`.
  - Both parse the expression with `_parse_expression`, which converts `ParseError` into `UsageError("<msg>: <expr>: <err>")`.
  - Both do nothing when the option is empty. `-k` strips leading whitespace first, so a whitespace-only `-k` is treated as empty and selects everything.
  - Deselected items are reported via `config.hook.pytest_deselected(items=...)`, and `items[:]` is mutated in place. If nothing is deselected, neither the hook nor the list is touched.
  - Note the difference: a non-empty expression that is only whitespace in `-m` parses to the empty expression, which is False, so it deselects everything.
- `KeywordMatcher.from_item(item)` builds the name set from:
  - `node.name` for every node in `item.listchain()` except `Session`;
  - `item.listextrakeywords()`;
  - keys of the test function's `__dict__` (attributes assigned directly to it);
  - all mark names from `item.iter_markers()`.

  Matching is a case-insensitive **substring** test against any name.
- `MarkMatcher.from_item(item)` takes the names of `item.iter_markers()`. Matching is an **exact**, case-sensitive name test. Mark arguments are not considered.
- `pytest_configure` saves the previous `MARK_GEN._config` in `config.stash[old_mark_config_key]`, sets `MARK_GEN._config = config`, and raises `UsageError` if `empty_parameter_set_mark` is not one of `skip`, `xfail`, `fail_at_collect`, empty or unset. `pytest_unconfigure` restores the previous config. This nesting matters for `pytester` in-process runs.

## Callers outside the package
- `src/pytest/__init__.py` exports `MARK_GEN` as `pytest.mark`, along with `Mark`, `MarkDecorator`, `MarkGenerator`, `param` and `ParameterSet`.
- `nodes.py`: `Node.keywords = NodeKeywords(self)`. `Node.add_marker` uses `MARK_GEN` to turn a string into a mark. `iter_markers`, `iter_markers_with_node` and `get_closest_marker` walk `own_markers` and are used by the matchers.
- `python.py`: `get_unpacked_marks` fills `own_markers` for Class, Module and Function objects. `normalize_mark_list` is used when building `CallSpec2` marks. `ParameterSet._for_parametrize` is called from `Metafunc.parametrize`. `MARK_GEN.xfail` is used for generators.
- `fixtures.py`: `ParameterSet._parse_parametrize_args` is used for fixture params and `usefixtures`/parametrize handling.
- The skipping, warnings and fixtures plugins read marks through `Node.iter_markers`.

## Invariants and gotchas
- `Mark`, `MarkDecorator` and `MarkGenerator` constructors are private (`_ispytest`). User code gets them from `pytest.mark`.
- A decorator applied to a lambda or a non-callable does not attach itself. It returns a new MarkDecorator, so `pytest.mark.foo(lambda: 1)` is not stored.
- Marks from the closest definition come first in `iter_markers`. Marks are stored in `pytestmark` in decoration order, so the bottom decorator is first.
- Changing the grammar requires updating both `Scanner.lex` and the docstring regex. Evaluation must never expose builtins.

## Tests
- `testing/test_mark_expression.py` covers the expression grammar and `ParseError`. `testing/python/metafunc.py` covers `ParameterSet`/parametrize. `testing/test_mark.py` is not present in this checkout (it would hold the `-k`/`-m` and `MarkGenerator` tests).
- Run: `./t python -m pytest testing/test_mark_expression.py testing/python/metafunc.py -q`. Add `-k mark` to narrow it. The suite uses the `pytester` fixture, which runs pytest in-process.
