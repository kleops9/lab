# Spec: `sympy/printing/`

Turns SymPy objects into strings: human-readable text, LaTeX, MathML, ASCII/Unicode art, `srepr`, Graphviz DOT, and source code for many languages. All paths are relative to `sympy/printing/`.

## Core infrastructure

- `printer.py`: `Printer`, the base class for every printer, and `printer_context`.
  - Class attributes: `_default_settings` (dict, the only legal setting keys), `_global_settings`, `printmethod` (name of a per-object hook such as `"_latex"`), `emptyPrinter` (fallback, default `str`).
  - `__init__(settings)`: starts from the defaults, applies `_global_settings`, then the caller's settings. An unknown key raises `TypeError("Unknown setting '...'")`.
  - `Printer.set_global_settings(**kw)` sets class-wide defaults and ignores `None` values.
  - `doprint(expr)` returns `str(self._print(expr))`.
  - `_print(expr)` dispatches in this order:
    1. If `printmethod` is set and `expr` has that attribute (and `expr` is not a class), it calls `expr.<printmethod>(printer)`.
    2. It walks `type(expr).__mro__` and calls the first `_print_<ClassName>` method found.
    3. It falls back to `emptyPrinter`.
  - The MRO walk has two exceptions. For `AppliedUndef` and `UndefinedFunction`, only the MRO from that class onward is searched. For a renamed subclass of a `Function`, base-class methods are skipped unless the class name matches or ends in `Base`.
  - `_print_level` tracks recursion depth.
  - `order` is read from the settings and raises `AttributeError` if absent.
  - `_as_ordered_terms` supports `order='old'`.
- `precedence.py`: `precedence(item)` returns an int using the `PRECEDENCE` table, `PRECEDENCE_VALUES` (by class name, walking the MRO) and `PRECEDENCE_FUNCTIONS` (Mul, Rational, Integer, Float, PolyElement, FracElement, UnevaluatedExpr). `precedence_traditional` is the variant used by LaTeX and pretty printing. `StrPrinter.parenthesize` uses it, and so do the code printers.
- `conventions.py`: `split_super_sub(text)` splits a symbol name into `(name, supers, subs)`, using `^` and `_` and trailing digits. `requires_partial(expr)` says whether to print `∂` instead of `d`. Used by latex, pretty and mathml.
- `defaults.py`: `DefaultPrinting` mixin. `__str__` and `__repr__` both return `sstr(self, order=None)`. Core classes and some others (polys, matrices) use it.

## Text printers

- `str.py`: `StrPrinter` (settings `order`, `full_prec='auto'`, `sympy_integers`, `abbrev`), `sstr(expr, **settings)`, `StrReprPrinter` and `sstrrepr`. This is the base class for all code printers. `Basic.__str__` and `__repr__` call `sstr`.
- `repr.py`: `ReprPrinter` and `srepr(expr, **settings)`. It prints an evaluable constructor form.
- `python.py`: `PythonPrinter`, `python(expr)` and `print_python`. It emits Python statements, including `Symbol` definitions, that rebuild the expression.
- `latex.py`: `LatexPrinter` and `latex(expr, **settings)`; `print_latex` prints the result.
  - Settings: `mode` (`plain|inline|equation|equation*`; anything else raises `ValueError`), `itex`, `fold_frac_powers`, `fold_func_brackets`, `fold_short_frac`, `long_frac_ratio`, `inv_trig_style`, `ln_notation`, `mat_delim`, `mat_str`, `mul_symbol`, `symbol_names`, `root_notation`, `mat_symbol_style`, `imaginary_unit`, `order`.
  - `translate` maps Greek and accent names.
  - `latex` is the largest module (about 2,500 lines).
- `pretty/pretty.py`: `PrettyPrinter`, `pretty(expr, **settings)`, `pretty_print` (alias `pprint`), `pager_print`.
  - `use_unicode=None` means auto-detect. `wrap_line` and `num_columns` control wrapping.
  - `pretty()` toggles the global unicode state via `pretty_use_unicode` during the call and restores it afterwards.
  - `pretty/stringpict.py`: `stringPict` and `prettyForm`, 2-D text boxes with a baseline and binding precedence.
  - `pretty/pretty_symbology.py`: unicode/ASCII symbol tables, plus `pretty_symbol`, `xstr`, `hobj`, `vobj`, `pretty_use_unicode`.
- `mathml.py`: `MathMLPrinterBase`, `MathMLContentPrinter` and `MathMLPresentationPrinter`. `mathml(expr, printer='content'|'presentation')` returns XML text. `print_mathml` prints it.
- `dot.py`: `dotprint(expr, ...)` returns Graphviz DOT text. Helpers: `purestr`, `styleof`, `dotnode`, `dotedges`.
- `tree.py`: `tree` and `print_tree(node)` print the args tree.
- `tableform.py`: `TableForm` renders nested data as text, LaTeX or similar.
- `preview.py`: `preview(expr, output='png'|..., viewer=...)` shells out to `latex` and a viewer, and so needs external binaries. It writes temporary files.
- `gtk.py`: `print_gtk` renders MathML in GTK. It is rarely usable.

## Code printers

`codeprinter.py` has `CodePrinter(StrPrinter)`. Defaults: `human=True`, `inline=False`, `error_on_reserved=False`, `reserved_word_suffix='_'`, `allow_unknown_functions=False`, `full_prec`, `order`.

- `doprint(expr, assign_to=None)`:
  - A string `assign_to` becomes a `Symbol`, or a `MatrixSymbol` if `expr` is a matrix. A non-`Basic` object raises `TypeError`.
  - With `assign_to`, `expr` is wrapped in `Assignment`.
  - The expression is sympified.
  - With `human=True` it returns a single string, with `Not supported in <language>:` comments and number-constant declarations at the top.
  - With `human=False` it returns a tuple `(number_symbols, not_supported, code_string)`.
- `AssignmentError`, `ValueError` (lhs/rhs index mismatch) and `NotImplementedError` (unsupported node, or abstract hooks) are raised.
- `requires` is a decorator for the printer's `_print_*` methods.
- Loops are generated for `Indexed` and `IndexedBase` via `_doprint_loops`.

Language modules. Each defines a printer class with `printmethod` and a `<lang>code(expr, assign_to=None, **settings)` function. Most also define `print_<lang>code`.

- `ccode.py`: `C89CodePrinter`, `C99CodePrinter` and `C11CodePrinter`. `ccode(..., standard='c99')`, and `CCodePrinter` is the default C printer.
- `cxxcode.py`: `CXX98/11/17CodePrinter`, `cxxcode(..., standard='c++11')`.
- `fcode.py`: `FCodePrinter` (Fortran; `source_format`, `standard`).
- `jscode.py`, `rcode.py`, `julia.py` (`julia_code`), `octave.py` (`octave_code`), `rust.py` (`rust_code`), `glsl.py` (`glsl_code`), `mathematica.py` (`mathematica_code`, `MCodePrinter`).
- `pycode.py`: `AbstractPythonCodePrinter` and `PythonCodePrinter`. `pycode(expr)` defaults to `fully_qualified_modules=True`, so output looks like `math.tan(x)`. The other classes are `MpmathPrinter`, `NumPyPrinter`, `SciPyPrinter` and `SymPyPrinter`. `_known_functions*` tables map SymPy names to module functions.
- `lambdarepr.py`: `LambdaPrinter` (a `PythonCodePrinter` subclass), `NumExprPrinter` and `lambdarepr`.
- `theanocode.py`, `tensorflow.py`, `llvmjitcode.py`: these build backend objects or functions rather than plain strings. Their tests skip when the library is absent.

## Public API

`__init__.py` re-exports `pretty`, `pprint`, `pretty_print`, `pager_print`, `latex`, `print_latex`, `mathml`, `print_mathml`, `python`, `print_python`, `pycode`, `ccode`, `fcode`, `rcode`, `jscode`, `glsl_code`, `cxxcode`, `julia_code`, `mathematica_code`, `octave_code`, `rust_code`, `print_gtk`, `preview`, `srepr`, `print_tree`, `StrPrinter`, `sstr`, `sstrrepr`, `TableForm` and `dotprint`. They are also reachable as `sympy.<name>`.

## Callers

- Core: `Basic.__str__`/`__repr__` (`core/basic.py`) call `sstr`; `core/expr.py`, `core/function.py` and `core/trace.py` use printers.
- `sympy/interactive/printing.py` (`init_printing`) and `interactive/session.py`, `interactive/ipythonprinting.py` install printers for notebooks and consoles.
- `utilities/lambdify.py` uses `LambdaPrinter`, `NumPyPrinter` and friends. `utilities/codegen.py` uses the code printers. `utilities/runtests.py` and other utilities also call printers.
- `physics` (quantum, vector, mechanics), `polys` and `categories` use printers. They define `_latex`, `_pretty` and `_sympystr` hooks, or subclass printers, for custom classes.

## Behaviours to preserve

- `_print_<Class>` methods are looked up by class name, so a new class needs a method with the same name as the class. Methods must return strings (pretty returns `prettyForm`).
- Unknown settings raise `TypeError`, so a new setting must be added to `_default_settings`.
- `str()` and `repr()` of SymPy objects use `order=None`, regardless of global settings.
- Code printers keep per-call state (`_not_supported`, `_number_symbols`), which `doprint` resets.
- Unsupported functions are commented as not supported, unless `allow_unknown_functions` is set, in which case they are printed as-is.

## Tests

- Tests are in `printing/tests/test_*.py` and `printing/pretty/tests/`.
- Run them with `python bin/test sympy/printing` (or a single file, such as `python bin/test sympy/printing/tests/test_latex.py`). `-k name` filters tests. In this environment, use `./t python bin/test ...`.
- `pytest` is not installed here.
- Doctests: `python bin/doctest sympy/printing`.
- Tests for numpy, theano, tensorflow, llvmlite, a LaTeX install and gtk are skipped when the dependency is absent.
