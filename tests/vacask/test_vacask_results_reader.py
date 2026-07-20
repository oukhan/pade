"""Unit tests for the VACASK rawfile reader (static fixtures, no binary needed).

Fixtures were captured from a real VACASK run on an RC lowpass
(v1 in-0 pulse 0->1 at 1u, r1 in-out 1k, c1 out-0 1n) with
`options rawfile="ascii"`.
"""

import shutil
from pathlib import Path

import numpy as np
import pytest

from pade.backends.vacask.results_reader import read_raw

FIXTURES = Path(__file__).parent / 'fixtures'


def test_tran_normalized_keys_and_dtypes():
    data = read_raw(FIXTURES / 'vacask_tran.raw')
    assert set(data.keys()) == {'time', 'v(in)', 'v(out)', 'i(v1)'}
    for arr in data.values():
        assert arr.dtype == np.float64
        assert len(arr) == len(data['time'])


def test_tran_waveform_values():
    data = read_raw(FIXTURES / 'vacask_tran.raw')
    # Pulse 0->1 at 1u, RC = 1u, stop = 10u
    assert data['v(in)'][0] == 0.0
    assert data['v(in)'][-1] == 1.0
    assert data['v(out)'][-1] > 0.99
    assert np.all(np.diff(data['time']) > 0)


def test_tran_verbatim_names():
    data = read_raw(FIXTURES / 'vacask_tran.raw', normalize=False)
    assert set(data.keys()) == {'time', 'in', 'out', 'v1:flow(br)'}


def test_ac_complex_data():
    data = read_raw(FIXTURES / 'vacask_ac.raw')
    assert set(data.keys()) == {'frequency', 'v(in)', 'v(out)', 'i(v1)'}
    assert data['frequency'].dtype == np.float64
    assert data['v(out)'].dtype == np.complex128
    mag = np.abs(data['v(out)'])
    assert abs(mag[0] - 1.0) < 1e-3
    assert mag[-1] < 1e-3
    # Pole at 1/(2*pi*R*C) ~ 159 kHz: magnitude ~ 1/sqrt(2) there
    f3db = 1 / (2 * np.pi * 1e3 * 1e-9)
    idx = int(np.argmin(np.abs(data['frequency'] - f3db)))
    assert abs(mag[idx] - 1 / np.sqrt(2)) < 0.05


def test_op_single_point():
    data = read_raw(FIXTURES / 'vacask_op.raw')
    assert set(data.keys()) == {'v(in)', 'v(out)', 'i(v1)'}
    assert len(data['v(out)']) == 1


def test_dc_sweep_vector():
    data = read_raw(FIXTURES / 'vacask_dc.raw')
    # Sweep vector keeps its own name; nodes follow the source at DC
    assert 'sweep' not in data  # sweep in this fixture was named 'vs'
    assert set(data.keys()) == {'v(vs)', 'v(in)', 'v(out)', 'i(v1)'}
    assert np.allclose(data['v(out)'], data['v(in)'])


def test_directory_selection(tmp_path):
    shutil.copy(FIXTURES / 'vacask_tran.raw', tmp_path / 'tran1.raw')
    # Single rawfile: found without disambiguation
    data = read_raw(tmp_path)
    assert 'time' in data
    # Several rawfiles: analysis= required
    shutil.copy(FIXTURES / 'vacask_ac.raw', tmp_path / 'ac1.raw')
    with pytest.raises(ValueError, match='analysis'):
        read_raw(tmp_path)
    data = read_raw(tmp_path, analysis='ac1')
    assert 'frequency' in data
    with pytest.raises(FileNotFoundError):
        read_raw(tmp_path, analysis='nope')
