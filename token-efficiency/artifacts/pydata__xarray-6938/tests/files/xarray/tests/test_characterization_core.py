"""Characterization tests for xarray.core: record current behaviour."""
import numpy as np
import pandas as pd
import pytest

import xarray as xr
from xarray.core import duck_array_ops, formatting, indexing, utils


@pytest.fixture
def da():
    return xr.DataArray(
        np.arange(6.0).reshape(2, 3),
        dims=("x", "y"),
        coords={"x": [10, 20], "y": list("abc")},
        name="foo",
        attrs={"units": "m"},
    )


@pytest.fixture
def ds(da):
    return xr.Dataset({"foo": da, "bar": ("x", [1, 2])}, attrs={"t": 1})


class TestDataArray:
    def test_basic_properties(self, da):
        assert da.shape == (2, 3)
        assert da.dims == ("x", "y")
        assert da.name == "foo"
        assert da.size == 6
        assert da.ndim == 2
        assert list(da.coords) == ["x", "y"]
        assert da.attrs == {"units": "m"}

    def test_default_dims_and_name(self):
        arr = xr.DataArray([1, 2, 3])
        assert arr.dims == ("dim_0",)
        assert arr.name is None
        assert "dim_0" not in arr.coords

    def test_dims_mismatch_raises(self):
        with pytest.raises(ValueError):
            xr.DataArray(np.zeros((2, 3)), dims=("x",))

    def test_sel_isel(self, da):
        assert da.sel(x=10, y="b").item() == 1.0
        assert da.isel(x=1, y=2).item() == 5.0
        assert da.isel(x=[0, 1], y=slice(0, 2)).shape == (2, 2)
        with pytest.raises(KeyError):
            da.sel(x=99)

    def test_sel_nearest(self, da):
        assert da.sel(x=14, method="nearest").x.item() == 10

    def test_reductions_drop_attrs_by_default(self, da):
        r = da.sum("x")
        assert r.dims == ("y",)
        assert r.attrs == {}
        assert da.mean(keep_attrs=True).attrs == {"units": "m"}
        assert da.mean().item() == 2.5

    def test_skipna(self):
        a = xr.DataArray([1.0, np.nan, 3.0])
        assert a.sum().item() == 4.0
        assert np.isnan(a.sum(skipna=False).item())

    def test_arithmetic_aligns_inner(self):
        a = xr.DataArray([1, 2, 3], dims="x", coords={"x": [0, 1, 2]})
        b = xr.DataArray([10, 20, 30], dims="x", coords={"x": [1, 2, 3]})
        r = a + b
        assert list(r.x.values) == [1, 2]
        assert list(r.values) == [12, 23]

    def test_arithmetic_keeps_name_only_if_same(self, da):
        assert (da + 1).name == "foo"
        assert (da + da.rename("other")).name is None

    def test_broadcast_by_name(self):
        a = xr.DataArray([1, 2], dims="x")
        b = xr.DataArray([1, 2, 3], dims="y")
        assert (a * b).dims == ("x", "y")

    def test_transpose_and_squeeze(self, da):
        assert da.transpose("y", "x").shape == (3, 2)
        assert da.T.dims == ("y", "x")
        assert da.isel(x=[0]).squeeze("x").dims == ("y",)
        with pytest.raises(ValueError):
            da.transpose("x")

    def test_where_and_fillna(self, da):
        w = da.where(da > 2)
        assert int(w.isnull().sum()) == 3
        assert w.fillna(-1).min().item() == -1

    def test_groupby_and_resample(self):
        a = xr.DataArray([1, 2, 3, 4], dims="x", coords={"g": ("x", [0, 0, 1, 1])})
        r = a.groupby("g").sum()
        assert list(r.values) == [3, 7]
        t = xr.DataArray(
            np.arange(4), dims="time", coords={"time": pd.date_range("2000", periods=4, freq="D")}
        )
        assert list(t.resample(time="2D").sum().values) == [1, 5]

    def test_rolling_and_cumsum(self):
        a = xr.DataArray([1.0, 2, 3, 4], dims="x")
        r = a.rolling(x=2).sum()
        assert np.isnan(r.values[0])
        assert list(r.values[1:]) == [3, 5, 7]
        assert list(a.cumsum("x").values) == [1, 3, 6, 10]

    def test_interp(self):
        a = xr.DataArray([0.0, 10.0], dims="x", coords={"x": [0, 1]})
        assert a.interp(x=0.5).item() == 5.0

    def test_to_series_and_dict_roundtrip(self, da):
        s = da.to_series()
        assert s.index.names == ["x", "y"]
        assert len(s) == 6
        assert xr.DataArray.from_dict(da.to_dict()).identical(da)

    def test_equals_vs_identical(self, da):
        other = da.copy()
        other.attrs = {}
        assert da.equals(other)
        assert not da.identical(other)

    def test_copy_deep_independent(self, da):
        c = da.copy(deep=True)
        c[0, 0] = 99
        assert da[0, 0].item() == 0.0

    def test_setitem_and_assign_coords(self, da):
        d = da.assign_coords(z=("x", [1, 2]))
        assert "z" in d.coords
        assert "z" not in da.coords
        da[dict(x=0)] = 5
        assert (da.isel(x=0) == 5).all()

    def test_repr(self):
        r = repr(xr.DataArray([1, 2], dims="x", name="n"))
        assert r.startswith("<xarray.DataArray 'n' (x: 2)>")


class TestDataset:
    def test_structure(self, ds):
        assert set(ds.data_vars) == {"foo", "bar"}
        assert dict(ds.dims) == {"x": 2, "y": 3}
        assert set(ds.coords) == {"x", "y"}
        assert ds["foo"].identical(ds.foo)

    def test_getitem_list_gives_dataset(self, ds):
        assert isinstance(ds[["foo"]], xr.Dataset)
        with pytest.raises(KeyError):
            ds["missing"]

    def test_assign_and_drop(self, ds):
        d = ds.assign(baz=ds.bar * 2)
        assert "baz" in d and "baz" not in ds
        assert "bar" not in d.drop_vars("bar")
        with pytest.raises(ValueError):
            ds.drop_vars("nope")
        assert "nope" not in ds.drop_vars("nope", errors="ignore")

    def test_rename_and_swap(self, ds):
        assert "xx" in ds.rename(x="xx").dims
        assert "bar" in ds.rename({"foo": "baz"}).rename(baz="foo")
        s = ds.assign_coords(lbl=("x", ["p", "q"])).swap_dims(x="lbl")
        assert "lbl" in s.dims

    def test_sel_isel_dataset(self, ds):
        assert ds.isel(x=0).bar.item() == 1
        assert ds.sel(x=20).bar.item() == 2

    def test_reduce_and_attrs(self, ds):
        m = ds.mean()
        assert m.foo.item() == 2.5
        assert m.attrs == {}
        assert ds.mean(keep_attrs=True).attrs == {"t": 1}

    def test_merge_conflict(self, ds):
        other = xr.Dataset({"bar": ("x", [9, 9])}, coords={"x": [10, 20]})
        with pytest.raises(xr.MergeError):
            xr.merge([ds, other])
        m = xr.merge([ds, other], compat="override")
        assert list(m.bar.values) == [1, 2]

    def test_merge_join_outer(self):
        a = xr.Dataset({"a": ("x", [1, 2])}, coords={"x": [0, 1]})
        b = xr.Dataset({"b": ("x", [3, 4])}, coords={"x": [1, 2]})
        assert list(xr.merge([a, b]).x.values) == [0, 1, 2]
        assert list(xr.merge([a, b], join="inner").x.values) == [1]

    def test_update_in_place(self, ds):
        ds.update({"new": ("y", [1, 2, 3])})
        assert "new" in ds

    def test_to_array_and_stack(self, ds):
        a = ds[["foo"]].to_array()
        assert a.dims[0] == "variable"
        st = ds.foo.stack(z=("x", "y"))
        assert st.dims == ("z",)
        assert st.unstack("z").shape == (2, 3)

    def test_to_dataframe(self, ds):
        df = ds.to_dataframe()
        assert len(df) == 6
        assert set(df.columns) == {"foo", "bar"}

    def test_dict_roundtrip(self, ds):
        assert xr.Dataset.from_dict(ds.to_dict()).identical(ds)

    def test_groupby_map(self, ds):
        r = ds.groupby("x").map(lambda d: d * 2)
        assert r.bar.values.tolist() == [2, 4]

    def test_repr_header(self, ds):
        assert repr(ds).startswith("<xarray.Dataset>")


class TestCombine:
    def test_concat(self):
        a = xr.DataArray([1, 2], dims="x")
        c = xr.concat([a, a], dim="x")
        assert c.shape == (4,)
        c2 = xr.concat([a, a], dim="new")
        assert c2.dims == ("new", "x")

    def test_concat_bad_dim_data_vars(self):
        with pytest.raises(ValueError):
            xr.concat([xr.Dataset(), xr.Dataset()], dim="x", data_vars="bogus")

    def test_align_and_broadcast(self):
        a = xr.DataArray([1, 2], dims="x", coords={"x": [0, 1]})
        b = xr.DataArray([1, 2], dims="x", coords={"x": [1, 2]})
        a2, b2 = xr.align(a, b, join="outer")
        assert a2.shape == b2.shape == (3,)
        with pytest.raises(ValueError):
            xr.align(a, b, join="exact")
        x, y = xr.broadcast(a, xr.DataArray([1, 2, 3], dims="y"))
        assert x.dims == ("x", "y") == y.dims

    def test_combine_by_coords(self):
        a = xr.Dataset({"v": ("x", [1])}, coords={"x": [0]})
        b = xr.Dataset({"v": ("x", [2])}, coords={"x": [1]})
        assert list(xr.combine_by_coords([b, a]).v.values) == [1, 2]

    def test_apply_ufunc(self):
        a = xr.DataArray([1.0, 4.0], dims="x")
        assert list(xr.apply_ufunc(np.sqrt, a).values) == [1.0, 2.0]

    def test_where_function_and_dot(self):
        a = xr.DataArray([1, 2, 3], dims="x")
        assert list(xr.where(a > 1, a, 0).values) == [0, 2, 3]
        assert xr.dot(a, a).item() == 14


class TestVariableAndIndexing:
    def test_variable(self):
        v = xr.Variable(("x",), [1, 2, 3])
        assert v[1:].shape == (2,)
        with pytest.raises(ValueError):
            xr.Variable(("x", "y"), [1, 2])

    def test_orthogonal_vs_vectorized(self, da):
        assert da.isel(x=[0, 1], y=[0, 1]).shape == (2, 2)
        vec = da.isel(
            x=xr.DataArray([0, 1], dims="p"), y=xr.DataArray([0, 1], dims="p")
        )
        assert vec.dims == ("p",)
        assert list(vec.values) == [0.0, 4.0]

    def test_expanded_indexer(self):
        assert indexing.expanded_indexer((0,), 3) == (0, slice(None), slice(None))
        assert indexing.expanded_indexer(Ellipsis, 2) == (slice(None), slice(None))

    def test_slice_slice(self):
        assert indexing.slice_slice(slice(1, 5), slice(1, 3), 10) == slice(2, 4, 1)


class TestUtilsAndOps:
    def test_either_dict_or_kwargs(self):
        assert utils.either_dict_or_kwargs({"a": 1}, {}, "f") == {"a": 1}
        assert utils.either_dict_or_kwargs(None, {"a": 1}, "f") == {"a": 1}
        with pytest.raises(ValueError):
            utils.either_dict_or_kwargs({"a": 1}, {"b": 2}, "f")

    def test_is_scalar(self):
        assert utils.is_scalar(1)
        assert utils.is_scalar("abc")
        assert not utils.is_scalar([1])

    def test_dict_equiv(self):
        assert utils.dict_equiv({"a": np.array([1, 2])}, {"a": np.array([1, 2])})
        assert not utils.dict_equiv({"a": 1}, {"b": 1})

    def test_frozen(self):
        f = utils.Frozen({"a": 1})
        assert f["a"] == 1
        with pytest.raises(TypeError):
            f["b"] = 2

    def test_duck_array_ops(self):
        assert duck_array_ops.array_equiv(np.array([1, np.nan]), np.array([1, np.nan]))
        assert not duck_array_ops.array_equiv(np.array([1]), np.array([2]))
        assert duck_array_ops.isnull(np.array([1.0, np.nan])).tolist() == [False, True]

    def test_format_item_and_limit(self):
        assert formatting.first_n_items(np.arange(10), 3).tolist() == [0, 1, 2]
        assert formatting.format_item(1.5) == "1.5"
        assert formatting.format_item("a") == "'a'"
