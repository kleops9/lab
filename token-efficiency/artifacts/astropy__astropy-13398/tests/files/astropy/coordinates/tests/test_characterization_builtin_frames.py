"""Characterization tests for astropy.coordinates.builtin_frames."""
import numpy as np
import pytest

import astropy.units as u
from astropy.coordinates import (
    FK4, FK5, GCRS, HCRS, ICRS, ITRS, LSR, LSRK, AltAz, BarycentricMeanEcliptic,
    EarthLocation, FK4NoETerms, Galactic, Galactocentric, GeocentricTrueEcliptic,
    HADec, SkyCoord, SkyOffsetFrame, Supergalactic, galactocentric_frame_defaults)
from astropy.coordinates.builtin_frames import CIRS, TETE
from astropy.time import Time


def test_icrs_to_galactic_and_others():
    c = SkyCoord(10 * u.deg, 20 * u.deg)
    g = c.galactic
    assert g.l.deg == pytest.approx(119.26936774)
    assert g.b.deg == pytest.approx(-42.79039286)
    assert c.fk5.ra.deg == pytest.approx(10.0000085)
    assert c.fk4.ra.deg == pytest.approx(9.34243999)
    assert c.fk4.dec.deg == pytest.approx(19.72557696)
    assert c.supergalactic.sgl.deg == pytest.approx(314.88685764)
    assert c.barycentricmeanecliptic.lon.deg == pytest.approx(17.1601293)
    assert c.barycentricmeanecliptic.lat.deg == pytest.approx(14.41181717)


def test_galactic_origin_to_icrs():
    c = Galactic(0 * u.deg, 0 * u.deg).transform_to(ICRS())
    assert c.ra.deg == pytest.approx(266.40498829)
    assert c.dec.deg == pytest.approx(-28.93617776)


def test_fk5_equinox_precession():
    c = ICRS(1 * u.deg, 2 * u.deg).transform_to(FK5(equinox="J1975"))
    assert c.ra.deg == pytest.approx(0.67967282)
    assert c.dec.deg == pytest.approx(1.86083014)
    assert c.equinox == Time("J1975")


def test_frame_attribute_defaults():
    assert FK5().equinox == Time("J2000")
    assert FK4().equinox == Time("B1950")
    assert FK4().obstime == Time("B1950")
    assert FK4NoETerms().obstime == Time("B1950")
    assert HCRS().obstime == Time("J2000")
    assert ITRS().obstime == Time("J2000")
    assert BarycentricMeanEcliptic().equinox == Time("J2000")
    assert GeocentricTrueEcliptic().equinox == Time("J2000")
    assert AltAz().location is None
    assert AltAz().pressure == 0 * u.hPa
    assert u.allclose(GCRS().obsgeoloc.xyz, 0 * u.m)


def test_frame_names_and_representation_names():
    assert Galactic.name == "galactic"
    assert ICRS.name == "icrs"
    assert AltAz.name == "altaz"
    assert HADec.name == "hadec"
    assert set(Galactic().representation_component_names) >= {"l", "b", "distance"}
    assert set(AltAz().representation_component_names) >= {"az", "alt"}
    assert CIRS.name == "cirs" and TETE.name == "tete"


def test_distance_and_velocity_transform():
    c = ICRS(1 * u.deg, 2 * u.deg, pm_ra_cosdec=1 * u.mas / u.yr,
             pm_dec=0 * u.mas / u.yr)
    g = c.transform_to(Galactic())
    assert g.l.deg == pytest.approx(99.63785528)
    assert g.b.deg == pytest.approx(-58.70969293)
    assert g.pm_l_cosb.value == pytest.approx(0.93593955)
    assert g.pm_b.value == pytest.approx(-0.3521607)
    # total proper motion preserved
    assert np.hypot(g.pm_l_cosb, g.pm_b).value == pytest.approx(1.0)


def test_galactocentric_defaults():
    g = Galactocentric()
    assert g.galcen_distance == 8.122 * u.kpc
    assert g.z_sun == 20.8 * u.pc
    assert g.roll == 0 * u.deg
    assert g.galcen_coord.ra.deg == pytest.approx(266.4051)
    assert g.galcen_coord.dec.deg == pytest.approx(-28.936175)
    assert u.allclose(g.galcen_v_sun.d_xyz, [12.9, 245.6, 7.78] * u.km / u.s)
    assert galactocentric_frame_defaults.get()["galcen_distance"] == 8.122 * u.kpc
    assert Galactocentric(galcen_distance=8 * u.kpc).galcen_distance == 8 * u.kpc


def test_galactocentric_transform_and_roundtrip():
    c = ICRS(0 * u.deg, 0 * u.deg, 1 * u.kpc)
    gc = c.transform_to(Galactocentric())
    assert gc.x.to_value(u.kpc) == pytest.approx(-8.17906919)
    assert gc.y.to_value(u.kpc) == pytest.approx(0.49411076)
    assert gc.z.to_value(u.kpc) == pytest.approx(-0.84672212)
    back = gc.transform_to(ICRS())
    assert back.ra.wrap_at(180 * u.deg).deg == pytest.approx(0, abs=1e-8)
    assert back.distance.to_value(u.kpc) == pytest.approx(1.0)


def test_lsr_frames():
    assert u.allclose(LSR().v_bary.d_xyz, [11.1, 12.24, 7.25] * u.km / u.s)
    c = Galactic(0 * u.deg, 0 * u.deg, 1 * u.kpc).transform_to(LSRK())
    assert c.ra.deg == pytest.approx(266.40498829)
    assert c.dec.deg == pytest.approx(-28.93617776)
    assert c.distance.to_value(u.kpc) == pytest.approx(1.0)


def test_skyoffset_frame():
    origin = ICRS(10 * u.deg, 20 * u.deg)
    f = SkyOffsetFrame(origin=origin)
    assert f.name == "skyoffseticrs"
    assert f.rotation == 0 * u.deg
    o = ICRS(10 * u.deg, 21 * u.deg).transform_to(f)
    assert o.lon.deg == pytest.approx(0, abs=1e-10)
    assert o.lat.deg == pytest.approx(1.0)
    assert origin.transform_to(f).lat.deg == pytest.approx(0, abs=1e-10)


@pytest.mark.filterwarnings("ignore::astropy.utils.exceptions.AstropyWarning")
def test_altaz_roundtrip_and_location():
    loc = EarthLocation(0 * u.deg, 0 * u.deg)
    aa = AltAz(obstime=Time("2020-01-01"), location=loc)
    x = ICRS(10 * u.deg, 20 * u.deg).transform_to(aa)
    assert x.location == loc
    assert 0 <= x.az.deg < 360
    back = x.transform_to(ICRS())
    assert back.ra.deg == pytest.approx(10, abs=1e-6)
    assert back.dec.deg == pytest.approx(20, abs=1e-6)


def test_altaz_without_location_fails():
    with pytest.raises(Exception):
        ICRS(10 * u.deg, 20 * u.deg).transform_to(AltAz(obstime=Time("2020-01-01")))


def test_hadec_roundtrip():
    loc = EarthLocation(10 * u.deg, 20 * u.deg)
    hd = HADec(obstime=Time("2020-01-01"), location=loc)
    x = ICRS(30 * u.deg, 10 * u.deg).transform_to(hd)
    back = x.transform_to(ICRS())
    assert back.ra.deg == pytest.approx(30, abs=1e-6)
    assert back.dec.deg == pytest.approx(10, abs=1e-6)


def test_gcrs_cirs_itrs_roundtrip():
    t = Time("2015-03-01")
    c = ICRS(100 * u.deg, -20 * u.deg, 1e4 * u.kpc)
    for frame in (GCRS(obstime=t), CIRS(obstime=t), ITRS(obstime=t),
                  TETE(obstime=t), HCRS(obstime=t)):
        back = c.transform_to(frame).transform_to(ICRS())
        assert back.ra.deg == pytest.approx(100, abs=1e-5)
        assert back.dec.deg == pytest.approx(-20, abs=1e-5)


def test_array_shapes_preserved():
    c = ICRS(np.arange(6.0).reshape(2, 3) * u.deg, np.zeros((2, 3)) * u.deg)
    assert c.transform_to(Galactic()).shape == (2, 3)
    assert c.transform_to(Supergalactic()).shape == (2, 3)


def test_frame_equivalence_and_self_transform():
    assert FK5(equinox="J2000").is_equivalent_frame(FK5())
    assert not FK5(equinox="J1975").is_equivalent_frame(FK5())
    c = FK5(1 * u.deg, 2 * u.deg)
    same = c.transform_to(FK5())
    assert same.ra.deg == pytest.approx(1) and same.dec.deg == pytest.approx(2)
