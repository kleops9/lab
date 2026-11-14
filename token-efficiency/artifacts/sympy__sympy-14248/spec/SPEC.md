# Spec: `sympy/printing/` and `sympy/printing/pretty/` (SymPy 1.1.2.dev)

Converts SymPy expressions to strings: human-readable text, LaTeX, MathML, ASCII/Unicode art, and source code in many languages.

## Architecture

- `printer.py` — `Printer`, the base of almost everything.
  - `_default_settings` is a class dict. `__init__(settings=None)` copies it, applies `Printer._global_settings` (set via `Printer.set_global_settings(**kw)`; `None` values ignored), then applies the user's settings.
  - Any key not in `_default_settings` raises `TypeError("Unknown setting '<k>'.")`.
  - `doprint(expr)` returns `str(self._print(expr))`.
  - `_print(expr)` dispatches in this order:
    1. If the class sets `printmethod` and `expr` has that method (and is not a class), call `expr.<printmethod>(printer)`. Examples: `_sympystr`, `_latex`, `_pretty`, `_mathml_content`.
    2. Walk `type(expr).__mro__` and call the first `_print_<ClassName>` method found.
    3. Fall back to `emptyPrinter` (default `str`).
  - Dispatch special cases:
    - `AppliedUndef` and `UndefinedFunction` subclasses are not dispatched to the names of their parents.
    - A renamed subclass of a `Function` is not dispatched to its parent's `_print_*`, unless the class name ends in `Base`.
  - `_print_level` tracks recursion depth.
  - The `order` property raises `AttributeError` if the printer has no `order` setting.
  - `_as_ordered_terms` handles `order='old'` and other orderings for `Add`.
- `defaults.py` — `DefaultPrinting` mixin. `__str__` and `__repr__` call `sstr(self, order=None)`, so containers show SymPy-style output.
  - `Basic.__str__` and `__repr__` in `core/basic.py` do the same thing.
- `precedence.py` — `PRECEDENCE` and `PRECEDENCE_VALUES` tables, plus `precedence(item)` and `precedence_traditional(item)`.
  - Both dispatch on class name via `PRECEDENCE_FUNCTIONS` and `PRECEDENCE_VALUES`.
  - Used by `parenthesize` in the string, LaTeX and code printers.
  - `precedence` handles `Mul` with a negative coefficient, `Rational`, `Integer`, `Float`, `PolyElement`, `FracElement` and `UnevaluatedExpr`.
- `conventions.py` — `split_super_sub(text)` splits a symbol name into `(name, supers, subs)`. It understands `^`, `__`, `_` and trailing digits. `requires_partial(expr)` says whether `Derivative` should use ∂.
- `defaults.py`, `conventions.py` and `precedence.py` are shared helpers. They are not printers.

## Text and markup printers

| File | Printer class | Public function | Notes |
|---|---|---|---|
| `str.py` | `StrPrinter` (`printmethod='_sympystr'`), `StrReprPrinter` | `sstr`, `sstrrepr` | Settings: `order`, `full_prec` ('auto'), `sympy_integers`, `abbrev`. Backs `str()` and `repr()`. |
| `repr.py` | `ReprPrinter` | `srepr` | Output is `eval`-able. Uses `_sympyrepr`. |
| `python.py` | `PythonPrinter(ReprPrinter, StrPrinter)` | `python`, `print_python` | Emits `Symbol`/`Function` declarations followed by an `e = ...` line. |
| `latex.py` | `LatexPrinter` (`_latex`) | `latex`, `print_latex`, `translate` | See below. |
| `mathml.py` | `MathMLContentPrinter`, `MathMLPresentationPrinter` (base `MathMLPrinterBase`) | `mathml(expr, printer='content'\|'presentation')`, `print_mathml` | Returns an XML string. Any other `printer` value falls back to content. |
| `pretty/pretty.py` | `PrettyPrinter` (`_pretty`) | `pretty`, `pretty_print` (alias `pprint`), `pager_print`, `pprint_use_unicode`, `pprint_try_use_unicode` | See below. |
| `tree.py` | none | `print_tree`, `pprint_nodes` | Prints the expression tree. |
| `dot.py` | none | `dotprint`, `dotnode`, `dotedges` | Returns Graphviz source. |
| `tableform.py` | `TableForm` | `TableForm` | Renders tables as text, LaTeX or HTML. |
| `preview.py` | none | `preview` | Needs LaTeX and a viewer. |
| `gtk.py` | none | `print_gtk` | Needs MathML and GTK. |

**LaTeX details**
- Settings: `order`, `mode`, `itex`, `fold_frac_powers`, `fold_func_brackets`, `fold_short_frac`, `long_frac_ratio` (2), `mul_symbol`, `inv_trig_style` ('abbreviated'), `mat_str`, `mat_delim` ('['), `symbol_names` ({}) and `ln_notation`.
- `mode` must be one of `plain` (default), `inline`, `equation` or `equation*`. Anything else raises `ValueError`.
- `latex()` is `LatexPrinter(settings).doprint(expr)`.

**Pretty details**
- `PrettyPrinter` builds `prettyForm` objects, which are 2D text blocks. The `emptyPrinter` wraps `xstr`.
- Settings: `order`, `full_prec` ('auto'), `use_unicode` (None means keep the global flag), `wrap_line` (True), `num_columns` (None means the terminal width) and `use_unicode_sqrt_char` (True).
- `pretty()` temporarily sets the global unicode flag with `pretty_use_unicode(use_unicode)` and always restores it in a `finally`. `pretty_print` prints the result.
- `pager_print` sets `num_columns=500000` unless the caller passes one.
- `pretty/stringpict.py`:
  - `stringPict` holds lines plus a baseline. Methods include `left`, `right`, `above`, `below`, `parens`, `render` and `equalLengths`.
  - `prettyForm(stringPict)` adds a binding precedence and the operators `__add__`, `__mul__`, `__div__`, `__pow__`, plus helpers like `apply`.
  - Methods such as `left` and `parens` return tuples that are meant to be splatted: `prettyForm(*pform.parens())`.
- `pretty/pretty_symbology.py`:
  - Unicode and ASCII symbol tables.
  - `pretty_use_unicode(flag=None)` gets or sets the global flag and returns the old one. `pretty_try_use_unicode()` sets it if the terminal encoding allows.
  - `xstr`, `xobj`, `vobj`, `hobj`, `xsym`, `pretty_atom`, `pretty_symbol` and `annotated` build glyphs and names.
- `pretty/__init__.py` re-exports the public names.

## Code generators

`codeprinter.py` has `CodePrinter(StrPrinter)`, `AssignmentError`, and the `requires` decorator.

**Settings** (`_default_settings`): `order`, `full_prec`, `error_on_reserved` (False), `reserved_word_suffix` ('_'), `human` (True), `inline` (False). Subclasses extend this dict.

**`doprint(expr, assign_to=None)`**
- `assign_to` can be a string, `Symbol`, `MatrixSymbol` or `Basic`. A string becomes a `MatrixSymbol` if `expr` is a matrix. Any other type raises `TypeError`.
- With `assign_to`, the expression is wrapped in an `Assignment`.
- With `human=True` it returns a string. A header holds comments listing `Not supported in <language>:` types (from `_print_not_supported`) and declarations of number constants. With `human=False` it returns the tuple `(number_symbols, not_supported, code)`.
- Indexed expressions are expanded into loops (`_doprint_loops`).
- Matrix `Assignment` raises `AssignmentError` where it does not apply. It is also raised for unsupported lvalue/rvalue combinations.
- Functions listed in the printer's `known_functions` map to target names. A `Lambda` entry or a user `user_functions` entry can override them. Otherwise `_print_Function` calls `_print_not_supported`.

**Concrete printers**

| File | Printer(s) | Public function |
|---|---|---|
| `ccode.py` | `C89CodePrinter`, `C99CodePrinter`, `CCodePrinter` | `ccode(expr, assign_to=None, standard='c99', **settings)`, `print_ccode`, `get_math_macros` |
| `cxxcode.py` | `CXX98CodePrinter`, `CXX11CodePrinter`, `CXX17CodePrinter` | `cxxcode(..., standard='c++11')` |
| `fcode.py` | `FCodePrinter` | `fcode`, `print_fcode` |
| `jscode.py` | `JavascriptCodePrinter` | `jscode`, `print_jscode` |
| `rcode.py` | `RCodePrinter` | `rcode`, `print_rcode` |
| `julia.py` | `JuliaCodePrinter` | `julia_code`, `print_julia_code` |
| `octave.py` | `OctaveCodePrinter` | `octave_code`, `print_octave_code` |
| `rust.py` | `RustCodePrinter` | `rust_code`, `print_rust_code` |
| `glsl.py` | `GLSLPrinter` | `glsl_code`, `print_glsl` |
| `mathematica.py` | `MCodePrinter` | `mathematica_code` |
| `pycode.py` | `PythonCodePrinter`, `MpmathPrinter`, `NumPyPrinter`, `SciPyPrinter`, `SymPyPrinter` | `pycode` |
| `lambdarepr.py` | `LambdaPrinter`, `TensorflowPrinter`, `NumExprPrinter` | `lambdarepr` |
| `theanocode.py` | `TheanoPrinter` (a plain `Printer`) | `theano_code`, `theano_function`, `dim_handling` |
| `llvmjitcode.py` | `LLVMJitPrinter`, `LLVMJitCallbackPrinter`, `LLVMJitCode` | `llvm_callable` |

- Each `*_code` function builds its printer from the settings and calls `doprint(expr, assign_to)`.
- `fcode` and `jscode` have their own settings such as `source_format` and `standard`.
- `theanocode` and `llvmjitcode` import optional third-party packages (`theano`, `llvmlite`) and need them at call time.
- `ccode` accepts only the standards `c89` and `c99`. Anything else raises `ValueError`.

## Exports and callers

- `printing/__init__.py` re-exports all of the above. `sympy/__init__.py` does `from .printing import *`.
- Inside core: `Basic.__str__` and `__repr__` use `sstr`.
- Printing hooks on SymPy classes (`_sympystr`, `_latex`, `_pretty`, `_mathml_*`, `_sympyrepr`) are called by the printers' `printmethod` dispatch.
- Outside callers:
  - `sympy/interactive/printing.py` (`init_printing`) uses `pretty`, `latex` and `preview`.
  - `sympy/utilities/lambdify.py` uses `LambdaPrinter`, `NumPyPrinter` and others.
  - `sympy/utilities/codegen.py` uses the code printers.
  - `sympy/physics` (`vector`, `quantum`, `units`) subclass or call `PrettyPrinter`, `LatexPrinter` and `StrPrinter`.
  - `sympy/polys`, `matrices`, `geometry` and `tensor` define `_sympystr` / `_latex` hooks or call the printing functions.

## Invariants and gotchas

- To add support for a class, define `_print_<ClassName>` on the printer. Dispatch follows the MRO, so subclasses inherit unless they define their own.
- `str()` always uses `order=None`, regardless of the global setting.
- Global pretty state (the unicode flag) is not thread-safe. `pretty()` restores it, but `pretty_use_unicode` itself changes it for the caller.
- `print_*` functions print the result. The same-named non-`print_` functions return a string.
- Code printers keep per-call state (`_not_supported`, `_number_symbols`) only during `doprint`, and delete it afterwards.

## Tests

- Run `python bin/test sympy/printing/tests/test_precedence.py`, or `bin/test sympy/printing`. pytest is not installed here; with the project environment, use `./t python bin/test <path>`.
- Test files are in `sympy/printing/tests/`: `test_codeprinter`, `test_conventions`, `test_cxxcode`, `test_dot`, `test_glsl`, `test_gtk`, `test_lambdarepr`, `test_llvmjit`, `test_mathematica`, `test_mathml`, `test_numpy`, `test_precedence`, `test_preview`, `test_pycode`, `test_python`, `test_repr`, `test_rust` and `test_tableform`, `test_theanocode`. `sympy/printing/pretty/tests/` has only `__init__.py`.
- Tests for latex, str, pretty, ccode, fcode, jscode, julia, octave and rcode are absent in this checkout.
- Doctests: `python bin/doctest sympy/printing`.
- Tests for GTK, LLVM, Theano and preview skip if the optional dependencies are missing.
- `test_precedence.py` passed (13 tests).
