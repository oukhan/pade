"""Smoke tests running the real Xyce binary on an RC lowpass.

Skipped cleanly when Xyce is not on PATH.
"""

import shutil

import numpy as np
import pytest

from pade.backends.xyce.results_reader import read_raw
from pade.backends.xyce.simulator import XyceSimulator
from pade.core.testbench import Testbench
from pade.statement import Analysis, Save
from pade.stdlib import C, R, V

pytestmark = pytest.mark.skipif(
    shutil.which('Xyce') is None, reason='Xyce not installed')

R_VAL = 1e3
C_VAL = 1e-9
F_POLE = 1 / (2 * np.pi * R_VAL * C_VAL)


class RCLowpassTB(Testbench):
    def __init__(self, **source_params):
        super().__init__('tb_rc_xyce_smoke')
        self.add_cell(V, 'V1', **source_params)
        self.V1.connect(['p', 'n'], ['in', '0'])
        self.add_cell(R, 'R1', r=R_VAL)
        self.R1.connect(['p', 'n'], ['in', 'out'])
        self.add_cell(C, 'C1', c=C_VAL)
        self.C1.connect(['p', 'n'], ['out', '0'])


def simulate(tmp_path, tb, statements, identifier):
    sim = XyceSimulator(output_dir=tmp_path)
    raw = sim.simulate(tb, statements, identifier, show_output=False)
    return read_raw(raw)


def test_tran(tmp_path):
    tb = RCLowpassTB(type='pulse', v1=0, v2=1, td=1e-6,
                     pw=20e-6, per=40e-6)
    data = simulate(tmp_path, tb, [Analysis('tran', stop=10e-6, step=10e-9),
                                   Save(['out'])], 'tran')
    assert data['v(out)'][0] == 0.0
    # RC = 1 us, 9 time constants after the 1 us edge: settled to Vin/2... no,
    # full swing: pulse drives 0 -> 1, output settles to 1 within 1%
    assert abs(data['v(out)'][-1] - 1.0) < 0.01


def test_ac(tmp_path):
    tb = RCLowpassTB(dc=0.5, ac=1.0)
    data = simulate(tmp_path, tb,
                    [Analysis('ac', variation='dec', points=10,
                              start=1, stop=1e9)], 'ac')
    mag = np.abs(data['v(out)'])
    freq = data['frequency']
    assert abs(mag[0] - 1.0) < 1e-3
    # -3 dB at the pole
    idx = int(np.argmin(np.abs(freq - F_POLE)))
    assert abs(mag[idx] - 1 / np.sqrt(2)) < 0.05
    # One decade past the pole: at least ~19 dB down vs passband
    idx10 = int(np.argmin(np.abs(freq - 10 * F_POLE)))
    assert mag[idx10] < 0.11


def test_op(tmp_path):
    tb = Testbench('tb_div_xyce_smoke')
    tb.add_cell(V, 'V1', dc=1.0)
    tb.V1.connect(['p', 'n'], ['in', '0'])
    tb.add_cell(R, 'R1', r=1e3)
    tb.R1.connect(['p', 'n'], ['in', 'out'])
    tb.add_cell(R, 'R2', r=1e3)
    tb.R2.connect(['p', 'n'], ['out', '0'])
    data = simulate(tmp_path, tb, [Analysis('op')], 'op')
    assert abs(data['v(out)'][0] - 0.5) < 1e-9
