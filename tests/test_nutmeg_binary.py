"""Unit tests for binary nutmeg rawfile parsing (static fixtures).

Fixtures were captured from the same RC lowpass decks as the ASCII
fixtures: ngspice run without `.options filetype=ascii`, Xyce run with
`-r` but without `-a`.
"""

from pathlib import Path

import numpy as np

from pade.backends.ngspice.results_reader import read_raw as ngspice_read
from pade.backends.xyce.results_reader import read_raw as xyce_read

FIXTURES = Path(__file__).parent / 'fixtures'
XYCE_ASCII = Path(__file__).parent / 'xyce' / 'fixtures'


def test_ngspice_binary_tran():
    data = ngspice_read(FIXTURES / 'ngspice_tran_bin.raw')
    assert set(data.keys()) == {'time', 'v(in)', 'v(out)', 'i(v1)'}
    for arr in data.values():
        assert arr.dtype == np.float64
    assert np.all(np.diff(data['time']) > 0)
    assert data['v(out)'][-1] > 0.99


def test_xyce_binary_tran():
    data = xyce_read(FIXTURES / 'xyce_tran_bin.raw')
    assert set(data.keys()) == {'time', 'v(in)', 'v(out)', 'i(v1)'}
    assert data['v(out)'][-1] > 0.99


def test_xyce_binary_ac_complex():
    data = xyce_read(FIXTURES / 'xyce_ac_bin.raw')
    assert data['frequency'].dtype == np.float64
    assert data['v(out)'].dtype == np.complex128
    mag = np.abs(data['v(out)'])
    assert abs(mag[0] - 1.0) < 1e-3
    assert mag[-1] < 1e-3


def test_binary_matches_ascii():
    """Same Xyce sims captured in both formats parse to identical data."""
    for bin_name, ascii_name in [('xyce_tran_bin.raw', 'xyce_tran.raw'),
                                 ('xyce_ac_bin.raw', 'xyce_ac.raw')]:
        b = xyce_read(FIXTURES / bin_name)
        a = xyce_read(XYCE_ASCII / ascii_name)
        assert set(b.keys()) == set(a.keys())
        for key in a:
            # ASCII prints ~9 significant digits; binary is exact float64
            np.testing.assert_allclose(b[key], a[key], rtol=1e-7, atol=1e-12)
