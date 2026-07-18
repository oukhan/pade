"""
VACASK simulation results reader.

Parses VACASK ASCII rawfiles (produced with ``options rawfile="ascii"``)
into numpy arrays. The format is the classic nutmeg rawfile; VACASK names
node voltages by bare node name (``out``), branch currents as
``v1:flow(br)``, and instance output variables as ``inst.var``.

By default variable names are normalized to the ngspice convention that
PADE consumers index (``time``, ``v(out)``, ``i(v1)``, all lower-case), so
results are drop-in interchangeable with
``pade.backends.ngspice.results_reader``.

VACASK writes one rawfile per analysis (``<analysis_name>.raw``) into the
simulation directory; read_raw() accepts either the rawfile path or the
directory (with ``analysis=`` to disambiguate when several exist).
"""

from pathlib import Path

import numpy as np


def read_raw(path: str | Path, analysis: str | None = None,
             normalize: bool = True) -> dict[str, np.ndarray]:
    """
    Read a VACASK ASCII rawfile.

    Handles both real-valued analyses (tran, dc, op) and complex-valued
    analyses (ac, noise). Complex data is returned as ``numpy.complex128``
    arrays; real data (and the sweep variable) as ``numpy.float64``.

    Args:
        path: Rawfile path, or a simulation directory containing rawfiles.
        analysis: Analysis name selecting ``<analysis>.raw`` when path is a
            directory holding results from several analyses.
        normalize: Map names to the ngspice convention (``out`` -> ``v(out)``,
            ``v1:flow(br)`` -> ``i(v1)``). False returns verbatim names.

    Returns:
        Dict mapping variable name to numpy array.

    Example:
        data = read_raw('sim/run/tran.raw')
        time = data['time']
        vout = data['v(out)']
    """
    path = _resolve_raw_path(Path(path), analysis)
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
            var_names.append(stripped.split()[1])

    if n_vars is None or n_points is None:
        raise ValueError(f'Could not parse header in {path}')
    if len(var_names) != n_vars:
        raise ValueError(
            f'Expected {n_vars} variables, found {len(var_names)} in {path}'
        )

    if normalize:
        var_names = [_normalize_name(name) for name in var_names]

    if is_complex:
        return _parse_complex(body, n_points, n_vars, var_names)
    return _parse_real(body, n_points, n_vars, var_names)


def _resolve_raw_path(path: Path, analysis: str | None) -> Path:
    """Resolve a rawfile from a file path or a simulation directory."""
    if not path.is_dir():
        return path
    if analysis is not None:
        candidate = path / f'{analysis}.raw'
        if not candidate.exists():
            raise FileNotFoundError(f'No rawfile {candidate}')
        return candidate
    raws = sorted(path.glob('*.raw'))
    if not raws:
        raise FileNotFoundError(f'No rawfiles in {path}')
    if len(raws) > 1:
        names = ', '.join(r.stem for r in raws)
        raise ValueError(
            f'Multiple rawfiles in {path} ({names}); '
            f'pass analysis=<name> to select one'
        )
    return raws[0]


def _normalize_name(name: str) -> str:
    """Map a VACASK rawfile variable name to the ngspice naming convention."""
    lower = name.lower()
    if lower in ('time', 'frequency', 'sweep'):
        return lower
    if lower.endswith(':flow(br)'):
        return f'i({lower[:-len(":flow(br)")]})'
    if (lower.startswith('v(') or lower.startswith('i(')) and lower.endswith(')'):
        return lower
    if '.' in lower or ':' in lower:
        # instance output variables (e.g. 'i1.i'): keep verbatim lowercase
        return lower
    return f'v({lower})'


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

    Each value is a ``re,im`` pair; commas are treated as separators so
    both ``re,im`` and ``re, im`` spellings parse. The sweep variable
    (e.g. frequency) is stored as complex with zero imaginary part; its
    real part is returned as float64.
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
