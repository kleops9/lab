import sys
from io import StringIO

from sympy import (Symbol, symbols, Rational, sin, Abs, Integral, pi, Matrix,
                   Eq, sqrt, Piecewise, Function, S, Lambda)
from sympy.printing import (sstr, srepr, latex, pretty, ccode, fcode, jscode,
                            julia_code, octave_code, rust_code, mathml, python,
                            pycode, print_ccode, pprint, rcode, glsl_code)
from sympy.printing.printer import Printer
from sympy.printing.str import StrPrinter
from sympy.printing.latex import LatexPrinter
from sympy.printing.ccode import C99CodePrinter
from sympy.printing.precedence import precedence, PRECEDENCE
from sympy.printing.codeprinter import CodePrinter
from sympy.utilities.pytest import raises

x, y, z = symbols('x y z')


def test_str_basic():
    assert sstr(x**2 + 1/y) == 'x**2 + 1/y'
    assert str(Rational(1, 2)) == '1/2'
    assert sstr([x, y]) == '[x, y]'
    assert sstr({x: 1}) == '{x: 1}'
    assert sstr(Eq(x, y)) == 'Eq(x, y)'
    assert sstr(Matrix([[1, 2]])) == 'Matrix([[1, 2]])'
    assert sstr(S.Infinity) == 'oo'
    assert sstr(sqrt(x)) == 'sqrt(x)'
    assert sstr(x - y) == 'x - y'
    assert sstr(-x) == '-x'


def test_str_order_and_settings():
    expr = 1 + x + x**2
    assert sstr(expr) == 'x**2 + x + 1'
    assert sstr(expr, order='rev-lex') == '1 + x + x**2'
    assert sstr(x/y, order='none') == 'x/y'
    assert sstr(S(1.5)) == '1.50000000000000'
    assert sstr(S(1.5), full_prec=False) == '1.5'
    assert sstr(x**Rational(1, 3), sympy_integers=True) == 'x**(S(1)/3)'


def test_srepr():
    assert srepr(x + 1) == "Add(Symbol('x'), Integer(1))"
    assert srepr(Rational(1, 2)) == 'Rational(1, 2)'
    assert srepr([x]) == "[Symbol('x')]"
    assert srepr(Symbol('x', real=True)) == "Symbol('x', real=True)"
    assert srepr(x**2) == "Pow(Symbol('x'), Integer(2))"


def test_latex():
    assert latex(Integral(x, x)) == r'\int x\, dx'
    assert latex(x/y) == r'\frac{x}{y}'
    assert latex(x**2) == 'x^{2}'
    assert latex(sqrt(x)) == r'\sqrt{x}'
    assert latex(pi) == r'\pi'
    assert latex(Symbol('alpha')) == r'\alpha'
    assert latex(Symbol('x_1')) == 'x_{1}'
    assert latex(Rational(1, 2)) == r'\frac{1}{2}'
    assert latex(Rational(1, 2), fold_short_frac=True) == '1 / 2'
    assert latex(x, mode='inline') == '$x$'
    assert latex(x, mode='equation') == '\\begin{equation}x\\end{equation}'
    assert latex(Matrix([[1, 2], [3, 4]])) == \
        r'\left[\begin{matrix}1 & 2\\3 & 4\end{matrix}\right]'
    assert latex(sin(x)) == r'\sin{\left(x \right)}'
    assert latex(sin(x), fold_func_brackets=True) == r'\sin {x}'
    assert latex(Abs(x)) == r'\left|{x}\right|'
    assert LatexPrinter().doprint(x) == 'x'


def test_latex_symbol_names():
    assert latex(x, symbol_names={x: 'foo'}) == 'foo'
    assert latex(2*x*y, mul_symbol='dot') == r'2 \cdot x \cdot y'


def test_pretty():
    assert pretty(x/y, use_unicode=False) == 'x\n-\ny'
    assert pretty(x**2, use_unicode=False) == ' 2\nx '
    assert pretty(x + y, use_unicode=False) == 'x + y'
    assert pretty(pi, use_unicode=False) == 'pi'
    assert pretty(sqrt(x), use_unicode=False) == '  ___\n\\/ x '


def test_pprint():
    old, sys.stdout = sys.stdout, StringIO()
    try:
        pprint(x + y, use_unicode=False)
        assert sys.stdout.getvalue() == 'x + y\n'
    finally:
        sys.stdout = old


def test_ccode():
    assert ccode(sin(x)) == 'sin(x)'
    assert ccode(x**2) == 'pow(x, 2)'
    assert ccode(Abs(x)) == 'fabs(x)'
    assert ccode(pi) == 'M_PI'
    assert ccode(Rational(1, 3)) == '1.0/3.0'
    assert ccode(x, assign_to='y') == 'y = x;'
    assert ccode(sqrt(x)) == 'sqrt(x)'
    assert ccode(Piecewise((x, x < 1), (2, True))) == \
        '((x < 1) ? (\n   x\n)\n: (\n   2\n))'
    assert ccode(Matrix([x, y]), assign_to='A') == 'A[0] = x;\nA[1] = y;'
    assert ccode(Function('f')(x), user_functions={'f': 'g'}) == 'g(x)'


def test_ccode_print():
    old, sys.stdout = sys.stdout, StringIO()
    try:
        print_ccode(x)
        assert sys.stdout.getvalue() == 'x\n'
    finally:
        sys.stdout = old


def test_ccode_errors_and_unsupported():
    raises(TypeError, lambda: ccode(x, assign_to=1))
    assert issubclass(C99CodePrinter, CodePrinter)
    assert ccode(Function('f')(x)) == '// Not supported in C:\n// f\nf(x)'


def test_other_code_printers():
    assert fcode(x**2) == '      x**2'
    assert fcode(x**2, source_format='free') == 'x**2'
    assert jscode(x**2) == 'Math.pow(x, 2)'
    assert julia_code(x**2) == 'x.^2'
    assert octave_code(x**2) == 'x.^2'
    assert rust_code(sin(x)) == 'x.sin()'
    assert rcode(x**2) == 'x^2'
    assert glsl_code(x**2) == 'pow(x, 2.0)'
    assert julia_code(Matrix([[1, 2]])) == '[1 2]'
    assert octave_code(Matrix([[1, 2]])) == '[1 2]'


def test_pycode_and_python():
    assert pycode(Abs(x)) == 'abs(x)'
    assert pycode(sqrt(x)) == 'sqrt(x)'
    assert pycode(x**2) == 'x**2'
    assert python(x) == "x = Symbol('x')\ne = x"
    assert python(x + y) == "x = Symbol('x')\ny = Symbol('y')\ne = x + y"


def test_mathml():
    assert mathml(x) == '<ci>x</ci>'
    assert mathml(x, printer='presentation') == '<mi>x</mi>'


def test_precedence():
    assert precedence(x) == PRECEDENCE['Atom']
    assert precedence(x + y) == PRECEDENCE['Add']
    assert precedence(x * y) == PRECEDENCE['Mul']
    assert precedence(x ** y) == PRECEDENCE['Pow']
    assert precedence(5) == PRECEDENCE['Atom']
    assert PRECEDENCE['Add'] < PRECEDENCE['Mul'] < PRECEDENCE['Pow']


def test_printer_dispatch_and_settings():
    class P(Printer):
        printmethod = '_foo'

        def _print_Symbol(self, e):
            return 'SYM_' + e.name

        def emptyPrinter(self, e):
            return 'EMPTY'
    assert P().doprint(x) == 'SYM_x'
    assert P().doprint(x + 1) == 'EMPTY'
    raises(TypeError, lambda: StrPrinter({'bogus': 1}))
    assert StrPrinter({'order': 'none'})._settings['order'] == 'none'


def test_custom_print_method():
    class A(object):
        def _sympystr(self, printer):
            return 'custom'
    assert sstr(A()) == 'custom'
    assert sstr([A()]) == '[custom]'


def test_function_printing():
    f = Function('f')
    assert sstr(f(x, y)) == 'f(x, y)'
    assert sstr(Lambda(x, x**2)) == 'Lambda(x, x**2)'
    assert latex(f(x)) == r'f{\left(x \right)}'
