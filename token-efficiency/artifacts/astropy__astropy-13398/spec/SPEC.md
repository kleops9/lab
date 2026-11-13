# Spec: `astropy/coordinates/builtin_frames/`

Describes the code as it is now. Paths are relative to `astropy/coordinates/builtin_frames/` unless they start with `astropy/`.

## Purpose

This package defines every coordinate frame class that ships with astropy. It also registers the transformations between them in the global graph `frame_transform_graph` (from `astropy/coordinates/baseframe.py`). The package docstring calls itself an implementation detail. Users are meant to import from `astropy.coordinates`, which does `from .builtin_frames import *`.

Convention (stated in `__init__.py`):
- A frame class, and any self-transforms (same class to same class), live in one module.
- Transforms between different frames live in separate `*_transforms.py` modules. This avoids circular imports, because those modules need references to the frame classes.
- Transform modules have no public names. They exist for their import side effect, which registers transforms through `@frame_transform_graph.transform(<TransformClass>, From, To)`.

## Module map

### `__init__.py`
- Imports all frames, then imports every transform module so the graph is populated.
- Import order matters. `lsr` is imported last because it needs the other transforms to exist.
- `__all__` lists the frames plus `BaseEclipticFrame`, `BaseRADecFrame`, `make_transform_graph_docs`, `galactocentric_frame_defaults` and `frame_transform_graph`.
- `make_transform_graph_docs(transform_graph)` builds a graphviz and HTML-legend docstring. The module `__doc__` is overwritten with it at import time.

### `utils.py` (shared helpers, no frames)
- Constants:
  - `EQUINOX_J2000` and `EQUINOX_B1950`, both `Time` in the TT scale.
  - `DEFAULT_OBSTIME`, which is J2000 in TT.
  - `EARTH_CENTER`, an `EarthLocation` at (0, 0, 0).
- `get_polar_motion(time)` returns `(xp, yp)` in radians from IERS. Outside the IERS range it substitutes the mean `_DEFAULT_PM` (0.035″, 0.29″) and warns `AstropyWarning`.
- `get_dut1utc(time)` returns `time.delta_ut1_utc`. On `IERSRangeError` it warns and returns zeros.
- `get_jd12(time, scale)` returns `(jd1, jd2)` in the requested scale. If the IERS lookup fails it warns and uses the unconverted time.
- `get_cip(jd1, jd2)` returns the Celestial Intermediate Pole X, Y and s coordinates.
- `aticq(srepr, astrom)` and `atciqz(srepr, astrom)` are ERFA-based ICRS<->CIRS-direction conversions. They take a spherical representation and an ERFA astrom context.
- `prepare_earth_position_vel(time)` returns the Earth position and velocity relative to the barycenter and the Sun.
- `get_offset_sun_from_barycenter(time, include_velocity=False, reverse=False)` returns the Sun-to-barycenter offset as a `CartesianRepresentation`. It is used by the heliocentric ecliptic transforms.
- `norm`, `pav2pv` are small array helpers.

### Frame definition modules
All frame classes derive from `BaseCoordinateFrame`. Docstrings are generated with `@format_doc(base_doc, ...)`.
- `baseradec.py`: `BaseRADecFrame`, the base for RA/Dec frames. It has components `ra`/`dec`, a spherical default representation and a `SphericalCosLatDifferential` default differential.
- `icrs.py`: `ICRS` has no frame attributes.
- `fk5.py`: `FK5` has `equinox` (default J2000). It also has a self-transform via precession.
- `fk4.py`: `FK4` and `FK4NoETerms`, both with `equinox` (default B1950) and `obstime` (default is `equinox`, via `secondary_attribute`).
  - Registers the self transforms FK4→FK4 and FK4NoETerms→FK4NoETerms.
  - Registers FK4↔FK4NoETerms (E-terms of aberration).
- `galactic.py`: `Galactic` (`l`/`b`).
- `supergalactic.py`: `Supergalactic` (`sgl`/`sgb`).
- `galactocentric.py`:
  - `Galactocentric` has attributes `galcen_coord`, `galcen_distance`, `galcen_v_sun`, `z_sun` and `roll`. The default representation is Cartesian.
  - `galactocentric_frame_defaults` is a `ScienceState` with a registry of parameter sets (`'pre-v4.0'`, `'v4.0'`, `'latest'` and others). It offers `get_from_registry`, `register` and `get_solar_params_from_string`, and exposes `.parameters` and `.references`. `Galactocentric.__init__` fills any attribute the user did not pass from the current state.
  - `get_matrix_vectors` builds the rotation and offset. `icrs_to_galactocentric` and `galactocentric_to_icrs` are `AffineTransform`s.
  - `_check_coord_repr_diff_types` raises `ConvertError` for `UnitSpherical` data, or for `UnitSpherical`/`RadialDifferential` velocities. A 3D position and velocity are required.
  - `Galactocentric.get_roll0()` returns the module constant `_ROLL0`.
- `altaz.py` and `hadec.py`: `AltAz` and `HADec`. Both have attributes `obstime` (default None), `location` (default None), `pressure` (0 hPa), `temperature` (0 °C), `relative_humidity` (0) and `obswl` (1 µm).
  - `AltAz` has the properties `secz` and `zen`.
  - `HADec` wraps longitude at 180° via `_set_data_lon_wrap_angle` in `represent_as`.
- `gcrs.py`: `GCRS` has `obstime`, `obsgeoloc` and `obsgeovel` (defaults [0,0,0]). `PrecessedGeocentric` has `equinox`, `obstime`, `obsgeoloc` and `obsgeovel`.
- `cirs.py`: `CIRS` has `obstime` and `location` (default `EARTH_CENTER`).
- `itrs.py`: `ITRS` has `obstime`. Its representation is Cartesian and the property `earth_location` returns an `EarthLocation`.
- `hcrs.py`: `HCRS` has `obstime`.
- `equatorial.py`: `TEME` (`obstime`, `location`) and `TETE` (`obstime`, `location`).
- `ecliptic.py`: `BaseEclipticFrame` has lon/lat components and a spherical default representation. Subclasses:
  - `GeocentricMeanEcliptic`, `GeocentricTrueEcliptic`;
  - `BarycentricMeanEcliptic`, `BarycentricTrueEcliptic`;
  - `HeliocentricMeanEcliptic`, `HeliocentricTrueEcliptic`;
  - `HeliocentricEclipticIAU76`;
  - `CustomBarycentricEcliptic` (attribute `obliquity`, default 84381.448″).
  - The mean and true variants have an `equinox` attribute (default J2000); most also have `obstime`.
- `lsr.py`: `LSR`, `GalacticLSR`, `LSRK` and `LSRD`.
  - `LSR` and `GalacticLSR` have the attribute `v_bary`, default `v_bary_Schoenrich2010`.
  - `LSRK` and `LSRD` have fixed standard-of-rest velocities (`LSRK` is kinematic, `LSRD` is dynamical).
  - They connect to ICRS or Galactic through `AffineTransform`s that add velocity offsets.
- `skyoffset.py`:
  - `make_skyoffset_cls(framecls)` creates and caches (in `_skyoffset_cache`) one `SkyOffsetFrame` subclass per origin frame class. It registers the three transforms between the skyoffset class and its reference frame (to the reference, from the reference, and between two skyoffset frames). It also registers a self-transform, which re-bases between origins.
  - `SkyOffsetFrame(origin=..., rotation=0 deg)`: `__new__` dispatches to the generated class. It raises `TypeError` without `origin=`, and `__init__` raises `ValueError` if the origin has no data. Longitude wraps at 180°, and the frame pickles through `_skyoffset_reducer`.

### Transform modules
- `icrs_fk5_transforms.py`: ICRS↔FK5 (`DynamicMatrixTransform`, frame bias plus precession).
- `fk4_fk5_transforms.py`: FK4NoETerms↔FK5.
- `galactic_transforms.py`: FK5↔Galactic and FK4NoETerms↔Galactic.
- `supergalactic_transforms.py`: Galactic↔Supergalactic (`StaticMatrixTransform`).
- `icrs_cirs_transforms.py`: ICRS↔CIRS, ICRS↔GCRS, GCRS↔HCRS and HCRS↔ICRS. It also registers merged self-transforms (`_add_merged_transform`) for CIRS, GCRS and HCRS.
- `intermediate_rotation_transforms.py`:
  - Matrix helpers: `gcrs_to_cirs_mat`, `cirs_to_itrs_mat`, `tete_to_itrs_mat`, `teme_to_itrs_mat`, `gcrs_precession_mat`.
  - `get_location_gcrs(location, obstime, ref_to_itrs, gcrs_to_ref)` builds a GCRS frame with `obsgeoloc` and `obsgeovel`.
  - Transforms: GCRS↔CIRS, GCRS↔TETE, CIRS↔ITRS, TETE↔ITRS, TEME↔ITRS and GCRS↔PrecessedGeocentric. Merged self-transforms are registered for ITRS, PrecessedGeocentric, TEME and TETE.
- `cirs_observed_transforms.py`: CIRS↔AltAz and CIRS↔HADec. If the location or obstime differs, the input is first moved to a CIRS frame at the observer.
- `icrs_observed_transforms.py`: ICRS↔AltAz and ICRS↔HADec through `erfa_astrom.get().apco(...)`, using `atciqz` and `aticq`.
- `ecliptic_transforms.py`: ICRS or GCRS to and from each ecliptic frame, plus merged self-transforms for them.

## Relationships

Hub frames are ICRS and GCRS; there is no direct FK4–ICRS edge.
- Celestial: ICRS↔FK5↔FK4NoETerms↔FK4, and FK5 or FK4NoETerms↔Galactic↔Supergalactic.
- Earth: ICRS↔CIRS↔ITRS, ICRS↔GCRS, and GCRS↔TETE or PrecessedGeocentric. CIRS or ICRS↔AltAz or HADec.
- Other: ICRS↔Galactocentric, ICRS↔HCRS, ICRS or Galactic↔LSR frames, and ecliptic frames to ICRS or GCRS.

Callers inside `astropy/coordinates`:
- `sky_coordinate.py` and `sky_coordinate_parsers.py` (ICRS and `SkyOffsetFrame`).
- `earth.py` (`ITRS`, `GCRS` and the `intermediate_rotation_transforms` helpers).
- `attributes.py` (ITRS).
- `funcs.py` and `solar_system.py` (`GCRS`, `ITRS`, `TETE`, `PrecessedGeocentric`, `get_jd12`).
- `orbital_elements.py` (`get_jd12`).
- `erfa_astrom.py` (utils helpers).
- `transformations.py` (references `Galactocentric`).

Callers outside:
- `astropy/time/core.py` uses `get_polar_motion`.
- `astropy/wcs/utils.py` uses `ITRS`.
- `astropy/io/misc/asdf` handles frames.

The ERFA astrom provider is `astropy.coordinates.erfa_astrom`. Its default can be swapped (`erfa_astrom.set`) and the observed transforms follow.

## Behaviour callers rely on

- Importing `astropy.coordinates` populates the graph. Transforms are only found if their module was imported in `__init__.py`. A new transform module must be added there.
- Defaults:
  - `obstime` is J2000 TT for CIRS, GCRS, HCRS, ITRS, TEME and TETE.
  - `obstime` and `location` are None for AltAz and HADec.
  - They must be set on the frame before transforming to or from AltAz or HADec. The ERFA astrom code needs them, and this spec does not pin down the exact error.
  - FK4 `obstime` defaults to `equinox`.
- Transforms preserve the representation type and differentials, using finite-difference velocities where `FunctionTransformWithFiniteDifference` is used.
- `UnitSpherical` (no distance) input is supported in the ICRS/CIRS↔observed transforms, which skip parallax and distance handling. ICRS→CIRS or GCRS with no distance treats the object as at infinity.
- Galactocentric needs a 3D position and velocity (`ConvertError`).
- `Galactocentric` defaults are read when the instance is created. Changing the state afterwards does not change existing frames. Passing `galactocentric_frame_defaults.set('pre-v4.0')` as a context manager is the supported pattern.
- Out-of-range IERS data gives warnings (`AstropyWarning`) and fallbacks, not errors, for polar motion, UT1-UTC and `get_jd12`.
- Frame instances with different attribute values are different frames. A self-transform is invoked when attributes differ (e.g. different equinox or obstime).
- `SkyOffsetFrame` classes are one per reference class, cached. They round-trip through pickle.

## Tests

The tests are in `astropy/coordinates/tests/` and `astropy/coordinates/tests/accuracy/`. Key files:
- `test_frames.py`, `test_celestial_transformations.py`, `test_transformations.py`, `test_icrs_observed_transformations.py`
- `test_skyoffset_transformations.py`, `test_regression.py`, `test_velocity_corrs.py`, `test_frames_with_velocity.py`
- `test_finite_difference_velocities.py`, `test_erfa_astrom.py`, `test_pickle.py`
- `accuracy/test_*.py` (ICRS/FK5/FK4/Galactic/AltAz/ecliptic reference data)

Run them with:
```
./t python -m pytest astropy/coordinates/tests -q
./t python -m pytest astropy/coordinates/tests/test_frames.py -q
./t python -m pytest astropy/coordinates/tests/accuracy -q
```
Some tests need IERS data. With no network, they use the bundled IERS-B data.
