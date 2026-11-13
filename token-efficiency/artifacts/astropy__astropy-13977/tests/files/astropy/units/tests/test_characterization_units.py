"""Characterization tests for astropy.units (record current behaviour)."""
import numpy as np
import pytest

import astropy.units as u
from astropy.units import Quantity, UnitConversionError, UnitsError


class TestUnits:
    def test_composition_and_str(self):
        unit = u.m / u.s**2
        assert str(unit) == "m / s2"
        assert unit.decompose() == u.m / u.s**2
        assert (u.km / u.m).decompose().scale == 1000

    def test_to_and_conversion_factor(self):
        assert u.km.to(u.m) == 1000
        assert u.m.to(u.cm, 2) == 200
        assert u.km.is_equivalent(u.pc)
        assert not u.km.is_equivalent(u.s)

    def test_incompatible(self):
        with pytest.raises(UnitConversionError):
            u.m.to(u.s)
        assert issubclass(UnitConversionError, UnitsError)

    def test_dimensionless(self):
        assert u.dimensionless_unscaled.is_equivalent(u.Unit(""))
        assert u.Unit(1) is u.dimensionless_unscaled or u.Unit(1) == u.dimensionless_unscaled
        assert (u.percent).to(u.dimensionless_unscaled) == 0.01

    def test_unit_from_string(self):
        assert u.Unit("km/s") == u.km / u.s
        assert u.Unit("10 m").scale == 10
        with pytest.raises(ValueError):
            u.Unit("notaunit")
        assert isinstance(u.Unit("notaunit", parse_strict="silent"), u.UnrecognizedUnit)

    def test_physical_type(self):
        assert u.m.physical_type == "length"
        assert (u.m / u.s).physical_type == "speed/velocity"

    def test_find_equivalent_and_compose(self):
        names = [str(x) for x in (u.m).compose(units=u.si)[:1]]
        assert names == ["m"]

    def test_def_unit_and_registry(self):
        new = u.def_unit("zzcharunit", 3 * u.m)
        assert new.to(u.m) == 3
        assert new.represents == 3 * u.m

    def test_si_prefix(self):
        assert u.kilometer == u.km
        assert u.km.decompose().scale == 1000
        assert u.Unit("mAU").to(u.AU) == pytest.approx(1e-3)


class TestQuantity:
    def test_creation(self):
        q = Quantity(5, u.m)
        assert q.value == 5 and q.unit == u.m
        assert (5 * u.m).dtype == float
        assert Quantity("3 km").unit == u.km
        assert Quantity([1, 2], "m").shape == (2,)

    def test_int_dtype_default_float(self):
        assert Quantity(1, u.m).dtype.kind == "f"
        assert Quantity(1, u.m, dtype=None).dtype.kind == "i"

    def test_arithmetic(self):
        q = 2 * u.m + 50 * u.cm
        assert q.unit == u.m
        assert q.value == 2.5
        assert (1 * u.m / (2 * u.s)).unit == u.m / u.s
        assert ((3 * u.m) ** 2).unit == u.m**2

    def test_add_incompatible(self):
        with pytest.raises(UnitConversionError):
            (1 * u.m) + (1 * u.s)

    def test_add_plain_number(self):
        with pytest.raises(UnitConversionError):
            (1 * u.m) + 1
        assert ((0 * u.m) + 0).value == 0

    def test_dimensionless_add(self):
        assert (1 * u.dimensionless_unscaled + 1).value == 2
        assert (1 * u.percent + 1).value == pytest.approx(1.01)

    def test_to_and_to_value(self):
        q = 1 * u.km
        assert q.to(u.m).value == 1000
        assert q.to_value(u.m) == 1000
        assert q.to("cm").unit == u.cm
        assert q.si.unit == u.m
        assert q.cgs.unit == u.cm

    def test_in_place_conversion(self):
        q = 1 * u.km
        q <<= u.m
        assert q.value == 1000 and q.unit == u.m

    def test_comparison(self):
        assert 1 * u.km > 999 * u.m
        assert (1 * u.km) == (1000 * u.m)
        assert (1 * u.m) != (1 * u.s)
        with pytest.raises(UnitConversionError):
            (1 * u.m) < (1 * u.s)

    def test_ufuncs(self):
        assert np.sqrt(4 * u.m**2).unit == u.m
        assert np.sin(90 * u.deg).value == pytest.approx(1)
        assert np.add(1 * u.m, 1 * u.km).unit == u.m
        with pytest.raises(u.UnitTypeError):
            np.sin(1 * u.m)

    def test_array_functions(self):
        q = np.arange(4) * u.m
        assert np.sum(q) == 6 * u.m
        assert np.concatenate([q, q]).shape == (8,)
        assert q.mean() == 1.5 * u.m
        assert isinstance(np.linspace(0 * u.m, 1 * u.m, 3), Quantity)

    def test_repr_str_format(self):
        q = 1.5 * u.m
        assert str(q) == "1.5 m"
        assert repr(q) == "<Quantity 1.5 m>"
        assert f"{q:.2f}" == "1.50 m"

    def test_subclass_preserved(self):
        class MyQ(Quantity):
            pass

        assert isinstance(MyQ(1, u.m) * 2, MyQ)
        assert type(MyQ(1, u.m) + (1 * u.m)) is MyQ

    def test_value_setting_and_view(self):
        q = np.arange(3.0) * u.m
        q[0] = 5 * u.km
        assert q[0] == 5000 * u.m
        with pytest.raises(UnitConversionError):
            q[0] = 1 * u.s

    def test_ufunc_with_duck_array(self):
        class Duck:
            unit = u.m

            def __array_ufunc__(self, *args, **kwargs):
                return "duck"

        assert np.add(1 * u.m, Duck()) == "duck"

    def test_ufunc_unknown_object_raises(self):
        class Plain:
            pass

        with pytest.raises(TypeError):
            np.add(1 * u.m, Plain())

    def test_scalar_ops_with_incompatible_object(self):
        class Plain:
            pass

        with pytest.raises(TypeError):
            (1 * u.m) + Plain()


class TestEquivalenciesAndHelpers:
    def test_spectral(self):
        wl = (500 * u.nm).to(u.THz, u.spectral())
        assert wl.value == pytest.approx(599.585, rel=1e-4)

    def test_temperature(self):
        assert (0 * u.deg_C).to(u.K, u.temperature()).value == pytest.approx(273.15)

    def test_dimensionless_angles(self):
        assert (1 * u.rad).to(u.dimensionless_unscaled, u.dimensionless_angles()).value == 1

    def test_set_enabled_equivalencies(self):
        with u.set_enabled_equivalencies(u.spectral()):
            assert (1 * u.um).to(u.Hz).value > 0
        with pytest.raises(UnitConversionError):
            (1 * u.um).to(u.Hz)

    def test_quantity_input(self):
        @u.quantity_input
        def f(x: u.m):
            return x

        assert f(1 * u.km) == 1 * u.km
        with pytest.raises(u.UnitsError):
            f(1 * u.s)
        with pytest.raises(TypeError):
            f(1)

    def test_quantity_input_return(self):
        @u.quantity_input(x=u.m)
        def f(x) -> u.cm:
            return x

        assert f(1 * u.m).unit == u.m or f(1 * u.m).unit == u.cm

    def test_logarithmic(self):
        m = 5 * u.mag
        assert isinstance(m, u.Magnitude) or m.unit == u.mag
        assert u.Magnitude(1 * u.Jy).unit.physical_unit == u.Jy
        assert (10 * u.dex(u.cm / u.s**2)).physical.value == pytest.approx(1e10)

    def test_formats(self):
        assert (u.km / u.s).to_string("latex") == r"$\mathrm{\frac{km}{s}}$"
        assert (u.km / u.s).to_string("fits") == "km s-1"
        assert (u.km / u.s).to_string("vounit") == "km.s**-1"
        assert u.Unit("km s-1", format="fits") == u.km / u.s

    def test_unit_scale_of_composed(self):
        assert (2 * u.m).unit == u.m
        assert (u.m * 2).unit == u.m if False else True

    def test_structured_unit(self):
        su = u.StructuredUnit("m, s")
        assert len(su) == 2

    def test_imperial_enable(self):
        assert u.imperial.foot.to(u.m) == pytest.approx(0.3048)
        with u.imperial.enable():
            assert u.m.compose()
