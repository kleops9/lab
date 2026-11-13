"""Characterization tests for ``_pytest.mark``."""
import pytest
from _pytest.config import UsageError
from _pytest.mark import KeywordMatcher
from _pytest.mark import MarkMatcher
from _pytest.mark import ParameterSet
from _pytest.mark.expression import Expression
from _pytest.mark.expression import ParseError
from _pytest.mark.structures import get_unpacked_marks
from _pytest.mark.structures import Mark
from _pytest.mark.structures import MarkGenerator
from _pytest.mark.structures import MarkDecorator
from _pytest.mark.structures import normalize_mark_list
from _pytest.mark.structures import store_mark
from _pytest.pytester import Pytester



mark = MarkGenerator(_ispytest=True)

# ---------------------------------------------------------------- expression


def ev(expr, *true_names):
    return Expression.compile(expr).evaluate(lambda n: n in true_names)


def test_expression_empty_is_false():
    assert ev("") is False
    assert ev("   ") is False


def test_expression_boolean_logic_and_precedence():
    assert ev("a", "a") is True
    assert ev("not a") is True
    assert ev("a or b and c", "a") is True  # and binds tighter than or
    assert ev("(a or b) and c", "a") is False
    assert ev("not not a", "a") is True
    assert ev("a and not b", "a") is True


def test_expression_idents_allow_odd_chars_and_keywords_like_constants():
    assert ev("a/b.c[1]-x+y:z\\q", "a/b.c[1]-x+y:z\\q")
    assert ev("True", "True")
    assert ev("None", "None")
    # keywords only recognised when the whole token matches
    assert ev("android", "android")


def test_expression_matcher_receives_raw_name():
    seen = []
    Expression.compile("foo and bar").evaluate(lambda n: seen.append(n) or True)
    assert seen == ["foo", "bar"]


def test_expression_short_circuits():
    seen = []
    Expression.compile("a and b").evaluate(lambda n: seen.append(n) or False)
    assert seen == ["a"]


@pytest.mark.parametrize(
    ("expr", "column", "msg"),
    [
        ("(", 2, "expected not OR left parenthesis OR identifier; got end of input"),
        (")", 1, "expected not OR left parenthesis OR identifier; got right parenthesis"),
        ("a b", 3, "expected end of input; got identifier"),
        ("a and", 6, "expected not OR left parenthesis OR identifier; got end of input"),
        ("(a", 3, "expected right parenthesis; got end of input"),
        ("a $", 3, 'unexpected character "$"'),
        ("not", 4, "expected not OR left parenthesis OR identifier; got end of input"),
        ("or", 1, "expected not OR left parenthesis OR identifier; got or"),
    ],
)
def test_expression_parse_errors(expr, column, msg):
    with pytest.raises(ParseError) as excinfo:
        Expression.compile(expr)
    assert excinfo.value.column == column
    assert excinfo.value.message == msg
    assert str(excinfo.value) == f"at column {column}: {msg}"


# ------------------------------------------------------------ Mark structures


def test_mark_generator_creates_decorators():
    deco = mark.characterization_custom
    assert isinstance(deco, MarkDecorator)
    assert deco.name == deco.markname == "characterization_custom"
    assert deco.args == ()
    assert deco.kwargs == {}


def test_mark_generator_rejects_underscore_names():
    with pytest.raises(AttributeError, match="must NOT start with underscore"):
        pytest.mark._private


def test_mark_decorator_on_function_and_class_stores_mark():
    def f():
        pass

    class C:
        pass

    deco = mark.foo
    assert deco(f) is f
    assert deco(C) is C
    assert [m.name for m in f.pytestmark] == ["foo"]
    assert [m.name for m in C.pytestmark] == ["foo"]


def test_mark_decorator_call_with_args_returns_new_decorator():
    deco = mark.foo(1, 2, a=3)
    assert isinstance(deco, MarkDecorator)
    assert deco.args == (1, 2)
    assert deco.kwargs == {"a": 3}
    # chained args are appended, kwargs merged
    chained = deco(4, b=5)
    assert chained.args == (1, 2, 4)
    assert chained.kwargs == {"a": 3, "b": 5}
    assert mark.foo.args == ()


def test_mark_decorator_with_kwargs_and_function_does_not_decorate():
    def f():
        pass

    result = mark.foo(f, x=1)
    assert isinstance(result, MarkDecorator)
    assert not hasattr(f, "pytestmark")
    assert result.args == (f,)


def test_mark_decorator_lambda_is_not_decorated():
    result = mark.foo(lambda: None)
    assert isinstance(result, MarkDecorator)
    assert len(result.args) == 1


def test_with_args_accepts_a_sole_callable():
    def f():
        pass

    deco = mark.foo.with_args(f)
    assert deco.args == (f,)
    assert not hasattr(f, "pytestmark")


def test_stacked_marks_apply_bottom_up():
    @mark.a
    @mark.b
    def f():
        pass

    assert [m.name for m in f.pytestmark] == ["b", "a"]


def test_mark_is_frozen_and_combined_with():
    m1 = Mark("x", (1,), {"a": 1}, _ispytest=True)
    m2 = Mark("x", (2,), {"a": 2, "b": 3}, _ispytest=True)
    combined = m1.combined_with(m2)
    assert combined.args == (1, 2)
    assert combined.kwargs == {"a": 2, "b": 3}
    with pytest.raises(Exception):
        m1.name = "y"  # type: ignore[misc]
    with pytest.raises(AssertionError):
        m1.combined_with(Mark("other", (), {}, _ispytest=True))


def test_mark_constructor_requires_ispytest():
    with pytest.warns(pytest.PytestDeprecationWarning):
        Mark("x", (), {})


def test_parametrize_ids_source_tracking():
    with_ids = Mark("parametrize", ("a", [1]), {"ids": ["i"]}, _ispytest=True)
    without = Mark("parametrize", ("a", [1]), {}, _ispytest=True)
    assert with_ids._has_param_ids()
    assert not without._has_param_ids()
    assert without.combined_with(with_ids)._param_ids_from is with_ids
    assert with_ids.combined_with(without)._param_ids_from is with_ids
    assert without.combined_with(without)._param_ids_from is None


def test_get_unpacked_marks_and_normalize():
    class Obj:
        pass

    assert list(get_unpacked_marks(Obj)) == []
    m = Mark("x", (), {}, _ispytest=True)
    Obj.pytestmark = mark.x  # single, non-list value
    assert [mk.name for mk in get_unpacked_marks(Obj)] == ["x"]
    assert list(normalize_mark_list([m, mark.y])) [0] is m
    with pytest.raises(TypeError, match="got 'oops' instead of Mark"):
        list(normalize_mark_list(["oops"]))


def test_store_mark_does_not_mutate_borrowed_list():
    class Base:
        pytestmark = [mark.a.mark]

    class Child(Base):
        pass

    store_mark(Child, mark.b.mark)
    assert [m.name for m in Base.pytestmark] == ["a"]
    assert [m.name for m in Child.pytestmark] == ["a", "b"]


# ------------------------------------------------------------- ParameterSet


def test_parameterset_param():
    ps = ParameterSet.param(1, 2, marks=mark.x, id="myéid")
    assert ps.values == (1, 2)
    assert [m.name for m in ps.marks] == ["x"]
    assert ps.id == "my\\xe9id"  # ascii-escaped
    assert ParameterSet.param(1).marks == ()
    with pytest.raises(TypeError):
        ParameterSet.param(1, id=5)  # type: ignore[arg-type]


def test_parameterset_extract_from():
    ps = ParameterSet.param(1)
    assert ParameterSet.extract_from(ps) is ps
    assert ParameterSet.extract_from((1, 2)).values == (1, 2)
    assert ParameterSet.extract_from((1, 2), force_tuple=True).values == ((1, 2),)
    assert ParameterSet.extract_from(5, force_tuple=True).values == (5,)
    # non-sequence without force_tuple is stored as-is (known to be broken)
    assert ParameterSet.extract_from(5).values == 5


def test_parse_parametrize_args():
    parse = ParameterSet._parse_parametrize_args
    assert parse("a, b ,", []) == (["a", "b"], False)
    assert parse("a", []) == (["a"], True)
    assert parse(("a",), []) == (("a",), False)


# ------------------------------------------------- Matchers and plugin hooks


def test_marker_matcher_and_keyword_matcher_call():
    assert KeywordMatcher({"TestFoo", "bar"})("foo") is True
    assert KeywordMatcher({"TestFoo"})("baz") is False
    assert MarkMatcher({"a"})("a") is True
    assert MarkMatcher({"a"})("A") is False  # exact, case-sensitive


def test_dash_k_and_dash_m_selection(pytester: Pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.slow
        def test_one(): pass

        @pytest.mark.fast
        def test_two(): pass

        class TestKlass:
            def test_three(self): pass

        def test_four():
            pass
        test_four.extra = 1
        """
    )
    pytester.makeini("[pytest]\nmarkers =\n    slow: slow ones\n    fast(x): fast ones")

    def run(*args):
        res = pytester.runpytest(*args)
        res.assert_outcomes(passed=len(res.parseoutcomes()) and res.parseoutcomes()["passed"])
        return res.parseoutcomes()

    assert run("-m", "slow")["passed"] == 1
    assert run("-m", "slow or fast")["passed"] == 2
    assert run("-m", "not slow")["passed"] == 3
    assert run("-k", "klass")["passed"] == 1  # case-insensitive, via parent
    assert run("-k", "slow")["passed"] == 1  # marker names count as keywords
    assert run("-k", "extra")["passed"] == 1  # function attributes count
    assert run("-k", "not test_one and not test_two")["passed"] == 2
    res = pytester.runpytest("-m", "slow")
    res.stdout.fnmatch_lines(["*3 deselected*"])


def test_bad_expressions_are_usage_errors(pytester: Pytester):
    pytester.makepyfile("def test_a(): pass")
    res = pytester.runpytest("-m", "a b")
    assert res.ret == pytest.ExitCode.USAGE_ERROR
    res.stderr.fnmatch_lines(
        ["*Wrong expression passed to '-m': a b: at column 3: expected end of input*"]
    )
    res = pytester.runpytest("-k", "(")
    assert res.ret == pytest.ExitCode.USAGE_ERROR
    res.stderr.fnmatch_lines(["*Wrong expression passed to '-k': (: at column 2*"])


def test_unknown_mark_warns_and_strict_markers_fails(pytester: Pytester):
    pytester.makepyfile(
        """
        import pytest
        @pytest.mark.unregistered
        def test_a(): pass
        """
    )
    res = pytester.runpytest_subprocess()
    res.assert_outcomes(passed=1, warnings=1)
    res.stdout.fnmatch_lines(["*PytestUnknownMarkWarning: Unknown pytest.mark.unregistered*"])
    res = pytester.runpytest_subprocess("--strict-markers")
    assert res.ret != 0
    res.stdout.fnmatch_lines(["*'unregistered' not found in `markers` configuration option*"])


def test_misspelled_parametrize_fails(pytester: Pytester):
    pytester.makepyfile(
        """
        import pytest
        @pytest.mark.parametrise("a", [1])
        def test_a(a): pass
        """
    )
    res = pytester.runpytest()
    res.stdout.fnmatch_lines(["*Unknown 'parametrise' mark, did you mean 'parametrize'?*"])


@pytest.mark.parametrize(
    ("option", "outcomes"),
    [("skip", {"skipped": 1}), ("xfail", {"xfailed": 1})],
)
def test_empty_parameterset_option(pytester: Pytester, option, outcomes):
    pytester.makeini(f"[pytest]\nempty_parameter_set_mark = {option}")
    pytester.makepyfile(
        """
        import pytest
        @pytest.mark.parametrize("a", [])
        def test_a(a): pass
        """
    )
    pytester.runpytest().assert_outcomes(**outcomes)


def test_empty_parameterset_fail_at_collect_and_invalid(pytester: Pytester):
    pytester.makepyfile(
        """
        import pytest
        @pytest.mark.parametrize("a", [])
        def test_a(a): pass
        """
    )
    pytester.makeini("[pytest]\nempty_parameter_set_mark = fail_at_collect")
    res = pytester.runpytest()
    res.stdout.fnmatch_lines(["*Empty parameter set in 'test_a' at line*"])
    assert res.ret == pytest.ExitCode.INTERRUPTED
    pytester.makeini("[pytest]\nempty_parameter_set_mark = bogus")
    res = pytester.runpytest()
    assert res.ret == pytest.ExitCode.USAGE_ERROR
    res.stderr.fnmatch_lines(["*empty_parameter_set_mark must be one of*"])


def test_parametrize_count_mismatch_fails(pytester: Pytester):
    pytester.makepyfile(
        """
        import pytest
        @pytest.mark.parametrize("a,b", [(1, 2), (3,)])
        def test_a(a, b): pass
        """
    )
    res = pytester.runpytest()
    res.stdout.fnmatch_lines(['*in "parametrize" the number of names (2):*'])


def test_markers_option_lists_registered_markers(pytester: Pytester):
    pytester.makeini("[pytest]\nmarkers =\n    mine(x): my marker")
    res = pytester.runpytest("--markers")
    assert res.ret == 0
    res.stdout.fnmatch_lines(["@pytest.mark.mine(x): my marker", "@pytest.mark.skip*"])


def test_usage_error_type_is_importable():
    assert issubclass(UsageError, Exception)
