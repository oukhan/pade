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

from pade.backends import nutmeg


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
    var_names, _var_types, values = nutmeg.parse_file(path)
    if normalize:
        var_names = [_normalize_name(name) for name in var_names]
    return nutmeg.build_result(var_names, values)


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
