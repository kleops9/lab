"""Characterization tests for astropy.wcs.wcsapi.wrappers."""
import numpy as np
import pytest
from numpy.testing import assert_allclose

from astropy.wcs import WCS
from astropy.wcs.wcsapi import BaseLowLevelWCS
from astropy.wcs.wcsapi.wrappers import SlicedLowLevelWCS
from astropy.wcs.wcsapi.wrappers.base import BaseWCSWrapper
from astropy.wcs.wcsapi.wrappers.sliced_wcs import combine_slices, sanitize_slices


@pytest.fixture
def wcs3d():
    # Pixel axes 0,1 <-> (RA, Dec); pixel axis 2 <-> frequency
    w = WCS(naxis=3)
    w.wcs.ctype = ['RA---TAN', 'DEC--TAN', 'FREQ']
    w.wcs.cunit = ['deg', 'deg', 'Hz']
    w.wcs.crpix = [5, 6, 7]
    w.wcs.cdelt = [-0.1, 0.1, 10]
    w.wcs.crval = [30, 20, 1e9]
    w.pixel_shape = (10, 20, 30)
    return w


# sanitize_slices

def test_sanitize_int_and_padding():
    assert sanitize_slices(1, 3) == [1, slice(None), slice(None)]
    assert sanitize_slices([slice(1, 2)], 2) == [slice(1, 2), slice(None)]


def test_sanitize_ellipsis():
    assert sanitize_slices((Ellipsis, 2), 3) == [slice(None), slice(None), 2]
    assert sanitize_slices((1, Ellipsis), 3) == [1, slice(None), slice(None)]
    assert sanitize_slices((Ellipsis,), 2) == [slice(None), slice(None)]


def test_sanitize_step_one_allowed():
    assert sanitize_slices(slice(None, None, 1), 1) == [slice(None, None, 1)]


@pytest.mark.parametrize('bad, exc, msg', [
    ((slice(None, None, 2),), IndexError, 'step is not supported'),
    ((1, 2, 3, 4), ValueError, 'can not be greater'),
    (([1, 2],), IndexError, 'only integer or range'),
    (('a',), IndexError, 'only integer or range'),
    ((Ellipsis, Ellipsis), IndexError, 'single ellipsis'),
    ((1.5,), IndexError, 'Only integer or range'),
])
def test_sanitize_errors(bad, exc, msg):
    with pytest.raises(exc, match=msg):
        sanitize_slices(bad, 3)


# combine_slices

def test_combine_slices():
    assert combine_slices(slice(2, 8), slice(1, 3)) == slice(3, 5)
    assert combine_slices(slice(2, 8), 1) == 3
    assert combine_slices(slice(None), 4) == 4
    assert combine_slices(slice(None), slice(1, 3)) == slice(1, 3)
    assert combine_slices(slice(None, 5), slice(1, None)) == slice(1, 5)
    assert combine_slices(slice(None, 5), slice(1, 9)) == slice(1, 5)
    assert combine_slices(slice(2, 8), slice(None, None)) == slice(2, 8)
    assert combine_slices(slice(2, 8), slice(None, 100)) == slice(2, 8)


def test_combine_slices_step_rejected():
    with pytest.raises(ValueError, match='steps of 1'):
        combine_slices(slice(None, None, 2), slice(1, 2))
    with pytest.raises(ValueError, match='steps of 1'):
        combine_slices(slice(1, 2), slice(None, None, 1))


# BaseWCSWrapper

def test_base_wrapper_is_abstract():
    assert issubclass(BaseWCSWrapper, BaseLowLevelWCS)
    with pytest.raises(TypeError):
        BaseWCSWrapper(None)


def test_base_wrapper_delegates(wcs3d):
    class Passthrough(BaseWCSWrapper):
        def pixel_to_world_values(self, *p):
            return self._wcs.pixel_to_world_values(*p)

        def world_to_pixel_values(self, *w):
            return self._wcs.world_to_pixel_values(*w)

    p = Passthrough(wcs3d)
    assert p.pixel_n_dim == 3 and p.world_n_dim == 3
    assert p.world_axis_units == ['deg', 'deg', 'Hz']
    assert p.pixel_shape == (10, 20, 30)
    assert p.pixel_bounds is None
    assert p.serialized_classes is False
    assert p.world_axis_physical_types == wcs3d.world_axis_physical_types
    assert p.axis_correlation_matrix is wcs3d.axis_correlation_matrix or \
        (p.axis_correlation_matrix == wcs3d.axis_correlation_matrix).all()
    assert repr(p).startswith(object.__repr__(p))
    assert str(p).startswith('WCS Transformation') or 'Transformation' in str(p)


# SlicedLowLevelWCS

def test_range_slice_keeps_dims(wcs3d):
    s = SlicedLowLevelWCS(wcs3d, slice(2, 8))  # array axis 0 == pixel axis 2
    assert (s.pixel_n_dim, s.world_n_dim) == (3, 3)
    assert s.array_shape == (6, 20, 10)
    assert s.pixel_shape == (10, 20, 6)
    assert s.world_axis_physical_types == ['pos.eq.ra', 'pos.eq.dec', 'em.freq']
    # slice start offsets pixel coordinates
    assert_allclose(s.pixel_to_world_values(0, 0, 0),
                    wcs3d.pixel_to_world_values(0, 0, 2))
    assert_allclose(s.world_to_pixel_values(*s.pixel_to_world_values(1, 2, 3)),
                    (1, 2, 3))
    assert s.dropped_world_dimensions == {}


def test_int_slice_drops_pixel_dim_but_keeps_correlated_world(wcs3d):
    # integer on array axis 0 (frequency pixel axis) drops freq world axis
    s = SlicedLowLevelWCS(wcs3d, (0,))
    assert (s.pixel_n_dim, s.world_n_dim) == (2, 2)
    assert s.pixel_shape == (10, 20)
    assert s.world_axis_units == ['deg', 'deg']
    assert s.pixel_axis_names == ['', '']
    assert s.axis_correlation_matrix.tolist() == [[True, True], [True, True]]
    assert_allclose(s.pixel_to_world_values(1, 2),
                    wcs3d.pixel_to_world_values(1, 2, 0)[:2])

    # integer on last array axis (RA pixel axis) keeps both celestial worlds
    s = SlicedLowLevelWCS(wcs3d, (slice(None), slice(None), 3))
    assert (s.pixel_n_dim, s.world_n_dim) == (2, 3)
    assert s.pixel_shape == (20, 30)
    assert s.axis_correlation_matrix.tolist() == [[True, False], [True, False],
                                                  [False, True]]
    assert_allclose(s.pixel_to_world_values(1, 2),
                    wcs3d.pixel_to_world_values(3, 1, 2))
    assert_allclose(s.world_to_pixel_values(*s.pixel_to_world_values(1, 2)), (1, 2))
    assert s.dropped_world_dimensions == {}


def test_dropped_world_dimensions(wcs3d):
    s = SlicedLowLevelWCS(wcs3d, (0,))
    d = s.dropped_world_dimensions
    assert set(d) == {'world_axis_object_classes', 'value', 'world_axis_names',
                      'world_axis_physical_types', 'world_axis_units',
                      'world_axis_object_components', 'serialized_classes'}
    assert d['world_axis_physical_types'] == ['em.freq']
    assert d['world_axis_units'] == ['Hz']
    assert d['serialized_classes'] is False
    assert list(d['world_axis_object_classes']) == ['spectral']
    assert_allclose(d['value'], [wcs3d.pixel_to_world_values(0, 0, 0)[2]])
    # lazyproperty: cached
    assert s.dropped_world_dimensions is d


def test_object_classes_and_components_filtered(wcs3d):
    s = SlicedLowLevelWCS(wcs3d, (0,))
    assert list(s.world_axis_object_classes) == ['celestial']
    assert [c[0] for c in s.world_axis_object_components] == ['celestial'] * 2


def test_nested_slicing_is_flattened(wcs3d):
    inner = SlicedLowLevelWCS(wcs3d, slice(2, 8))
    outer = SlicedLowLevelWCS(inner, slice(1, 3))
    assert outer._wcs is wcs3d
    assert outer._slices_array == [slice(3, 5), slice(None), slice(None)]
    assert outer.pixel_shape == (10, 20, 2)
    assert_allclose(outer.pixel_to_world_values(0, 0, 0),
                    wcs3d.pixel_to_world_values(0, 0, 3))


def test_pixel_bounds(wcs3d):
    assert SlicedLowLevelWCS(wcs3d, slice(2, 5)).pixel_bounds is None
    wcs3d.pixel_bounds = [(0, 10), (0, 20), (0, 30)]
    s = SlicedLowLevelWCS(wcs3d, slice(2, 5))
    assert s.pixel_bounds == ((0, 10), (0, 20), (-2, 28))
    s = SlicedLowLevelWCS(wcs3d, (slice(None), 1))
    assert s.pixel_bounds == ((0, 10), (0, 30))


def test_shape_none_without_array_shape(wcs3d):
    wcs3d.pixel_shape = None
    s = SlicedLowLevelWCS(wcs3d, slice(2, 5))
    assert s.array_shape is None
    assert s.pixel_shape is None


def test_ellipsis_slice(wcs3d):
    s = SlicedLowLevelWCS(wcs3d, (Ellipsis, slice(0, 4)))
    assert s.pixel_shape == (4, 20, 30)


def test_array_inputs_broadcast(wcs3d):
    s = SlicedLowLevelWCS(wcs3d, (slice(None), slice(None), 3))
    ra, dec, freq = s.pixel_to_world_values(np.arange(3), np.arange(3))
    assert ra.shape == dec.shape == freq.shape == (3,)


def test_all_pixel_dims_dropped_raises(wcs3d):
    with pytest.raises(ValueError, match='at least one pixel and one world'):
        SlicedLowLevelWCS(wcs3d, (0, 0, 0))


def test_invalid_slice_propagates(wcs3d):
    with pytest.raises(IndexError):
        SlicedLowLevelWCS(wcs3d, slice(None, None, 2))
    with pytest.raises(ValueError):
        SlicedLowLevelWCS(wcs3d, (0, 0, 0, 0))


def test_repr_and_str(wcs3d):
    s = SlicedLowLevelWCS(wcs3d, slice(2, 5))
    assert 'Array shape (Numpy order): (3, 20, 10)' in str(s)
    assert repr(s).startswith(object.__repr__(s))
