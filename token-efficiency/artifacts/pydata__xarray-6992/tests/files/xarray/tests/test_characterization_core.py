"""Characterization tests for xarray/core: record current behaviour."""
import numpy as np
import pandas as pd
import pytest

import xarray as xr
from xarray.core.utils import Frozen, either_dict_or_kwargs, is_scalar, safe_cast_to_index
from xarray.core.variable import Variable


# ---------------------------------------------------------------- Variable
def test_variable_basic_properties():
    v = Variable(("x", "y"), np.arange(6).reshape(2, 3), {"a": 1})
    assert v.dims == ("x", "y")
    assert v.shape == (2, 3)
    assert v.attrs == {"a": 1}
    assert v.ndim == 2 and v.size == 6


def test_variable_dim_mismatch_raises():
    with pytest.raises(ValueError, match="dimensions"):
        Variable(("x",), np.zeros((2, 3)))


def test_variable_isel_and_transpose():
    v = Variable(("x", "y"), np.arange(6).reshape(2, 3))
    assert v.isel(x=0).dims == ("y",)
    assert v.transpose("y", "x").shape == (3, 2)
    with pytest.raises(ValueError):
        v.transpose("z", "x")


def test_variable_arithmetic_broadcast_by_name():
    a = Variable("x", [1, 2])
    b = Variable("y", [10, 20, 30])
    r = a + b
    assert r.dims == ("x", "y")
    assert r.values.tolist() == [[11, 21, 31], [12, 22, 32]]


def test_variable_reductions_drop_attrs_by_default():
    v = Variable("x", [1.0, 2.0, 3.0], {"u": "m"})
    r = v.mean()
    assert float(r) == 2.0
    assert r.attrs == {}
    assert v.mean(keep_attrs=True).attrs == {"u": "m"}


# ---------------------------------------------------------------- DataArray
@pytest.fixture
def da():
    return xr.DataArray(
        np.arange(12.0).reshape(3, 4),
        dims=("x", "y"),
        coords={"x": [10, 20, 30], "y": list("abcd")},
        name="foo",
    )


def test_dataarray_construction_defaults():
    d = xr.DataArray([1, 2, 3])
    assert d.dims == ("dim_0",)
    assert d.name is None
    assert "dim_0" not in d.coords


def test_dataarray_bad_coords_length():
    with pytest.raises(ValueError):
        xr.DataArray([1, 2, 3], dims="x", coords={"x": [1, 2]})


def test_dataarray_sel_isel_loc(da):
    assert float(da.sel(x=20, y="b")) == 5.0
    assert float(da.isel(x=0, y=3)) == 3.0
    assert float(da.loc[30, "d"]) == 11.0
    assert da.sel(x=slice(10, 20)).shape == (2, 4)  # label slices inclusive
    assert da.isel(x=slice(0, 2)).shape == (2, 4)  # int slices exclusive


def test_dataarray_sel_missing_key_raises(da):
    with pytest.raises(KeyError):
        da.sel(x=99)


def test_dataarray_sel_nearest(da):
    assert da.sel(x=19, method="nearest").x.item() == 20
    with pytest.raises(TypeError):  # nearest on string index is unsupported
        da.sel(y="a", method="nearest")


def test_dataarray_reduction_and_skipna():
    d = xr.DataArray([1.0, np.nan, 3.0], dims="x")
    assert float(d.sum()) == 4.0
    assert np.isnan(float(d.sum(skipna=False)))
    assert float(d.mean()) == 2.0


def test_dataarray_reduce_dim(da):
    r = da.sum("x")
    assert r.dims == ("y",)
    assert r.values.tolist() == [12.0, 15.0, 18.0, 21.0]


def test_dataarray_arithmetic_aligns_inner_join():
    a = xr.DataArray([1, 2, 3], dims="x", coords={"x": [0, 1, 2]})
    b = xr.DataArray([10, 20, 30], dims="x", coords={"x": [1, 2, 3]})
    r = a + b
    assert r.x.values.tolist() == [1, 2]
    assert r.values.tolist() == [12, 23]


def test_dataarray_rename_and_drop(da):
    r = da.rename({"x": "z"})
    assert r.dims == ("z", "y")
    assert "x" not in r.coords
    assert "x" not in da.drop_vars("x").coords


def test_dataarray_to_series_and_pandas_roundtrip(da):
    s = da.to_series()
    assert isinstance(s.index, pd.MultiIndex)
    assert s.name == "foo"
    assert len(s) == 12
    back = xr.DataArray.from_series(s)
    assert back.shape == (3, 4)


def test_dataarray_groupby_mean():
    d = xr.DataArray([1.0, 2.0, 3.0, 4.0], dims="x", coords={"g": ("x", [0, 0, 1, 1])})
    r = d.groupby("g").mean()
    assert r.values.tolist() == [1.5, 3.5]
    assert r.dims == ("g",)


def test_dataarray_rolling_and_coarsen():
    d = xr.DataArray(np.arange(6.0), dims="x")
    r = d.rolling(x=3).mean()
    assert np.isnan(r.values[:2]).all()
    assert r.values[2:].tolist() == [1.0, 2.0, 3.0, 4.0]
    assert d.coarsen(x=2).sum().values.tolist() == [1.0, 5.0, 9.0]


def test_dataarray_interp_and_interpna():
    d = xr.DataArray([0.0, 10.0], dims="x", coords={"x": [0, 1]})
    assert float(d.interp(x=0.5)) == 5.0
    n = xr.DataArray([1.0, np.nan, 3.0], dims="x")
    assert n.interpolate_na("x").values.tolist() == [1.0, 2.0, 3.0]
    assert n.ffill("x").values.tolist() == [1.0, 1.0, 3.0]


def test_dataarray_where_and_fillna():
    d = xr.DataArray([1, 2, 3], dims="x")
    w = d.where(d > 1)
    assert np.isnan(w.values[0])
    assert w.fillna(0).values.tolist() == [0.0, 2.0, 3.0]
    assert d.where(d > 1, -1).values.tolist() == [-1, 2, 3]


# ---------------------------------------------------------------- Dataset
@pytest.fixture
def ds():
    return xr.Dataset(
        {"a": ("x", [1, 2, 3]), "b": (("x", "y"), np.ones((3, 2)))},
        coords={"x": [0, 1, 2]},
        attrs={"title": "t"},
    )


def test_dataset_structure(ds):
    assert set(ds.data_vars) == {"a", "b"}
    assert set(ds.coords) == {"x"}
    assert dict(ds.dims) == {"x": 3, "y": 2}
    assert list(ds) == ["a", "b"]
    assert len(ds) == 2
    assert isinstance(ds["a"], xr.DataArray)
    assert isinstance(ds[["a"]], xr.Dataset)


def test_dataset_conflicting_dim_sizes_raise():
    with pytest.raises(ValueError):
        xr.Dataset({"a": ("x", [1, 2]), "b": ("x", [1, 2, 3])})


def test_dataset_missing_variable_keyerror(ds):
    with pytest.raises(KeyError):
        ds["nope"]


def test_dataset_assign_and_drop(ds):
    r = ds.assign(c=ds.a * 2)
    assert r.c.values.tolist() == [2, 4, 6]
    assert "c" not in ds
    assert "a" not in r.drop_vars("a")


def test_dataset_isel_sel(ds):
    assert ds.isel(x=[0, 2]).a.values.tolist() == [1, 3]
    assert ds.sel(x=1).a.item() == 2


def test_dataset_reduction_attrs(ds):
    r = ds.mean("x")
    assert r.a.item() == 2.0
    assert r.attrs == {}
    assert ds.mean("x", keep_attrs=True).attrs == {"title": "t"}


def test_dataset_to_dataframe_and_back(ds):
    df = ds.to_dataframe()
    assert df.shape == (6, 2)
    assert df.index.names == ["x", "y"] or df.index.names == ["x", "y"]
    back = xr.Dataset.from_dataframe(df)
    assert dict(back.dims) == {"x": 3, "y": 2}


def test_dataset_swap_dims_and_expand(ds):
    s = ds.swap_dims({"x": "a"}) if False else ds[["a"]].swap_dims({"x": "a"})
    assert "a" in s.dims
    assert ds.a.expand_dims("z").dims == ("z", "x")


def test_dataset_stack_unstack(ds):
    st = ds[["b"]].stack(z=("x", "y"))
    assert st.b.shape == (6,)
    un = st.unstack("z")
    assert un.b.shape == (3, 2)


def test_dataset_to_dict_roundtrip(ds):
    d = ds.to_dict()
    assert set(d) >= {"coords", "attrs", "dims", "data_vars"}
    assert xr.Dataset.from_dict(d).identical(ds)


def test_dataset_copy_is_shallow_by_default(ds):
    c = ds.copy()
    c["a"].values[0] = 100
    assert ds.a.values[0] == 100
    d = ds.copy(deep=True)
    d["a"].values[0] = 5
    assert ds.a.values[0] == 100


# ---------------------------------------------------------------- top-level
def test_align_inner_outer_exact():
    a = xr.DataArray([1, 2], dims="x", coords={"x": [0, 1]})
    b = xr.DataArray([1, 2], dims="x", coords={"x": [1, 2]})
    i1, _ = xr.align(a, b, join="inner")
    assert i1.x.values.tolist() == [1]
    o1, _ = xr.align(a, b, join="outer")
    assert o1.x.values.tolist() == [0, 1, 2]
    assert np.isnan(o1.values[2])
    with pytest.raises(ValueError, match="cannot align objects with join='exact'"):
        xr.align(a, b, join="exact")


def test_broadcast():
    a = xr.DataArray([1, 2], dims="x")
    b = xr.DataArray([1, 2, 3], dims="y")
    ra, rb = xr.broadcast(a, b)
    assert ra.dims == rb.dims == ("x", "y")


def test_concat_and_merge():
    a = xr.DataArray([1, 2], dims="x")
    assert xr.concat([a, a], dim="x").shape == (4,)
    assert xr.concat([a, a], dim="new").dims == ("new", "x")
    m = xr.merge([xr.Dataset({"a": 1}), xr.Dataset({"b": 2})])
    assert set(m.data_vars) == {"a", "b"}
    with pytest.raises(xr.MergeError):
        xr.merge([xr.Dataset({"a": 1}), xr.Dataset({"a": 2})])


def test_combine_by_coords():
    d1 = xr.Dataset({"a": ("x", [1, 2])}, coords={"x": [0, 1]})
    d2 = xr.Dataset({"a": ("x", [3, 4])}, coords={"x": [2, 3]})
    r = xr.combine_by_coords([d2, d1])
    assert r.x.values.tolist() == [0, 1, 2, 3]
    assert r.a.values.tolist() == [1, 2, 3, 4]


def test_apply_ufunc_and_dot():
    a = xr.DataArray([1.0, 4.0], dims="x")
    assert xr.apply_ufunc(np.sqrt, a).values.tolist() == [1.0, 2.0]
    assert float(xr.dot(a, a)) == 17.0
    assert xr.where(a > 2, a, 0).values.tolist() == [0.0, 4.0]


def test_full_like_zeros_ones():
    a = xr.DataArray([1, 2], dims="x")
    assert xr.zeros_like(a).values.tolist() == [0, 0]
    assert xr.full_like(a, 7).values.tolist() == [7, 7]


def test_open_options_set_option():
    with xr.set_options(keep_attrs=True):
        r = xr.DataArray([1.0], dims="x", attrs={"k": 1}).mean()
        assert r.attrs == {"k": 1}
    assert xr.DataArray([1.0], dims="x", attrs={"k": 1}).mean().attrs == {}
    with pytest.raises(ValueError):
        xr.set_options(bogus=1)


def test_time_index_resample_and_dt():
    t = pd.date_range("2000-01-01", periods=4, freq="D")
    d = xr.DataArray([1.0, 2.0, 3.0, 4.0], dims="time", coords={"time": t})
    assert d.resample(time="2D").sum().values.tolist() == [3.0, 7.0]
    assert d.time.dt.day.values.tolist() == [1, 2, 3, 4]


# ---------------------------------------------------------------- utils/indexes
def test_utils_helpers():
    assert is_scalar(1) and is_scalar("a") and not is_scalar([1])
    f = Frozen({"a": 1})
    with pytest.raises(TypeError):
        f["b"] = 2
    assert either_dict_or_kwargs({"a": 1}, {}, "f") == {"a": 1}
    with pytest.raises(ValueError):
        either_dict_or_kwargs({"a": 1}, {"b": 2}, "f")
    assert isinstance(safe_cast_to_index(np.array([1, 2])), pd.Index)


def test_index_set_reset(ds):
    r = ds.reset_index("x")
    assert "x" not in r.indexes
    assert "x" in r.set_index(x="x").indexes
    assert isinstance(ds.indexes["x"], pd.Index)
