"""
NGspice simulation results reader.

Parses ngspice raw output files (ASCII format) into numpy arrays.
"""

from pathlib import Path

import numpy as np

from pade.backends import nutmeg


def read_raw(path: str | Path) -> dict[str, np.ndarray]:
    """
    Read an ngspice ASCII raw file.

    Handles both real-valued analyses (tran, dc, op) and complex-valued
    analyses (ac, noise).  Complex data is returned as ``numpy.complex128``
    arrays; real data as ``numpy.float64``.

    Args:
        path: Path to the raw file (produced with .options filetype=ascii).

    Returns:
        Dict mapping variable name (e.g. 'time', 'v(out)') to numpy array.

    Example:
        data = read_raw('sim/run/output.raw')
        time = data['time']
        vout = data['v(out)']
    """
    var_names, _var_types, values = nutmeg.parse_file(path)
    return nutmeg.build_result(var_names, values)


def read_raw_plots(path: str | Path) -> list[dict[str, np.ndarray]]:
    """Read EVERY plot in an ngspice raw file, in file order.

    ``read_raw`` returns only the last plot, which is all a single-analysis
    run writes. A ``.noise`` analysis writes two: the per-frequency
    spectral densities (``onoise_spectrum``, ``inoise_spectrum``) first,
    then the integrated totals. The spectrum is reachable only here.

    Args:
        path: Path to the ngspice raw file.

    Returns:
        One name->array dict per plot. The last element equals
        ``read_raw(path)``.
    """
    return [nutmeg.build_result(names, values)
            for names, _types, values in nutmeg.parse_plots(path)]
