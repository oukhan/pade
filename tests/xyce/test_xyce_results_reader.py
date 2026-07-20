"""Unit tests for the Xyce rawfile reader (static fixtures, no binary needed).

Fixtures were captured from real Xyce 7.10 runs on an RC lowpass
(V1 in 0, R1 in-out 1k, C1 out-0 1n) with `Xyce -r <file> -a`.
"""

from pathlib import Path

import numpy as np

from pade.backends.xyce.results_reader import read_raw

FIXTURES = Path(__file__).parent / 'fixtures'


def test_tran_normalized_keys_and_dtypes():
    data = read_raw(FIXTURES / 'xyce_tran.raw')
    assert set(data.keys()) == {'time', 'v(in)', 'v(out)', 'i(v1)'}
    for arr in data.values():
        assert arr.dtype == np.float64
        assert len(arr) == len(data['time'])
    assert len(data['time']) == 78


def test_tran_waveform_values():
    data = read_raw(FIXTURES / 'xyce_tran.raw')
    # Pulse 0->1 at 1u, RC = 1u, stop = 10u: input settles at 1, output follows
    assert data['v(in)'][0] == 0.0
    assert data['v(in)'][-1] == 1.0
    assert data['v(out)'][-1] > 0.99
    assert np.all(np.diff(data['time']) > 0)


def test_tran_verbatim_names():
    data = read_raw(FIXTURES / 'xyce_tran.raw', normalize=False)
    assert set(data.keys()) == {'time', 'IN', 'OUT', 'V1#branch'}


def test_ac_complex_data():
    data = read_raw(FIXTURES / 'xyce_ac.raw')
    assert set(data.keys()) == {'frequency', 'v(in)', 'v(out)', 'i(v1)'}
    # Sweep variable comes back real even though the file stores it complex
    assert data['frequency'].dtype == np.float64
    assert data['v(out)'].dtype == np.complex128
    # RC lowpass driven with ac mag 1: unity at 1 Hz, dead at 1 GHz
    mag = np.abs(data['v(out)'])
    assert abs(mag[0] - 1.0) < 1e-3
    assert mag[-1] < 1e-3
    # Pole at 1/(2*pi*R*C) ~ 159 kHz: magnitude ~ 1/sqrt(2) there
    f3db = 1 / (2 * np.pi * 1e3 * 1e-9)
    idx = int(np.argmin(np.abs(data['frequency'] - f3db)))
    assert abs(mag[idx] - 1 / np.sqrt(2)) < 0.05


def test_op_single_point():
    data = read_raw(FIXTURES / 'xyce_op.raw')
    # 1 V across a 1k/1k divider
    assert len(data['v(out)']) == 1
    assert abs(data['v(out)'][0] - 0.5) < 1e-9
    assert abs(data['v(in)'][0] - 1.0) < 1e-9
    assert abs(data['i(v1)'][0] + 0.5e-3) < 1e-9
    # Xyce's op plot carries a 'sweep' column; kept under its own name
    assert 'sweep' in data
