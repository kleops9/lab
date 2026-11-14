"""Characterization tests for sympy.printing: record current behaviour."""
from sympy import (Symbol, symbols, Rational, Float, Integral, Matrix, Eq,
                   Piecewise, Function, sin, sqrt, pi, oo, S)
from sympy.printing import (sstr, srepr, latex, pretty, ccode, fcode, pycode,
                            jscode, rust_code, julia_code, octave_code,
                            mathematica_code, maple_code, rcode, glsl_code,
                            mathml, python, print_tree, dotprint)
from sympy.printing.lambdarepr import lambdarepr
from sympy.printing.precedence import precedence
from sympy.printing.str import StrPrinter
from sympy.printing.latex import LatexPrinter

x, y = symbols('x y')


def test_sstr_basic():
    assert sstr(x**2 + y/2) == 'x**2 + y/2'
    assert sstr(Rational(1, 3)) == '1/3'
    assert sstr(Eq(x, 1)) == 'Eq(x, 1)'
    assert sstr(Matrix([[1, x]])) == 'Matrix([[1, x]])'
    assert sstr(1.5*x) == '1.5*x'


def test_sstr_containers_and_strings():
    # strings inside containers are printed without quotes
    assert sstr([x, "a"]) == '[x, a]'


def test_sstr_full_prec():
    assert sstr(Float(1.5), full_prec=True) == '1.50000000000000'
    assert sstr(Float(1.5), full_prec=False) == '1.5'


def test_str_printer_class():
    assert StrPrinter().doprint(x + 1) == 'x + 1'
    assert StrPrinter({'order': None}).doprint(x/y) == 'x/y'


def test_srepr():
    assert srepr(x + 1) == "Add(Symbol('x'), Integer(1))"
    assert srepr([x]) == "[Symbol('x')]"
    assert srepr(Matrix([[1]])) == "MutableDenseMatrix([[Integer(1)]])"


def test_latex_basic():
    assert latex(Rational(1, 2)*x**2) == r'\frac{x^{2}}{2}'
    assert latex(sqrt(x)) == r'\sqrt{x}'
    assert latex(pi) == r'\pi'
    assert latex(oo) == r'\infty'
    assert latex(x <= y) == r'x \leq y'
    assert latex(Symbol('alpha_1')) == r'\alpha_{1}'
    assert latex(Integral(x, (x, 0, 1))) == r'\int\limits_{0}^{1} x\, dx'


def test_latex_matrix():
    assert latex(Matrix([[1, 2], [3, 4]])) == \
        r'\left[\begin{matrix}1 & 2\\3 & 4\end{matrix}\right]'


def test_latex_modes():
    assert latex(x, mode='inline') == '$x$'
    assert latex(x**2, mode='equation') == \
        r'\begin{equation}x^{2}\end{equation}'


def test_latex_fractions_options():
    assert latex(x/y, fold_short_frac=True) == 'x / y'
    assert latex(1/x, fold_short_frac=True) == '1 / x'
    assert latex(x/y, long_frac_ratio=1) == r'\frac{x}{y}'
    assert LatexPrinter().doprint(x) == 'x'


def test_pretty_ascii():
    assert pretty(Matrix([[1, 2]]), use_unicode=False) == '[1  2]'
    assert pretty(x**2, use_unicode=False) == ' 2\nx '
    assert pretty(sqrt(x), use_unicode=False) == '  ___\n\\/ x '


def test_pretty_unicode_integral():
    assert pretty(Integral(x, x), use_unicode=True) == \
        '⌠     \n⎮ x dx\n⌡     '


def test_pretty_fraction_ascii():
    assert pretty(x**2/y, use_unicode=False) == ' 2\nx \n--\ny '


def test_ccode():
    assert ccode(x**2) == 'pow(x, 2)'
    assert ccode(x, assign_to='y') == 'y = x;'
    assert ccode(Piecewise((x, x > 0), (0, True)), standard='C99') == \
        '((x > 0) ? (\n   x\n)\n: (\n   0\n))'


def test_ccode_unknown_function():
    f = Function('f')
    assert ccode(f(x)) == '// Not supported in C:\n// f\nf(x)'
    assert ccode(f(x), allow_unknown_functions=True) == 'f(x)'


def test_fcode():
    assert fcode(x**2) == '      x**2'
    assert fcode(x**2 + 1, source_format='free') == 'x**2 + 1'
    assert fcode(Function('f')(x)) == \
        'C     Not supported in Fortran:\nC     f\n      f(x)'


def test_pycode():
    assert pycode(sin(x) + 1) == 'math.sin(x) + 1'
    assert pycode(Piecewise((x, x > 0), (0, True))) == \
        '((x) if (x > 0) else (0))'


def test_other_code_printers():
    assert jscode(x**2) == 'Math.pow(x, 2)'
    assert rust_code(x**2) == 'x.powi(2)'
    assert julia_code(x**2) == 'x .^ 2' or julia_code(x**2) == 'x.^2'
    assert octave_code(x**2) == 'x .^ 2' or octave_code(x**2) == 'x.^2'
    assert mathematica_code(sin(x)) == 'Sin[x]'
    assert maple_code(x**2) == 'x^2'
    assert rcode(x**2) == 'x^2'
    assert glsl_code(x**2) == 'pow(x, 2.0)'


def test_lambdarepr_and_python():
    assert lambdarepr(x + 1) == 'x + 1'
    assert python(x + 1) == "x = Symbol('x')\ne = x + 1"


def test_mathml():
    assert mathml(x) == '<ci>x</ci>'
    assert mathml(x + 1, printer='presentation') == \
        '<mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow>'


def test_precedence():
    assert precedence(x + y) == 40
    assert precedence(x*y) == 50
    assert precedence(x**y) == 60
    assert precedence(S(1)) == 1000


def test_tree_and_dot():
    assert print_tree(x + 1, assumptions=False) is None
    d = dotprint(x + 1)
    assert d.startswith('digraph{')
    assert 'Symbol' in d
