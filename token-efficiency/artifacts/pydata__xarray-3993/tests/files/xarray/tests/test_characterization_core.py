import numpy as np
import pandas as pd
import pytest

import xarray as xr
from xarray import DataArray, Dataset, Variable


@pytest.fixture
def ds():
    return Dataset(
        {"a": (("x", "y"), np.arange(6.0).reshape(2, 3))},
        coords={"x": [10, 20], "y": [1, 2, 3]},
    )


def test_variable_basics():
    v = Variable(("x", "y"), np.arange(6).reshape(2, 3), {"k": 1})
    assert v.dims == ("x", "y")
    assert v.shape == (2, 3)
    assert v.attrs == {"k": 1}
    assert v.T.dims == ("y", "x")
    assert v.sum("x").dims == ("y",)
    assert v[0].dims == ("y",)


def test_variable_dim_mismatch_raises():
    with pytest.raises(ValueError):
        Variable(("x",), np.zeros((2, 2)))


def test_dataarray_construction_and_coords():
    da = DataArray([1, 2, 3], dims="x", coords={"x": list("abc")}, name="n")
    assert da.name == "n"
    assert da.sel(x="b").item() == 2
    assert da.isel(x=-1).item() == 3
    assert list(da.indexes["x"]) == ["a", "b", "c"]


def test_dataarray_default_dims_and_no_coords():
    da = DataArray(np.zeros((2, 3)))
    assert da.dims == ("dim_0", "dim_1")
    assert list(da.coords) == []


def test_dataarray_arithmetic_aligns_inner():
    a = DataArray([1, 2, 3], dims="x", coords={"x": [0, 1, 2]})
    b = DataArray([10, 20, 30], dims="x", coords={"x": [1, 2, 3]})
    r = a + b
    assert list(r.x.values) == [1, 2]
    assert list(r.values) == [12, 23]


def test_dataarray_broadcast_by_name():
    a = DataArray([1, 2], dims="x")
    b = DataArray([10, 20, 30], dims="y")
    r = a + b
    assert r.dims == ("x", "y")
    assert r.shape == (2, 3)


def test_dataset_basic(ds):
    assert set(ds.data_vars) == {"a"}
    assert set(ds.coords) == {"x", "y"}
    assert dict(ds.dims) == {"x": 2, "y": 3}
    assert ds["a"].dims == ("x", "y")
    with pytest.raises(KeyError):
        ds["missing"]


def test_dataset_sel_isel(ds):
    assert ds.sel(x=20, y=2)["a"].item() == 4.0
    assert ds.isel(x=0)["a"].shape == (3,)
    with pytest.raises(KeyError):
        ds.sel(x=99)


def test_dataset_sel_nearest(ds):
    assert ds.sel(x=14, method="nearest")["a"].shape == (3,)
    assert ds.sel(x=14, method="nearest").x.item() == 10


def test_dataset_reductions(ds):
    assert ds.mean()["a"].item() == 2.5
    assert ds.sum("x")["a"].values.tolist() == [3.0, 5.0, 7.0]
    assert ds.max(["x", "y"])["a"].item() == 5.0


def test_nan_skipping_default_for_float():
    da = DataArray([1.0, np.nan, 3.0])
    assert da.sum().item() == 4.0
    assert np.isnan(da.sum(skipna=False).item())


def test_rename_and_drop(ds):
    r = ds.rename({"a": "b", "x": "xx"})
    assert "b" in r and "xx" in r.dims
    assert "a" in ds
    assert "a" not in ds.drop_vars("a")
    with pytest.raises(ValueError):
        ds.drop_vars("nope")


def test_assign_and_update(ds):
    d2 = ds.assign(b=ds["a"] * 2)
    assert "b" in d2 and "b" not in ds
    ds.update({"c": ("x", [1, 2])})
    assert "c" in ds


def test_merge_conflict_raises():
    a = Dataset({"v": ("x", [1, 2])}, coords={"x": [0, 1]})
    b = Dataset({"v": ("x", [1, 3])}, coords={"x": [0, 1]})
    with pytest.raises(xr.MergeError):
        xr.merge([a, b])
    m = xr.merge([a, b], compat="override")
    assert m["v"].values.tolist() == [1, 2]


def test_concat():
    a = DataArray([1, 2], dims="x")
    b = DataArray([3], dims="x")
    assert xr.concat([a, b], "x").values.tolist() == [1, 2, 3]
    c = xr.concat([a, a], "new")
    assert c.dims == ("new", "x")


def test_align_join():
    a = DataArray([1, 2], dims="x", coords={"x": [0, 1]})
    b = DataArray([1, 2], dims="x", coords={"x": [1, 2]})
    a2, b2 = xr.align(a, b, join="outer")
    assert list(a2.x.values) == [0, 1, 2]
    assert np.isnan(a2.values[-1])
    with pytest.raises(ValueError):
        xr.align(a, b, join="exact")


def test_groupby_mean():
    da = DataArray([1.0, 2.0, 3.0, 4.0], dims="x", coords={"g": ("x", list("aabb"))})
    r = da.groupby("g").mean()
    assert r.values.tolist() == [1.5, 3.5]
    assert list(r.g.values) == ["a", "b"]


def test_resample():
    t = pd.date_range("2000-01-01", periods=4, freq="D")
    da = DataArray(np.arange(4.0), dims="time", coords={"time": t})
    r = da.resample(time="2D").sum()
    assert r.values.tolist() == [1.0, 5.0]


def test_rolling():
    da = DataArray([1.0, 2.0, 3.0], dims="x")
    r = da.rolling(x=2).sum()
    assert np.isnan(r.values[0])
    assert r.values[1:].tolist() == [3.0, 5.0]


def test_interpolate_na_and_ffill():
    da = DataArray([1.0, np.nan, 3.0], dims="x", coords={"x": [0, 1, 2]})
    assert da.interpolate_na("x").values.tolist() == [1.0, 2.0, 3.0]
    assert da.ffill("x").values.tolist() == [1.0, 1.0, 3.0]
    assert da.fillna(0).values.tolist() == [1.0, 0.0, 3.0]


def test_interp_linear():
    da = DataArray([0.0, 10.0], dims="x", coords={"x": [0, 1]})
    assert da.interp(x=0.25).item() == 2.5


def test_where_and_dropna():
    da = DataArray([1, 2, 3], dims="x")
    w = da.where(da > 1)
    assert np.isnan(w.values[0])
    assert w.dropna("x").values.tolist() == [2.0, 3.0]


def test_apply_ufunc():
    da = DataArray([1.0, 4.0], dims="x")
    assert xr.apply_ufunc(np.sqrt, da).values.tolist() == [1.0, 2.0]


def test_dot_and_cumsum():
    a = DataArray([1, 2, 3], dims="x")
    assert xr.dot(a, a).item() == 14
    assert a.cumsum("x").values.tolist() == [1, 3, 6]


def test_differentiate_and_integrate_by_coord():
    x = np.array([0.0, 1.0, 3.0])
    da = DataArray(x**2, dims="x", coords={"x": x})
    ds = da.to_dataset(name="f")
    assert ds.differentiate("x")["f"].values.tolist() == [1.0, 2.0, 4.0]
    assert ds.integrate("x")["f"].item() == pytest.approx(
        0.5 * 1 * (0 + 1) + 0.5 * 2 * (1 + 9)
    )
    assert da.integrate("x").item() == ds.integrate("x")["f"].item()


def test_integrate_uses_coord_keyword_name():
    da = DataArray([1.0, 2.0], dims="x", coords={"x": [0.0, 1.0]})
    assert da.integrate(dim="x").item() == 1.5
    with pytest.raises(TypeError):
        da.integrate(coord="x")


def test_stack_unstack_roundtrip(ds):
    s = ds["a"].stack(z=("x", "y"))
    assert s.dims == ("z",)
    assert s.unstack("z").transpose("x", "y").equals(ds["a"])


def test_to_pandas_and_dict_roundtrip(ds):
    df = ds["a"].to_pandas()
    assert df.shape == (2, 3)
    d = ds.to_dict()
    assert Dataset.from_dict(d).identical(ds)


def test_equality_methods(ds):
    assert ds.equals(ds.copy())
    other = ds.copy()
    other["a"].attrs["k"] = 1
    assert ds.equals(other) and not ds.identical(other)


def test_attrs_dropped_by_reduction_by_default():
    da = DataArray([1, 2], dims="x", attrs={"u": "m"})
    assert da.sum().attrs == {}
    assert da.sum(keep_attrs=True).attrs == {"u": "m"}


def test_expand_squeeze_transpose():
    da = DataArray(np.zeros((2, 3)), dims=("x", "y"))
    assert da.expand_dims("z").dims == ("z", "x", "y")
    assert da.expand_dims("z").squeeze("z").dims == ("x", "y")
    assert da.transpose().dims == ("y", "x")
    with pytest.raises(ValueError):
        da.transpose("x")


def test_full_like_zeros_ones():
    da = DataArray(np.arange(3), dims="x")
    assert xr.zeros_like(da).values.tolist() == [0, 0, 0]
    assert xr.full_like(da, 7).values.tolist() == [7, 7, 7]


def test_open_options_and_set_options():
    with xr.set_options(keep_attrs=True):
        da = DataArray([1], dims="x", attrs={"a": 1})
        assert da.sum().attrs == {"a": 1}
    with pytest.raises(ValueError):
        xr.set_options(bogus=1)


def test_cftime_free_datetime_accessor():
    t = pd.date_range("2001-02-03", periods=2)
    da = DataArray(t, dims="time")
    assert da.dt.year.values.tolist() == [2001, 2001]
    assert da.dt.month.values.tolist() == [2, 2]


def test_weighted():
    da = DataArray([1.0, 3.0], dims="x")
    w = DataArray([1.0, 3.0], dims="x")
    assert da.weighted(w).mean().item() == 2.5


def test_map_blocks_free_map():
    ds = Dataset({"a": ("x", [1, 2])})
    assert ds.map(lambda v: v * 2)["a"].values.tolist() == [2, 4]
