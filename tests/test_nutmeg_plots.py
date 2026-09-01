"""Unit tests for multi-plot nutmeg rawfile parsing (static fixture).

A rawfile is not always one plot. ngspice writes two for a `.noise`
analysis — the per-frequency spectral densities first, the integrated
totals last — and appends a plot per re-run. `parse_file` keeps the last,
which is what every single-analysis caller wants; `parse_plots` reaches
the rest.

The fixture is a binary raw from an ngspice `.noise` on a 1k/1k divider,
whose flat output density is analytically sqrt(4kTR) at R = 500 ohm.
"""

from pathlib import Path

import numpy as np
import pytest

from pade.backends import nutmeg
from pade.backends.ngspice.results_reader import read_raw, read_raw_plots

FIXTURES = Path(__file__).parent / 'fixtures'
NOISE = FIXTURES / 'ngspice_noise_bin.raw'


def test_noise_raw_carries_two_plots():
    plots = read_raw_plots(NOISE)
    assert len(plots) == 2
    assert set(plots[0]) == {'frequency', 'onoise_spectrum',
                             'inoise_spectrum'}
    assert set(plots[1]) == {'v(onoise_total)', 'v(inoise_total)'}


def test_spectrum_is_the_first_plot_and_swept():
    spectrum = read_raw_plots(NOISE)[0]
    f = spectrum['frequency']
    assert len(f) == 61
    assert np.all(np.diff(f) > 0)
    assert f[0] == pytest.approx(1.0) and f[-1] == pytest.approx(1e6)

    # A 1k/1k divider is a 500 ohm source: sqrt(4kTR) at 300.15 K.
    expected = np.sqrt(4 * 1.380649e-23 * 300.15 * 500.0)
    assert np.allclose(spectrum['onoise_spectrum'], expected, rtol=0.02)


def test_read_raw_still_returns_the_last_plot():
    """The compatibility guard: parse_plots grew underneath parse_file,
    and every existing caller reads through the latter."""
    last = read_raw(NOISE)
    tail = read_raw_plots(NOISE)[-1]
    assert list(last) == list(tail)
    for key in last:
        assert np.array_equal(last[key], tail[key])


def test_totals_plot_has_one_point():
    totals = read_raw_plots(NOISE)[-1]
    for arr in totals.values():
        assert arr.shape == (1,)
        assert np.isfinite(arr[0]) and arr[0] > 0


def test_single_plot_file_is_one_section():
    """A tran raw has no second plot; parse_plots must not invent one."""
    plots = read_raw_plots(FIXTURES / 'ngspice_tran_bin.raw')
    assert len(plots) == 1
    assert set(plots[0]) == {'time', 'v(in)', 'v(out)', 'i(v1)'}


def test_sections_are_measured_not_split_on_title():
    """Binary payloads are arbitrary float64 bytes and may contain
    b'Title:'. Section ends come from No. Points x No. Variables, so the
    section count must match the number of real plot headers."""
    buf = NOISE.read_bytes()
    assert buf.count(b'Title:') == 2
    assert len(nutmeg._plot_sections(buf, str(NOISE))) == 2
    for sec in nutmeg._plot_sections(buf, str(NOISE)):
        assert sec.startswith(b'Title:')
