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
    path = Path(path)
    text = path.read_text()

    # A rawfile may contain multiple plots (appended); parse only the last.
    sections = text.split('Title:')
    if len(sections) > 1:
        text = 'Title:' + sections[-1]

    idx = text.rfind('Values:\n')
    if idx < 0:
        raise ValueError(f'No "Values:" section found in {path}')
    header = text[:idx]
    body = text[idx + len('Values:\n'):]

    n_vars = None
    n_points = None
    is_complex = False
    var_names: list[str] = []
    var_types: list[str] = []
    in_vars = False

    for line in header.splitlines():
        stripped = line.strip()

        if stripped.startswith('Flags:') and 'complex' in stripped.lower():
            is_complex = True
        elif stripped.startswith('No. Variables:'):
            n_vars = int(stripped.split(':')[1])
        elif stripped.startswith('No. Points:'):
            n_points = int(stripped.split(':')[1])
        elif stripped == 'Variables:':
            in_vars = True
        elif in_vars:
            if not stripped or stripped.startswith('Values') or stripped.startswith('Binary'):
                break
            # Format: index  name  type
            parts = stripped.split()
            var_names.append(parts[1])
            var_types.append(parts[2] if len(parts) > 2 else '')

    if n_vars is None or n_points is None:
        raise ValueError(f'Could not parse header in {path}')
    if len(var_names) != n_vars:
        raise ValueError(
            f'Expected {n_vars} variables, found {len(var_names)} in {path}'
        )

    if normalize:
        var_names = [_normalize_name(name, vtype)
                     for name, vtype in zip(var_names, var_types)]

    if is_complex:
        return _parse_complex(body, n_points, n_vars, var_names)
    return _parse_real(body, n_points, n_vars, var_names)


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


def _parse_real(body: str, n_points: int, n_vars: int,
                var_names: list[str]) -> dict[str, np.ndarray]:
    """Parse real-valued data (tran, dc, op)."""
    values = np.empty((n_points, n_vars), dtype=np.float64)
    tokens = body.split()

    pos = 0
    for i in range(n_points):
        pos += 1  # skip point index
        for j in range(n_vars):
            values[i, j] = float(tokens[pos])
            pos += 1

    return {name: values[:, i] for i, name in enumerate(var_names)}


def _parse_complex(body: str, n_points: int, n_vars: int,
                   var_names: list[str]) -> dict[str, np.ndarray]:
    """Parse complex-valued data (ac, noise).

    Xyce writes each value as ``re, im`` (comma followed by a space), so
    commas are treated as separators and each value consumes two tokens.
    The sweep variable (e.g. frequency) is stored as complex with zero
    imaginary part; its real part is returned as float64.
    """
    values = np.empty((n_points, n_vars), dtype=np.complex128)
    tokens = body.replace(',', ' ').split()

    pos = 0
    for i in range(n_points):
        pos += 1  # skip point index
        for j in range(n_vars):
            values[i, j] = complex(float(tokens[pos]), float(tokens[pos + 1]))
            pos += 2

    result: dict[str, np.ndarray] = {}
    for i, name in enumerate(var_names):
        col = values[:, i]
        if name == 'frequency' or np.all(col.imag == 0):
            result[name] = col.real
        else:
            result[name] = col
    return result
