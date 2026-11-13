"""Characterization tests for astropy.io.fits (record current behaviour)."""
import numpy as np
import pytest

from astropy.io import fits
from astropy.io.fits import Card, Header


# ---------------------------------------------------------------- Card
def test_card_basic_properties():
    c = Card('TESTKEY', 12, 'a comment')
    assert (c.keyword, c.value, c.comment) == ('TESTKEY', 12, 'a comment')
    assert len(str(c)) == 80
    assert str(c).startswith('TESTKEY =')


def test_card_fromstring_types():
    assert Card.fromstring("FOO     = 'bar'").value == 'bar'
    assert Card.fromstring("FOO     =                    T").value is True
    assert Card.fromstring("FOO     =                  1.5").value == 1.5
    assert Card.fromstring("FOO     =                    7").value == 7


def test_card_keyword_uppercased_and_long_hierarch():
    assert Card('abc', 1).keyword == 'ABC'
    with pytest.warns(fits.verify.VerifyWarning):
        c = Card('a-very-long-keyword', 1)
    assert str(c).startswith('HIERARCH')


def test_card_long_string_uses_continue():
    c = Card('LONG', 'x' * 100)
    assert 'CONTINUE' in str(c)
    h = Header([c])
    assert h['LONG'] == 'x' * 100


def test_card_invalid_value():
    with pytest.raises(ValueError):
        Card('FOO', object())


def test_card_commentary():
    c = Card('COMMENT', 'hello')
    assert c.value == 'hello'
    assert c.keyword == 'COMMENT'


# ---------------------------------------------------------------- Header
def test_header_set_get_and_order():
    h = Header()
    h['A'] = 1
    h['B'] = (2, 'bee')
    h['C'] = 'x'
    assert list(h.keys()) == ['A', 'B', 'C']
    assert h['b'] == 2
    assert h.comments['B'] == 'bee'
    assert h[1] == 2
    assert len(h) == 3


def test_header_missing_key():
    h = Header()
    with pytest.raises(KeyError):
        h['NOPE']
    assert h.get('NOPE', 5) == 5


def test_header_commentary_cards():
    h = Header()
    h['COMMENT'] = 'one'
    h['COMMENT'] = 'two'
    h.add_history('hist')
    assert list(h['COMMENT']) == ['one', 'two']
    assert list(h['HISTORY']) == ['hist']
    assert len(h) == 3


def test_header_append_insert_delete():
    h = Header([('A', 1), ('C', 3)])
    h.insert(1, ('B', 2))
    assert list(h) == ['A', 'B', 'C']
    h.append(('D', 4))
    del h['A']
    assert list(h) == ['B', 'C', 'D']
    h.insert('C', ('X', 9), after=True)
    assert list(h) == ['B', 'C', 'X', 'D']


def test_header_update_setdefault_pop():
    h = Header()
    h.update({'A': 1, 'B': 2})
    assert h['A'] == 1
    assert h.setdefault('A', 5) == 1
    assert h.setdefault('Z', 5) == 5
    assert h.pop('Z') == 5
    with pytest.raises(KeyError):
        h.pop('Z')
    assert h.pop('Z', None) is None


def test_header_fromstring_and_tostring():
    h = Header()
    h['A'] = 1
    h['B'] = 'two'
    h2 = Header.fromstring(h.tostring())
    assert h2['A'] == 1 and h2['B'] == 'two'
    assert list(h2) == ['A', 'B']


def test_header_fromstring_bytes():
    s = Header([('A', 1), ('B', 'two')]).tostring()
    # Bytes are currently not supported by Header.fromstring
    with pytest.raises(TypeError):
        Header.fromstring(s.encode('ascii'))


def test_header_fromstring_with_sep_and_copy():
    h = Header.fromstring("A       =                    1\n"
                          "B       =                    2", sep='\n')
    assert h['B'] == 2
    h3 = h.copy()
    h3['A'] = 5
    assert h['A'] == 1


def test_header_rename_count_index():
    h = Header([('A', 1), ('B', 2), ('A2', 3)])
    h.rename_keyword('B', 'BB')
    assert h.index('BB') == 1
    assert h.count('A') == 1
    with pytest.raises(ValueError):
        h.rename_keyword('A', 'BB')


def test_header_bad_value_assignment():
    h = Header()
    with pytest.raises(ValueError):
        h['A'] = [1, 2]


def test_header_nan_not_allowed():
    h = Header()
    with pytest.raises(ValueError):
        h['A'] = float('nan')


# ---------------------------------------------------------------- HDUs
def test_primary_hdu_defaults():
    hdu = fits.PrimaryHDU()
    assert hdu.data is None
    assert hdu.header['NAXIS'] == 0
    assert hdu.header['SIMPLE'] is True
    assert hdu.name == 'PRIMARY'


def test_primary_hdu_data_sets_header():
    hdu = fits.PrimaryHDU(np.zeros((3, 4), dtype=np.int16))
    assert hdu.header['NAXIS'] == 2
    assert hdu.header['NAXIS1'] == 4
    assert hdu.header['NAXIS2'] == 3
    assert hdu.header['BITPIX'] == 16
    assert hdu.shape == (3, 4)
    assert hdu.is_image


def test_image_hdu_extension_header():
    hdu = fits.ImageHDU(np.ones(5, dtype=np.float32), name='sci')
    assert hdu.header['XTENSION'] == 'IMAGE'
    assert hdu.header['BITPIX'] == -32
    assert hdu.name == 'SCI'
    assert hdu.ver == 1


def test_scaling_bzero_bscale(tmp_path):
    path = str(tmp_path / 'a.fits')
    data = np.arange(10, dtype=np.float32)
    hdu = fits.PrimaryHDU(data)
    hdu.scale('int16', bscale=2.0, bzero=1.0)
    hdu.writeto(path)
    with fits.open(path) as h:
        assert h[0].header['BITPIX'] == 16
        assert h[0].header['BSCALE'] == 2.0
        assert h[0].data.tolist() == [1, 1, 1, 3, 5, 5, 5, 7, 9, 9]
        assert h[0].data.dtype == np.float32


def test_uint16_roundtrip(tmp_path):
    path = str(tmp_path / 'u.fits')
    d = np.array([0, 1, 65535], dtype=np.uint16)
    fits.PrimaryHDU(d).writeto(path)
    with fits.open(path, uint=True) as h:
        assert h[0].data.dtype == np.uint16
        assert list(h[0].data) == [0, 1, 65535]
    with fits.open(path, uint=False) as h:
        assert h[0].data.dtype != np.uint16


# ---------------------------------------------------------------- HDUList / IO
def test_hdulist_write_read_and_lookup(tmp_path):
    path = str(tmp_path / 'l.fits')
    hl = fits.HDUList([fits.PrimaryHDU(),
                       fits.ImageHDU(np.arange(4), name='A'),
                       fits.ImageHDU(np.arange(6), name='B')])
    hl.writeto(path)
    with fits.open(path) as h:
        assert len(h) == 3
        assert h['A'].data.size == 4
        assert h[('B', 1)].data.size == 6
        assert h.index_of('B') == 2
        with pytest.raises(KeyError):
            h['MISSING']
        with pytest.raises(IndexError):
            h[10]
        info = h.info(output=False)
        assert len(info) == 3 and info[0][1] == 'PRIMARY'


def test_writeto_overwrite(tmp_path):
    path = str(tmp_path / 'o.fits')
    hdu = fits.PrimaryHDU()
    hdu.writeto(path)
    with pytest.raises(OSError):
        hdu.writeto(path)
    hdu.writeto(path, overwrite=True)


def test_hdulist_first_image_hdu_converted_to_primary():
    hl = fits.HDUList()
    hl.append(fits.ImageHDU(np.zeros(2)))
    assert isinstance(hl[0], fits.PrimaryHDU)
    assert len(hl) == 1


def test_open_modes_update_and_readonly(tmp_path):
    path = str(tmp_path / 'm.fits')
    fits.PrimaryHDU(np.zeros(3)).writeto(path)
    with fits.open(path, mode='update') as h:
        h[0].header['FOO'] = 'bar'
    assert fits.getval(path, 'FOO') == 'bar'
    with fits.open(path, mode='readonly') as h:
        assert h[0].header['FOO'] == 'bar'
    with pytest.raises(ValueError):
        fits.open(path, mode='bogus')


def test_open_missing_file():
    with pytest.raises(OSError):
        fits.open('/nonexistent/file.fits')


def test_open_without_memmap(tmp_path):
    path = str(tmp_path / 'mm.fits')
    fits.PrimaryHDU(np.arange(5.)).writeto(path)
    h = fits.open(path, memmap=False)
    assert h[0].data[2] == 2.0
    h.close()


# ---------------------------------------------------------------- Tables
def test_column_format_and_errors():
    c = fits.Column('a', 'E', unit='m')
    assert c.format == 'E'
    assert c.unit == 'm'
    assert c.array is None
    with pytest.raises(fits.VerifyError):
        fits.Column('a', 'NOTAFORMAT')
    with pytest.raises(KeyError):
        fits.ColDefs([c])['zzz']
    assert fits.ColDefs([c]).names == ['a']


def test_ascii_table():
    t = fits.TableHDU.from_columns(
        [fits.Column('n', format='I5', array=np.array([1, 22]))])
    assert t.header['XTENSION'] == 'TABLE'
    assert t.data['n'].tolist() == [1, 22]


# ---------------------------------------------------------------- convenience
def test_getval_setval_delval_getheader(tmp_path):
    path = str(tmp_path / 'c.fits')
    fits.writeto(path, np.zeros((2, 2)), header=Header([('OBJ', 'm31')]))
    assert fits.getval(path, 'OBJ') == 'm31'
    fits.setval(path, 'NEW', value=3, comment='c')
    assert fits.getheader(path)['NEW'] == 3
    fits.delval(path, 'NEW')
    assert 'NEW' not in fits.getheader(path)
    assert fits.getdata(path).shape == (2, 2)
    data, hdr = fits.getdata(path, header=True)
    assert hdr['OBJ'] == 'm31'


def test_append_and_getdata_ext(tmp_path):
    path = str(tmp_path / 'ap.fits')
    fits.writeto(path, np.zeros(2))
    fits.append(path, np.arange(3), header=Header([('EXTNAME', 'X')]))
    assert fits.getdata(path, extname='X').tolist() == [0, 1, 2]
    assert fits.getdata(path, ext=1).tolist() == [0, 1, 2]


# ---------------------------------------------------------------- diff / verify
def test_fitsdiff_identical_and_different():
    a = fits.HDUList([fits.PrimaryHDU(np.zeros(3))])
    b = fits.HDUList([fits.PrimaryHDU(np.zeros(3))])
    assert fits.FITSDiff(a, b).identical
    b[0].data[1] = 5
    assert not fits.FITSDiff(a, b).identical


def test_headerdiff_keyword_differences():
    d = fits.HeaderDiff(Header([('A', 1)]), Header([('A', 2), ('B', 1)]))
    assert not d.identical
    assert d.diff_keyword_values == {'A': [(1, 2)]}
    assert d.diff_keywords == ([], ['B'])
