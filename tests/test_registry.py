"""Unit tests for the backend registry (no simulator binaries needed)."""

import pytest

from pade.backends import get_results_reader, get_simulator


def test_simulators_resolve():
    from pade.backends.ngspice.simulator import NgspiceSimulator
    from pade.backends.spectre.simulator import SpectreSimulator
    from pade.backends.vacask.simulator import VacaskSimulator
    from pade.backends.xyce.simulator import XyceSimulator

    assert get_simulator('ngspice') is NgspiceSimulator
    assert get_simulator('spectre') is SpectreSimulator
    assert get_simulator('xyce') is XyceSimulator
    assert get_simulator('vacask') is VacaskSimulator


def test_readers_resolve():
    from pade.backends.ngspice import results_reader as ng
    from pade.backends.vacask import results_reader as vc
    from pade.backends.xyce import results_reader as xy

    assert get_results_reader('ngspice') is ng.read_raw
    assert get_results_reader('xyce') is xy.read_raw
    assert get_results_reader('vacask') is vc.read_raw


def test_unknown_names_raise():
    with pytest.raises(ValueError, match='Unknown simulator'):
        get_simulator('hspice')
    with pytest.raises(ValueError, match='Unknown results-reader'):
        get_results_reader('hspice')


def test_spectre_reader_raises():
    with pytest.raises(ValueError, match='psf-utils'):
        get_results_reader('spectre')
