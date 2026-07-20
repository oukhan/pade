"""
Xyce simulation results reader.

Parses Xyce ASCII rawfiles (produced with ``Xyce -r <file> -a``) into numpy
arrays. The format is the classic nutmeg rawfile, with Xyce-specific naming:
node voltages appear as bare upper-case node names (``OUT``), currents as
``V1#branch``, and complex values are written as ``re, im`` (comma + space).

By default variable names are normalized to the ngspice convention that PADE
consumers index (``time``, ``v(out)``, ``i(v1)``, all lower-case), so results
are drop-in interchangeable with ``pade.backends.ngspice.results_reader``.
"""

from pathlib import Path

import numpy as np

from pade.backends import nutmeg


def read_raw(path: str | Path, normalize: bool = True) -> dict[str, np.ndarray]:
    """
    Read a Xyce ASCII rawfile.

    Handles both real-valued analyses (tran, dc, op) and complex-valued
    analyses (ac, noise). Complex data is returned as ``numpy.complex128``
    arrays; real data (and the sweep variable) as ``numpy.float64``.

    Args:
        path: Path to the rawfile (produced with ``-r <file> -a``).
        normalize: Map names to the ngspice convention (``OUT`` -> ``v(out)``,
            ``V1#branch`` -> ``i(v1)``). False returns verbatim names.

    Returns:
        Dict mapping variable name to numpy array.

    Example:
        data = read_raw('sim/run/output.raw')
        time = data['time']
        vout = data['v(out)']
    """
    var_names, var_types, values = nutmeg.parse_file(path)
    if normalize:
        var_names = [_normalize_name(name, vtype)
                     for name, vtype in zip(var_names, var_types)]
    return nutmeg.build_result(var_names, values)


def _normalize_name(name: str, vtype: str) -> str:
    """Map a Xyce rawfile variable name to the ngspice naming convention."""
    lower = name.lower()
    if lower in ('time', 'frequency', 'sweep'):
        return lower
    if lower.endswith('#branch'):
        return f'i({lower[:-len("#branch")]})'
    if (lower.startswith('v(') or lower.startswith('i(')) and lower.endswith(')'):
        return lower
    if vtype == 'voltage':
        return f'v({lower})'
    if vtype == 'current':
        return f'i({lower})'
    return lower
