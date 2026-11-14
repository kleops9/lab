# Specification: `sympy/printing/` (SymPy 1.1.2.dev)

Turns SymPy expressions into strings: human-readable text (str, repr, LaTeX, MathML, unicode/ASCII art), source code in other languages, and Python/Theano/LLVM callables. All paths are under `sympy/printing/`.

## Core infrastructure

- `printer.py` – `Printer`, the base of every printer.
  - `_default_settings` (dict) is the full set of allowed settings. `__init__(settings=None)` starts from the defaults, applies `Printer._global_settings` (set via `Printer.set_global_settings(**kw)`, which ignores `None` values), then applies `settings`. An unknown key raises `TypeError("Unknown setting 'x'.")`.
  - `doprint(expr)` returns `str(self._print(expr))`.
  - `_print(expr)` dispatches in this order:
    1. If the class sets `printmethod` (e.g. `_sympystr`, `_latex`, `_pythoncode`) and the object has that method (and is not a `BasicMeta` class), call `expr.<printmethod>(printer)`.
    2. Walk `type(expr).__mro__` and call the first `_print_<ClassName>` that exists.
    3. Otherwise call `emptyPrinter` (default `str`).
  - MRO special cases: for `AppliedUndef` and `UndefinedFunction`, the MRO is cut so that `Function('gamma')` does not reach `_print_gamma`. For a renamed subclass of a `Function`, bases with a different name are skipped unless the name ends in `Base`.
  - `_print_level` counts recursion depth.
  - `order` property: raises `AttributeError` if the printer has no `order` setting.
  - `_as_ordered_terms(expr, order)` supports `order='old'`.
  - The module docstring is the canonical guide to custom printers and `_latex`-style hooks.
- `defaults.py` – `DefaultPrinting` mixin. `__str__` and `__repr__` both call `sstr(self, order=None)`. Used by core classes so that containers print readably.
- `precedence.py` – `PRECEDENCE` / `PRECEDENCE_VALUES` / `PRECEDENCE_FUNCTIONS` tables, plus `precedence(item)` and `precedence_traditional(item)` (the latter used by LaTeX and pretty). `precedence` looks up by class name through the MRO, and handles negative Rationals, Integers and Floats, `Mul` with a negative coefficient, and `UnevaluatedExpr`. Printers use it to decide when to parenthesize.
- `conventions.py` – `split_super_sub(text)` splits a symbol name into `(name, supers, subs)` using `^`, `__` and `_` and trailing digits. `requires_partial(expr)` says whether a derivative prints as `∂` (more than one free symbol) rather than `d`.
- `__init__.py` re-exports the public API:
  - `pretty`, `pprint`, `pretty_print`, `pager_print`, `pprint_use_unicode`, `pprint_try_use_unicode`
  - `latex`, `print_latex`, `mathml`, `print_mathml`, `python`, `print_python`, `srepr`, `print_tree`
  - `sstr`, `sstrrepr`, `StrPrinter`, `TableForm`, `preview`, `print_gtk`
  - `pycode`, `ccode`, `cxxcode`, `fcode`, `rcode`, `jscode`, `julia_code`, `mathematica_code`, `octave_code`, `rust_code`, `glsl_code`, and the `print_*` variants.
  - Not re-exported: `theano_code`, `llvm_callable`, `dotprint`, `lambdarepr`. Import these from their modules.

## Text printers

- `str.py` – `StrPrinter` (`printmethod = "_sympystr"`). Settings: `order=None`, `full_prec="auto"`, `sympy_integers=False`, `abbrev=False`. Functions: `sstr(expr, **settings)` and `sstrrepr` (via `StrReprPrinter`, which prints strings with `repr`). `StrPrinter` is also the base class of `CodePrinter`.
- `repr.py` – `ReprPrinter`, `srepr(expr, **settings)`. Output is `eval`-able, e.g. `Symbol('x')`. Setting: `order`.
- `python.py` – `PythonPrinter` (inherits `ReprPrinter` and `StrPrinter`). `python(expr)` returns source that declares the needed `Symbol`/`Function` objects and then the expression `e = ...`. `print_python` prints it.
- `latex.py` – `LatexPrinter` (`printmethod = "_latex"`), `latex(expr, **settings)`, `print_latex`, `translate` (Greek and accent names).
  - Settings: `order`, `mode` (`plain`/`inline`/`equation`/`equation*`), `itex`, `fold_frac_powers`, `fold_func_brackets`, `fold_short_frac`, `long_frac_ratio`, `mul_symbol`, `inv_trig_style`, `mat_str`, `mat_delim`, `symbol_names`.
  - `mul_symbol` accepts `None`, `ldot`, `dot`, `times`; any other string is used verbatim.
  - Symbol names go through `split_super_sub` and `translate`.
- `pretty/` – 2-D text rendering.
  - `pretty.py`: `PrettyPrinter` (builds `prettyForm`s), `pretty(expr, **settings)`, `pretty_print`/`pprint(expr, wrap_line, num_columns, use_unicode, full_prec, order, use_unicode_sqrt_char)`, `pager_print`.
  - `pretty()` temporarily sets the global unicode flag via `pretty_use_unicode(use_unicode)` and restores it in `finally`.
  - `pretty_symbology.py`: unicode/ASCII symbol tables and the global flag (`pretty_use_unicode`, `pprint_use_unicode`, `pprint_try_use_unicode`, `xstr`, sub/superscript helpers).
  - `stringpict.py`: `stringPict` and `prettyForm`, with operators for stacking, parenthesizing and binding.
  - `use_unicode=None` means use the current global flag. `num_columns=None` reads the terminal width.
- `mathml.py` – `MathMLPrinterBase`, `MathMLContentPrinter`, `MathMLPresentationPrinter`. `mathml(expr, printer='content'|'presentation')`: any value other than `'presentation'` gives content MathML. Settings: `order`, `encoding="utf-8"`. `print_mathml` pretty-prints the XML.
- `tableform.py` – `TableForm(data, **kw)` renders a 2-D table as text, LaTeX or an aligned table.
- `tree.py` – `print_tree(node)`, `tree`, `print_node`, `pprint_nodes`: show the `args` structure.
- `dot.py` – `dotprint(expr, ...)` returns Graphviz DOT text. Helpers: `purestr`, `styleof`, `attrprint`, `dotnode`, `dotedges`.
- `preview.py` – `preview(expr, output='png', viewer=None, ...)` runs `latex` and then external tools (latex, dvipng and so on) to render or display the result. It needs those tools installed.
- `gtk.py` – `print_gtk(x)`. It needs GTK and `mathml`, and is optional.

## Code printers

- `codeprinter.py`:
  - `CodePrinter(StrPrinter)` is the base for the language printers. Defaults: `order=None`, `full_prec='auto'`, `error_on_reserved=False`, `reserved_word_suffix='_'`, `human=True`, `inline=False`. Subclasses add `precision`, `user_functions`, `contract`, and so on.
  - `doprint(expr, assign_to=None)`:
    - A string `assign_to` becomes a `Symbol`, or a `MatrixSymbol` if `expr.is_Matrix`. Any other non-`Basic` value raises `TypeError`. With `assign_to`, the expression is wrapped in `codegen.ast.Assignment`.
    - With `human=True` (default) it returns one string, with unsupported-function comments and number-constant declarations at the top.
    - With `human=False` it returns a tuple `(number_symbols, not_supported, code)`.
    - `_not_supported` and `_number_symbols` exist only during the call.
    - `_doprint_loops` handles `Indexed` expressions: it emits loops, and raises `AssignmentError` (defined here) if there is no `assign_to`. It raises `NotImplementedError` for contractions inside a factor.
  - `requires` is a decorator that records the headers a printed function needs.
  - Unsupported functions are printed as `Function(args)` and recorded in `_not_supported` (and printed as a comment).
- Per-language printers, each with `<lang>_code(expr, assign_to=None, **settings)` and `print_<lang>_code`:
  - `ccode.py`: `C89CodePrinter`, `C99CodePrinter`, `CCodePrinter` (alias of the C99 behaviour). `ccode(expr, assign_to, standard='c99')` picks the printer from `c_code_printers`, and raises `ValueError("No matching printer")` for an unknown standard. `get_math_macros` is also here.
  - `cxxcode.py`: `CXX98CodePrinter`, `CXX11CodePrinter`, `CXX17CodePrinter`. `cxxcode(..., standard='c++11')`. They build on the C printers.
  - `fcode.py`: `FCodePrinter`. Settings include `source_format` (`fixed`/`free`), `standard` (default 77), `name_mangling`.
  - `rcode.py`, `jscode.py`, `julia.py`, `octave.py`, `rust.py`, `glsl.py` (`glsl_code`, `print_glsl`), and `mathematica.py` (`MCodePrinter`, `mathematica_code`).
  - `ccode` and `jscode` raise `ValueError` when a `Piecewise` has no final `True` branch. `ccode` and `rcode` raise `NotImplementedError` for loops over iterables other than `Range`.
- `pycode.py`: `PythonCodePrinter` (`printmethod="_pythoncode"`, default `inline=True`, `fully_qualified_modules=True`, `precision=17`, `user_functions`, `user_constants`) and `pycode(expr, **settings)`. Subclasses: `MpmathPrinter`, `NumPyPrinter`, `SciPyPrinter`, `SymPyPrinter`. They record needed imports in `module_imports`.
- `lambdarepr.py`: `LambdaPrinter(PythonCodePrinter)`, `TensorflowPrinter`, `NumExprPrinter`, and `lambdarepr(expr, **settings)`.
- `theanocode.py`: `TheanoPrinter` (builds Theano graphs, with a cache), `theano_code`, `theano_function`, `dim_handling`. It needs `theano`.
- `llvmjitcode.py`: `LLVMJitPrinter`, `LLVMJitCode`, `llvm_callable(args, expr, callback_type=None)`. It needs `llvmlite`.

## Callers

- Inside SymPy:
  - `core/basic.py` `__str__` and `__repr__` use `sstr`.
  - `core/function.py` uses `StrPrinter`.
  - `interactive/printing.py` and `interactive/session.py` install `pretty`, `latex` and `sstrrepr` as display hooks (`init_printing`).
  - `utilities/lambdify.py` chooses `MpmathPrinter`, `NumPyPrinter`, `NumExprPrinter`, `TensorflowPrinter`, `SymPyPrinter` or `PythonCodePrinter`, and falls back to `lambdarepr`.
  - `utilities/codegen.py` uses `AssignmentError`, `c_code_printers`, `FCodePrinter`, `JuliaCodePrinter`, `OctaveCodePrinter` and `RustCodePrinter`.
  - Many classes (`physics/quantum`, `polys`, `matrices`, `geometry`, and others) define `_sympystr`, `_latex`, `_pretty` or `_print_*` hooks, or import printers.
- Printers import from `sympy.core`, `sympy.codegen.ast` and `sympy.matrices` lazily where needed, to avoid import cycles.

## Invariants and edge cases

- Always recurse through `self._print`, never `str()` or `latex()`. Otherwise settings and nested overrides are lost.
- A `_print_X` on a printer applies to subclasses of `X` unless a closer class has its own method.
- `order=None` means the default ordering; `'old'`, `'none'`, `'lex'` and so on are accepted by `as_ordered_terms`.
- `str(expr)` must not depend on global print settings (`DefaultPrinting` forces `order=None`).
- Reserved words in code printers get `reserved_word_suffix` appended, or raise `ValueError` if `error_on_reserved=True`.
- `Printer` classes keep per-call state (`_print_level`, `_not_supported`), so a printer instance is not thread-safe.

## Tests

Tests live in `sympy/printing/tests/` and `sympy/printing/pretty/tests/`. There is roughly one file per module (`test_latex.py`, `test_ccode.py`, `test_repr.py`, `pretty/tests/test_pretty.py`, and so on). Tests for `str` and `python` printing live outside this directory (e.g. `sympy/core/tests/test_str.py`-style files), not here. Run them like this:

```
./t python -m pytest sympy/printing -q
./t python -m pytest sympy/printing/tests/test_latex.py -k name -q
./t python bin/test sympy/printing        # SymPy's own runner
./t python bin/doctest sympy/printing     # doctests
```

The theano, llvmjit, numpy and gtk tests skip when their dependency is missing.
