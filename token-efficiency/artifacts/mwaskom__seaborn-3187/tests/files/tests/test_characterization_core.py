import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import seaborn as sns
from seaborn import algorithms as alg
from seaborn import utils
from seaborn.palettes import color_palette
from seaborn._core.rules import VarType, variable_type, categorical_order
from seaborn._core.groupby import GroupBy
from seaborn._core.data import PlotData
from seaborn._core.properties import Coordinate
from seaborn._core.scales import Continuous, Nominal, Temporal
from seaborn._core.moves import Dodge, Jitter, Shift, Stack
from seaborn._core.plot import Plot
import seaborn.objects as so


@pytest.fixture(autouse=True)
def close_figs():
    yield
    plt.close("all")


# ---- rules ----

def test_variable_type_basic():
    assert variable_type(pd.Series([1, 2, 3])) == "numeric"
    assert variable_type(pd.Series(["a", "b"])) == "categorical"
    assert variable_type(pd.Series(pd.to_datetime(["2020-01-01"]))) == "datetime"
    assert variable_type(pd.Series([], dtype=float)) == "numeric"
    assert variable_type(pd.Series([np.nan, np.nan])) == "numeric"
    assert variable_type(pd.Series(["a"], dtype="category")) == "categorical"


def test_variable_type_flags():
    assert variable_type(pd.Series([0, 1])) == "numeric"
    assert variable_type(pd.Series([0, 1]), boolean_type="categorical") == "categorical"
    assert variable_type(pd.Series([True, False])) == "numeric"
    assert variable_type(pd.Series([1, 0, np.nan])) == "numeric"
    assert VarType("numeric") == "numeric"
    with pytest.raises(AssertionError):
        VarType("bogus")


def test_categorical_order():
    s = pd.Series(["b", "a", "b", "c"])
    assert categorical_order(s) == ["b", "a", "c"]
    assert categorical_order(s, ["c", "a"]) == ["c", "a"]
    assert categorical_order(pd.Series([3, 1, 2, 1])) == [1, 2, 3]
    cat = pd.Series(pd.Categorical(["x", "y"], categories=["y", "x", "z"]))
    assert categorical_order(cat) == ["y", "x", "z"]
    assert categorical_order(pd.Series([1, np.nan, 2])) == [1, 2]


# ---- GroupBy ----

def test_groupby_apply_and_order():
    df = pd.DataFrame({"g": ["b", "a", "b"], "x": [1, 2, 3], "y": [4, 5, 6]})
    gb = GroupBy(["g"])
    out = gb.agg(df, {"x": "sum"})
    assert out.shape[0] == 2
    assert dict(zip(out["g"], out["x"])) == {"a": 2, "b": 4}
    out = gb.apply(df, lambda d: d.assign(x=d["x"].max()))
    assert sorted(out["x"]) == [2, 3, 3]


def test_groupby_ordered_dict_and_errors():
    df = pd.DataFrame({"g": ["b", "a"], "x": [1, 2]})
    out = GroupBy({"g": ["b", "a", "z"]}).agg(df, {"x": "sum"})
    assert list(out["g"]) == ["b", "a", "z"]
    assert out["x"].isna().tolist() == [False, False, True]
    with pytest.raises(ValueError):
        GroupBy([])


def test_groupby_no_matching_columns_agg_raises():
    df = pd.DataFrame({"x": [1, 2, 3]})
    with pytest.raises(ValueError, match="No grouping variables"):
        GroupBy(["missing"]).agg(df, {"x": "mean"})
    out = GroupBy(["missing"]).apply(df, lambda d: d.head(1))
    assert out["x"].tolist() == [1]


# ---- PlotData ----

def test_plotdata_from_vars_and_frame():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    pd_ = PlotData(df, {"x": "a", "y": "b", "color": [5, 6]})
    assert list(pd_.frame.columns) == ["x", "y", "color"]
    assert pd_.names == {"x": "a", "y": "b", "color": None}
    assert pd_.frame["color"].tolist() == [5, 6]
    assert len(pd_.ids) == 3
    assert "x" in pd_ and "z" not in pd_


def test_plotdata_join_and_errors():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    base = PlotData(df, {"x": "a"})
    joined = base.join(None, {"y": "b"})
    assert list(joined.frame.columns) == ["x", "y"]
    over = base.join(None, {"x": "b"})
    assert over.frame["x"].tolist() == [3, 4]
    with pytest.raises(ValueError):
        PlotData(df, {"x": "nope"})
    with pytest.raises(ValueError):
        PlotData(None, {"x": "a"})


def test_plotdata_none_data_and_index_variable():
    s = pd.Series([1, 2, 3], name="s")
    d = PlotData(None, {"x": s})
    assert d.names["x"] == "s"
    assert d.frame["x"].tolist() == [1, 2, 3]
    assert PlotData(None, {}).frame.empty


# ---- scales ----

def test_continuous_scale_setup():
    s = pd.Series([1.0, 2.0, 3.0], name="x")
    sc = Continuous()._setup(s, Coordinate())
    np.testing.assert_allclose(sc(s), [1, 2, 3])
    sc = Continuous(trans="log")._setup(s, Coordinate())
    np.testing.assert_allclose(sc(s), np.log10(s))


def test_continuous_tick_label_methods_return_new():
    c = Continuous()
    c2 = c.tick(count=3)
    assert c2 is not c and c2._tick_params["count"] == 3
    assert c._tick_params is None
    assert c.label(like="{x:.1f}")._label_params["like"] == "{x:.1f}"
    with pytest.raises(ValueError):
        Continuous(trans="nonsense")._setup(pd.Series([1.0]), Coordinate())


def test_continuous_with_prop_normalizes():
    from seaborn._core.properties import Alpha
    s = pd.Series([0.0, 5.0, 10.0])
    sc = Continuous()._setup(s, Alpha())
    out = sc(s)
    assert out[0] == pytest.approx(0.95 * 0 + 0.3) or out[0] < out[-1]
    assert np.all(np.diff(out) > 0)


def test_nominal_scale_maps_to_integer_positions():
    s = pd.Series(["b", "a", "b", "c"], name="x")
    fig, ax = plt.subplots()
    sc = Nominal()._setup(s, Coordinate(), ax.xaxis)
    assert sc(s).tolist() == [0, 1, 0, 2]
    fig, ax = plt.subplots()
    sc = Nominal(order=["c", "b", "a"])._setup(s, Coordinate(), ax.xaxis)
    assert sc(s).tolist() == [1, 2, 1, 0]


def test_temporal_scale_converts_to_float():
    s = pd.Series(pd.to_datetime(["2020-01-01", "2020-01-02"]))
    sc = Temporal()._setup(s, Coordinate())
    out = sc(s)
    assert out[1] - out[0] == pytest.approx(1.0)


# ---- moves ----

def _move_df():
    return pd.DataFrame({"x": [0., 0., 1.], "y": [1., 2., 3.],
                         "color": ["a", "b", "a"], "width": [.8, .8, .8]})


def test_dodge_splits_width():
    df = _move_df()
    gb = GroupBy(["x", "color"])
    out = Dodge()(df, gb, "x", {})
    assert out["width"].tolist() == pytest.approx([.4, .4, .4])
    assert out["x"].tolist() == pytest.approx([-.2, .2, .8])


def test_jitter_zero_and_shift_stack():
    df = _move_df()
    gb = GroupBy(["color"])
    same = Jitter(width=0)(df.copy(), gb, "x", {})
    assert same["x"].tolist() == df["x"].tolist()
    out = Shift(x=1, y=2)(df.copy(), gb, "x", {})
    assert out["x"].tolist() == [1, 1, 2]
    assert out["y"].tolist() == [3, 4, 5]
    out = Stack()(df.assign(baseline=0.), GroupBy(["color"]), "x", {})
    assert out.loc[df["x"] == 0, "y"].tolist() == [1, 3]


# ---- Plot ----

def test_plot_is_immutable_chain():
    p = Plot()
    p2 = p.add(so.Dot())
    assert p2 is not p
    assert p._layers == [] and len(p2._layers) == 1


def test_plot_basic_pipeline_and_figure():
    df = pd.DataFrame({"x": [1, 2, 3], "y": [3, 1, 2], "g": list("aab")})
    p = Plot(df, x="x", y="y", color="g").add(so.Dot()).label(x="X")
    fig = p.plot()._figure
    ax = fig.axes[0]
    assert ax.get_xlabel() == "X"
    assert ax.get_ylabel() == "y"
    assert len(ax.collections) >= 1


def test_plot_facet_and_pair():
    df = pd.DataFrame({"x": [1, 2, 3, 4], "y": [3, 1, 2, 4], "g": list("aabb")})
    p = Plot(df, x="x", y="y").facet("g").add(so.Dot()).plot()
    assert len(p._figure.axes) == 2
    p = Plot(df, y="y").pair(x=["x", "y"]).add(so.Dot()).plot()
    assert len(p._figure.axes) == 2


def test_plot_errors():
    df = pd.DataFrame({"x": [1, 2]})
    with pytest.raises(TypeError):
        Plot(df, "x", "x", "x")
    with pytest.raises(TypeError):
        Plot().add("notamark")
    with pytest.raises(ValueError):
        Plot(df, x="nope").add(so.Dot()).plot()


def test_plot_scale_and_limit():
    df = pd.DataFrame({"x": [1, 2, 3], "y": [1, 2, 3]})
    p = Plot(df, x="x", y="y").add(so.Dot()).scale(x="log").limit(y=(0, 10)).plot()
    ax = p._figure.axes[0]
    assert ax.get_xscale() == "function"
    assert ax.get_ylim() == (0, 10)


# ---- algorithms / utils / palettes ----

def test_bootstrap_shape_and_seed():
    x = np.arange(10.)
    a = alg.bootstrap(x, n_boot=50, seed=1)
    b = alg.bootstrap(x, n_boot=50, seed=1)
    assert a.shape == (50,)
    np.testing.assert_array_equal(a, b)
    assert alg.bootstrap(x, n_boot=5, func=np.max, seed=0).max() <= 9
    with pytest.raises(IndexError):
        alg.bootstrap(x, n_boot=5, units=np.arange(3))
    with pytest.raises(IndexError):
        alg.bootstrap()
    with pytest.raises(ValueError):
        alg.bootstrap(x, x[:3])


def test_utils_percentiles_and_ci():
    np.testing.assert_allclose(utils.ci(np.arange(101), 50), [25, 75])
    assert utils.ci_to_errsize([[1, 2]], [1.5]) is not None
    assert utils._normalize_kwargs(None, mpl.lines.Line2D) == {}
    assert utils.remove_na(np.array([1, np.nan, 2])).tolist() == [1, 2]
    assert utils.desaturate("red", 1) == (1.0, 0.0, 0.0)
    assert utils.saturate("red") == (1.0, 0.0, 0.0)
    assert utils.to_utf8("a") == "a"
    assert utils.to_utf8(b"a") == "a"
    assert utils.to_utf8(3) == "3"


def test_utils_despine_and_load_dataset_errors():
    fig, ax = plt.subplots()
    sns.despine(ax=ax)
    assert not ax.spines["top"].get_visible()
    assert not ax.spines["right"].get_visible()
    assert ax.spines["left"].get_visible()
    sns.despine(ax=ax, left=True, bottom=True)
    assert not ax.spines["left"].get_visible()


def test_palettes():
    assert len(color_palette("deep")) == 10
    assert len(color_palette("deep", 3)) == 3
    assert len(color_palette("husl", 5)) == 5
    assert color_palette(["red", "blue"]) == [(1.0, 0.0, 0.0), (0.0, 0.0, 1.0)]
    assert len(color_palette("viridis", 4)) == 4
    assert isinstance(color_palette("Blues", as_cmap=True), mpl.colors.Colormap)
    with pytest.raises(ValueError):
        color_palette("not_a_palette")
    assert len(sns.light_palette("red", 4)) == 4
    assert len(sns.cubehelix_palette(6)) == 6
