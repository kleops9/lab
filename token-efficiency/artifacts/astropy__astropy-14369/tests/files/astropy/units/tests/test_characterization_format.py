"""Characterization tests for astropy.units.format."""
import pytest

import astropy.units as u
from astropy.units import format as f


def test_public_names():
    assert f.__all__ == [
        "Base", "Generic", "CDS", "Console", "Fits", "Latex", "LatexInline",
        "OGIP", "Unicode", "Unscaled", "VOUnit", "get_format",
    ]


@pytest.mark.parametrize(
    "name, cls",
    [
        ("generic", f.Generic), ("fits", f.Fits), ("cds", f.CDS),
        ("ogip", f.OGIP), ("vounit", f.VOUnit), ("latex", f.Latex),
        ("latex_inline", f.LatexInline), ("console", f.Console),
        ("unicode", f.Unicode), ("unscaled", f.Unscaled),
    ],
)
def test_get_format_by_name(name, cls):
    assert f.get_format(name) is cls
    assert f.get_format(name.upper()) is cls


def test_get_format_passthrough_and_errors():
    assert f.get_format(f.Fits) is f.Fits
    assert f.get_format(f.Fits()) is f.Fits
    assert f.get_format() is f.Generic
    with pytest.raises(ValueError, match="Unknown format 'bogus'"):
        f.get_format("bogus")
    with pytest.raises(ValueError, match="Unknown format"):
        u.m.to_string("bogus")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("generic", "km / s"),
        ("fits", "km s-1"),
        ("cds", "km.s-1"),
        ("ogip", "km / s"),
        ("vounit", "km.s**-1"),
        ("latex", r"$\mathrm{\frac{km}{s}}$"),
        ("latex_inline", r"$\mathrm{km\,s^{-1}}$"),
        ("console", " km\n --\n s "),
        ("unicode", " km\n ──\n s "),
    ],
)
def test_to_string_km_per_s(name, expected):
    assert (u.km / u.s).to_string(name) == expected


def test_default_str_is_generic():
    assert str(u.km / u.s) == "km / s"


@pytest.mark.parametrize(
    "unit_str, fmt",
    [
        ("km s-1", "fits"), ("km.s-1", "cds"), ("km.s**-1", "vounit"),
        ("erg / (cm**2 s)", "ogip"), ("km / s", "generic"),
    ],
)
def test_round_trip(unit_str, fmt):
    unit = u.Unit(unit_str, format=fmt)
    assert unit.to_string(fmt) == unit_str


def test_parse_with_class_object():
    assert u.Unit("m", format=f.Fits) == u.m
    assert f.Generic.parse("m s-1") == u.m / u.s


def test_generic_parsing():
    assert u.Unit("m^2 s^-1") == u.m**2 / u.s
    assert u.Unit("m s") == u.m * u.s
    assert u.Unit("1e3 m").to_string() == "1000 m"
    assert u.Unit("mag(solMass)").to_string() == "mag(solMass)"
    assert u.dex(u.cm / u.s**2).to_string() == "dex(cm / s2)"
    with pytest.raises(ValueError, match="did not parse as unit"):
        u.Unit("(m s)**2")
    with pytest.raises(ValueError, match="did not parse as unit"):
        u.Unit("1/m/s")


def test_fits_scale_and_restrictions():
    assert (1e3 * u.m).unit.to_string("fits") == "m"
    assert u.Unit(1e3 * u.m).to_string("fits") == "10**3 m"
    assert u.Unit("%").to_string("fits") == "10**-2"
    assert u.Unit("deg_C").to_string("fits") == "Celsius"
    with pytest.raises(ValueError, match="not supported by the FITS standard"):
        u.Unit("mAngstrom", format="fits")
    with pytest.raises(ValueError, match="not supported by the FITS standard"):
        u.Unit("Crab", format="fits")


def test_cds():
    assert u.Unit("km/s", format="cds") == u.km / u.s
    assert u.Unit("m2", format="cds").to_string("cds") == "m2"
    assert u.Unit("1000 m").to_string("cds") == "1000m"
    assert u.Unit("0.001 m").to_string("cds") == "0.001m"
    with pytest.raises(ValueError, match="CDS unit must not contain whitespace"):
        u.Unit("10+3 m/s", format="cds")
    with pytest.raises(ValueError, match="Invalid character"):
        u.Unit("m**2", format="cds")
    with pytest.raises(ValueError, match="not supported by the CDS"):
        u.Unit("foo", format="cds")


def test_ogip_and_vounit():
    assert u.Unit("sqrt(m)").to_string("ogip") == "m**(1/2)"
    assert u.Unit("10 m").to_string("ogip") == "10 m"
    assert u.Unit("1e-3 m").to_string("vounit") == "0.001m"
    assert u.Unit("m s", format="vounit") == u.m * u.s
    assert u.Unit("kpc", format="vounit").to_string("vounit") == "kpc"


def test_latex_and_unicode():
    assert (u.m**-2 * u.s**0.5).to_string("latex") == (
        r"$\mathrm{\frac{s^{1/2}}{m^{2}}}$"
    )
    assert u.m.to_string("latex") == r"$\mathrm{m}$"
    assert (u.m**2 * u.s).to_string("latex_inline") == r"$\mathrm{m^{2}\,s}$"
    assert (u.m**2).to_string("unicode") == "m²"
    assert u.Angstrom.to_string("unicode") == "Å"
    assert (u.m / u.s**2).to_string("unicode") == " m \n ──\n s²"
    assert (u.m * u.s).to_string("console") == "m s"


def test_output_only_formats_cannot_parse():
    with pytest.raises(NotImplementedError, match="Can not parse with Latex"):
        u.Unit("m/s", format="latex")


def test_unscaled():
    assert (u.m / u.s).to_string("unscaled") == "m / s"
