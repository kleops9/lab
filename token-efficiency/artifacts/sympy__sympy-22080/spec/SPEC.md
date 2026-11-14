# Specification: `sympy/printing/`

Converts SymPy objects to strings (text, LaTeX, MathML, 2D ASCII/Unicode art, DOT) and to source code in many languages or numeric backends. Version here: 1.10.dev.

## Core machinery

- `printer.py`
  - `Printer`: base class. Class attributes: `printmethod` (name of a method objects may define to print themselves, e.g. `_latex`), `_default_settings`, `_global_settings`.
  - `Printer.__init__(settings=None)`: merges `_default_settings`, then any `_global_settings` for known keys, then `settings`. An unknown key raises `TypeError("Unknown setting ...")`.
  - `Printer.set_global_settings(**kw)`: sets class-wide defaults. `None` values are ignored.
  - `Printer.doprint(expr)`: returns `str(self._print(expr))`.
  - `Printer._print(expr, **kw)`: dispatch order:
    1. `expr.<printmethod>(printer, **kw)`, skipped when `expr` is a `BasicMeta` class.
    2. `self._print_<ClassName>` over the MRO, first hit wins.
    3. `self.emptyPrinter(expr)`, which defaults to `str(expr)`.
  - Dispatch special cases: for `AppliedUndef`/`UndefinedFunction`, the MRO is cut at those classes. A renamed subclass of a known `Function` does not use the parent's `_print_X`. `_print_level` tracks recursion depth.
  - `Printer.order` property: raises `AttributeError` if the printer has no `order` setting.
  - `Printer._as_ordered_terms(expr, order)`: `'old'` uses `Basic._compare_pretty`. `'none'` keeps `expr.args` order. Anything else calls `expr.as_ordered_terms`.
  - `printer_context(printer, **kw)`: context manager that temporarily updates `printer._context`.
  - `print_function(cls)` / `_PrintFunction`: decorator that makes a wrapper's `__signature__` show the printer's settings as keyword-only arguments.
- `precedence.py`: `PRECEDENCE` (Lambda 1, Xor 10, Or 20, And 30, Relational 35, Add 40, Mul 50, Pow 60, Func 70, Not 100, Atom 1000, plus bitwise ops), `PRECEDENCE_VALUES`, `PRECEDENCE_FUNCTIONS`, `precedence(item)` and `precedence_traditional(item)` (the latter is used by LaTeX/pretty). `precedence` looks at `item.precedence`, then walks the MRO using `PRECEDENCE_FUNCTIONS` and `PRECEDENCE_VALUES`, and falls back to `Atom`. The `precedence_*` helpers handle negative `Mul`, `Rational` and `Integer`, `Float` and polys.
- `conventions.py`: `split_super_sub(text)` splits a symbol name into `(name, supers, subs)`, using `^`, `__` and `_`, and trailing digits count as subscripts. `requires_partial(expr)` decides whether to use ∂ or d.
- `defaults.py`: alias `DefaultPrinting = sympy.core._print_helpers.Printable`.
- `__init__.py`: public re-exports: `pretty`, `pprint`, `latex`, `print_latex`, `multiline_latex`, `mathml`, `python`, `pycode`, `ccode`, `fcode`, `cxxcode`, `glsl_code`, `rcode`, `jscode`, `julia_code`, `mathematica_code`, `octave_code`, `rust_code`, `maple_code`, `srepr`, `sstr`, `StrPrinter`, `TableForm`, `dotprint`, `preview`, `print_tree`, `print_gtk`, and the `print_*` variants.
  - `rust_code` is exported without a `print_` variant. `print_mathml` is the only MathML `print_` function.
  - `ccode`, `fcode` and `cxxcode` are imported from `codeprinter`, so they are the dispatching wrappers described below.

## Text and structural printers

- `str.py`: `StrPrinter` (`printmethod="_sympystr"`; settings `order`, `full_prec='auto'`, `sympy_integers`, `abbrev`, `perm_cyclic`, `min`, `max`), `sstr(expr, **settings)`, `StrReprPrinter` and `sstrrepr`. Has `parenthesize(item, level, strict)` and `stringify(args, sep, level)`, which use `precedence`. `StrPrinter` is the parent of `CodePrinter` and `PythonPrinter`.
- `repr.py`: `ReprPrinter` (`_sympyrepr`) and `srepr(expr)`. It produces `eval`-able constructor strings.
- `latex.py`: `LatexPrinter` (`_latex`). `latex(expr, **settings)`, `print_latex`, `multiline_latex`, `latex_escape`, `translate`, and the tables `greek_letters_set`, `tex_greek_dictionary` and `modifier_dict`.
  - Many settings, e.g. `mode`, `mul_symbol`, `fold_short_frac`, `itex`, `symbol_names`, `inv_trig_style`, `mat_delim`, `imaginary_unit`.
  - `mode` must be one of `plain`, `inline`, `equation`, `equation*`, otherwise `ValueError`.
  - `fold_short_frac` defaults to `None`, which becomes `True` when `mode='inline'`.
- `mathml.py`: `MathMLContentPrinter` (`_mathml_content`), `MathMLPresentationPrinter` (`_mathml_presentation`), shared base `MathMLPrinterBase`, `mathml(expr, printer='content'|'presentation', **settings)` and `print_mathml`. These produce XML via `xml.dom.minidom`.
- `pretty/`: `pretty.py` has `PrettyPrinter` (`_pretty`), `pretty`, `pretty_print`/`pprint` and `pager_print`. `stringpict.py` has `stringPict` and `prettyForm`, the 2D text blocks with baseline and binding. `pretty_symbology.py` holds the Unicode/ASCII symbol tables, `pretty_use_unicode`, `pretty_try_use_unicode`, `pretty_symbol` and `pretty_atom`.
  - `pretty()` sets the global Unicode flag temporarily from `use_unicode` and restores it in `finally`.
  - `imaginary_unit` must be a str (`TypeError`) and `'i'` or `'j'` (`ValueError`).
  - `pretty_print` prints and returns `None`.
- `python.py`: `PythonPrinter` and `python(expr)`, which emits symbol declarations plus an expression (`print_python`).
- `tableform.py`: `TableForm`, which renders 2D data as text or LaTeX.
- `tree.py`: `tree`, `print_tree`, `print_node` and `pprint_nodes`. `dot.py`: `dotprint`, `dotnode`, `dotedges`, `purestr` and `styleof` (Graphviz output).
- `preview.py`: `preview(expr, output='png', viewer=None, ...)` renders via `latex` and external tools (LaTeX, dvipng, a viewer). `gtk.py`: `print_gtk` (needs GTK and an external viewer).

## Code printers

- `codeprinter.py`: `CodePrinter(StrPrinter)` is the base for all language printers.
  - Defaults: `human=True`, `inline=False`, `error_on_reserved=False`, `reserved_word_suffix='_'`, `allow_unknown_functions=False`.
  - `doprint(expr, assign_to=None)`:
    - `assign_to` may be a str, a Basic, or a list/tuple. A list/tuple needs equal lengths or `ValueError`.
    - Any other type raises `TypeError`.
    - It wraps the expression in `Assignment` or `CodeBlock`.
    - Unsupported nodes go to `_print_not_supported`, which records them in `self._not_supported` and returns `str(expr)`.
    - `human=True` returns a single string. The string has comment lines for unsupported items (`// Not supported in <language>:`) and number-constant declarations in front.
    - `human=False` returns a tuple `(number_symbols_set, not_supported_set, code_str)`.
  - Subclasses must provide `_get_comment`, `_declare_number_const` and `_format_code`, plus the loop helpers. Base versions raise `NotImplementedError`.
  - `_print_Function` looks up `known_functions` (a str, or a list of `(condition, name)` pairs). If there is no entry it tries an inlined `_imp_` Lambda, then `_rewriteable_functions`, then `allow_unknown_functions`, and finally falls back to not-supported. It then also handles `Piecewise`, `Indexed` loops (`_doprint_loops`), `Assignment` and others.
  - `AssignmentError` is raised for a bad loop lhs. `requires` is a decorator for declaring needed headers or modules.
  - Top-level helpers `ccode`, `fcode`, `cxxcode`, `print_ccode` and `print_fcode` here dispatch to the printers in `c.py`, `fortran.py` and `cxx.py`. They take `standard=` and `assign_to=`.
- Language printers, each with a `printmethod` and a `language`, and a function `<lang>_code(expr, assign_to=None, **settings)`:
  - `c.py`: `C89CodePrinter`, `C99CodePrinter`, `C11CodePrinter`, with `c_code_printers` mapping standard names to classes.
  - `cxx.py`: `CXX98CodePrinter`, `CXX11CodePrinter`, `CXX17CodePrinter` (mixin `_CXXCodePrinterBase`), with `cxx_code_printers`.
  - `fortran.py`: `FCodePrinter`, which supports `source_format` `fixed`/`free` and `standard`.
  - `julia.py`, `octave.py`, `rust.py`, `rcode.py`, `jscode.py`, `glsl.py`, `maple.py`, `mathematica.py` (`MCodePrinter`, `mathematica_code`).
- Python/numeric printers:
  - `pycode.py`: `AbstractPythonCodePrinter`, `PythonCodePrinter`, `MpmathPrinter`, `SymPyPrinter` and `pycode(expr, **settings)`.
    - Defaults: `standard='python3'` (anything other than `python2`/`python3` gives `ValueError`), `precision=17`, `inline=True`, `fully_qualified_modules=True`, `user_functions`.
    - It tracks `module_imports`.
  - `numpy.py`: `NumPyPrinter`, `SciPyPrinter`, `CuPyPrinter`.
  - `lambdarepr.py`: `LambdaPrinter`, `NumExprPrinter`, `lambdarepr`.
  - `tensorflow.py`: `TensorflowPrinter`, `tensorflow_code`.
- Optional backends, which need the external package or the tests are skipped:
  - `aesaracode.py` (`AesaraPrinter`, `aesara_code`, `aesara_function`), `theanocode.py` (the same for Theano).
  - `llvmjitcode.py` (`LLVMJitPrinter`, `llvm_callable`, needs llvmlite).
- Deprecated shims: `ccode.py`, `fcode.py` and `cxxcode.py` emit `SymPyDeprecationWarning` on import and re-export from `c.py`, `fortran.py` and `cxx.py`.

## Users of this package

- `sympy/core/_print_helpers.py`: `Printable.__str__`/`__repr__` call `sstr(order=None)`, and `_repr_latex_` calls `latex`. This is the base class of `Basic`.
- `sympy/interactive/printing.py`: `init_printing` installs the printers. `sympy/utilities/lambdify.py` chooses `PythonCodePrinter`, `NumPyPrinter`, `MpmathPrinter`, `SciPyPrinter`, `CuPyPrinter`, `NumExprPrinter`, `TensorflowPrinter` or `SymPyPrinter` per module, and uses `lambdarepr`. `sympy/utilities/codegen.py` and `sympy/codegen/*` use the language printers and `Printer`. Many classes (physics.quantum, vector, matrices, polys, ...) define `_sympystr`, `_latex`, `_pretty` hooks or subclass printers.
- Code-printer classes live in `sympy.printing`. `sympy.codegen` AST nodes are printed through the `_print_<NodeName>` methods of `CodePrinter` subclasses.

## Invariants and gotchas

- Print sub-expressions with `self._print`, never `doprint`, `str()` or a fresh printer. Otherwise settings and the `mode` wrapping are lost.
- `str(expr)` and `repr(expr)` always use the default order, ignoring global settings.
- Settings are validated only through `_default_settings` keys. A new setting must be added there.
- Code printers keep per-call state (`_not_supported`, `_number_symbols`) that is reset at the end of `doprint`.
- Subclasses extend `_default_settings` with `dict(Parent._default_settings, ...)`. `precedence()` values are only meaningful for `StrPrinter`-derived printers.
- Method lookup is by class name via `_print_<Name>`. The `_print_Basic = _print_not_supported` style aliases in `CodePrinter` mean any unlisted type is reported as unsupported.

## Running tests

Tests are in `sympy/printing/tests/` (`test_<module>.py`) and `sympy/printing/pretty/tests/`. `pytest` is not installed in this environment, so use SymPy's runner:

```
./t python bin/test sympy/printing                    # whole package
./t python bin/test sympy/printing/tests/test_latex.py
./t python bin/test sympy/printing/tests/test_str.py -k test_Add
./t python bin/doctest sympy/printing                 # doctests
```

Optional-dependency tests (numpy, aesara, theano, tensorflow, llvmlite, cupy, gtk) are skipped when the package is missing. A run of `test_precedence.py` and `test_repr.py` passed (58 tests) in this environment.
