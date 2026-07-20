"""Backend implementations for PADE.

Backends can be imported directly (``from pade.backends.xyce.simulator
import XyceSimulator``) or resolved by name through the registry helpers
below, which lazy-import so that loading one backend never drags in the
others.
"""

from typing import Callable

SIMULATOR_BACKENDS = ('ngspice', 'spectre', 'xyce', 'vacask')
READER_BACKENDS = ('ngspice', 'xyce', 'vacask')


def get_simulator(name: str) -> type:
    """Resolve a Simulator class by backend name.

    Example:
        Sim = get_simulator('xyce')
        raw = Sim(output_dir='./sim').simulate(tb, statements, 'run1')
    """
    if name == 'ngspice':
        from pade.backends.ngspice.simulator import NgspiceSimulator
        return NgspiceSimulator
    if name == 'spectre':
        from pade.backends.spectre.simulator import SpectreSimulator
        return SpectreSimulator
    if name == 'xyce':
        from pade.backends.xyce.simulator import XyceSimulator
        return XyceSimulator
    if name == 'vacask':
        from pade.backends.vacask.simulator import VacaskSimulator
        return VacaskSimulator
    raise ValueError(
        f'Unknown simulator backend {name!r}; valid: {SIMULATOR_BACKENDS}')


def get_results_reader(name: str) -> Callable:
    """Resolve a backend's read_raw function by name.

    ngspice/xyce/vacask readers share the results contract
    (dict[str, np.ndarray], normalized variable names). Spectre has no
    in-tree reader (results are PSF; use the psf-utils package).
    """
    if name == 'ngspice':
        from pade.backends.ngspice.results_reader import read_raw
        return read_raw
    if name == 'xyce':
        from pade.backends.xyce.results_reader import read_raw
        return read_raw
    if name == 'vacask':
        from pade.backends.vacask.results_reader import read_raw
        return read_raw
    if name == 'spectre':
        raise ValueError(
            'spectre has no in-tree results reader; parse PSF results with '
            'the psf-utils package instead')
    raise ValueError(
        f'Unknown results-reader backend {name!r}; valid: {READER_BACKENDS}')
