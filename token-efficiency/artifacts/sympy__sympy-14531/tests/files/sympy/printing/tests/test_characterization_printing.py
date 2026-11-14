from sympy import (Rational, Float, Matrix, Eq, Limit, Integral, sin,
                   sqrt, Piecewise, srepr, sstr, pretty, latex, ccode, fcode,
                   python, mathml, jscode, rcode, julia_code, octave_code)
from sympy.printing.printer import Printer
from sympy.printing.str import StrPrinter
from sympy.abc import x, y


def test_sstr():
    assert sstr(Rational(1, 2)*x) == 'x/2'
    assert sstr(Eq(x, y)) == 'Eq(x, y)'
    assert sstr(Matrix([[1, 2], [3, 4]])) == 'Matrix([\n[1, 2],\n[3, 4]])'
    assert sstr(sqrt(x)) == 'sqrt(x)'
    assert sstr(Float(1.5, 5)) == '1.5000'
    assert sstr({x: 1}) == '{x: 1}'
    assert sstr(Limit(x, x, 0)) == 'Limit(x, x, 0)'
    assert str(x + y) == 'x + y'
    assert repr(x + y) == 'x + y'


def test_srepr():
    assert srepr(x + 1) == "Add(Symbol('x'), Integer(1))"


def test_pretty_ascii_and_unicode():
    assert pretty(x**2/y, use_unicode=False) == ' 2\nx \n--\ny '
    assert pretty(sqrt(x), use_unicode=True) == u'√x'
    assert pretty(Matrix([[1, 2]]), use_unicode=False) == '[1  2]'


def test_latex():
    assert latex(Integral(x**2, (x, 0, 1))) == r'\int_{0}^{1} x^{2}\, dx'
    assert latex(Matrix([[1, 2], [3, 4]])) == \
        r'\left[\begin{matrix}1 & 2\\3 & 4\end{matrix}\right]'
    assert latex(x/y) == r'\frac{x}{y}'
    assert latex(Rational(1, 2)) == r'\frac{1}{2}'
    assert latex(x**2, mode='inline') == '$x^{2}$'


def test_code_printers():
    assert ccode(sin(x) + x**2) == 'pow(x, 2) + sin(x)'
    assert ccode(x, assign_to='y') == 'y = x;'
    assert ccode(Piecewise((x, x > 0), (0, True)), standard='c99') == \
        '((x > 0) ? (\n   x\n)\n: (\n   0\n))'
    assert fcode(x**2 + 1).strip() == 'x**2 + 1'
    assert fcode(x**2 + 1, source_format='free') == 'x**2 + 1'
    assert jscode(x**2) == 'Math.pow(x, 2)'
    assert rcode(x**2) == 'x^2'
    assert julia_code(x**2) == 'x.^2'
    assert octave_code(x**2) == 'x.^2'


def test_python_and_mathml():
    assert python(x + 1) == "x = Symbol('x')\ne = x + 1"
    assert mathml(x + y) == '<apply><plus/><ci>x</ci><ci>y</ci></apply>'


def test_printer_classes():
    assert issubclass(StrPrinter, Printer)
    assert StrPrinter().doprint(x + y) == 'x + y'
