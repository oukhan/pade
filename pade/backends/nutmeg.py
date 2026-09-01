"""
Shared nutmeg rawfile parsing (ASCII and binary).

The ngspice, Xyce and VACASK backends all emit the classic nutmeg rawfile
format (Title/Plotname/Flags/No. Variables/No. Points/Variables:/ then a
``Values:`` ASCII block or a ``Binary:`` float64 block). This module holds
the common parsing core; each backend's results_reader keeps its own file
resolution and variable-name normalization.

Dialect variations handled here:
- multiple plots in one file (appended re-runs, and the two plots a
  ``.noise`` analysis writes): ``parse_plots`` returns all of them,
  ``parse_file`` returns the last
- padded header fields (Xyce pads 'No. Points:')
- ASCII complex pairs written as ``re,im`` (ngspice, VACASK) or ``re, im``
  (Xyce)
- binary payloads: little-endian float64, complex as interleaved re/im
  pairs (ngspice default format; Xyce ``-r`` without ``-a``). VACASK's
  binary format is a nonstandard padded layout and is NOT supported —
  the VACASK backend always requests ASCII.
"""

from pathlib import Path

import numpy as np

_BINARY_MARKER = b'Binary:\n'
_VALUES_MARKER = 'Values:\n'


def parse_file(path: str | Path) -> tuple[list[str], list[str], np.ndarray]:
    """Parse a nutmeg rawfile (ASCII or binary, auto-detected).

    Returns the LAST plot in the file, which is the one a single-analysis
    run writes and the one every existing caller expects. Use
    ``parse_plots`` when the earlier plots matter — a ``.noise`` analysis
    writes the spectral densities first and the integrated totals last, so
    this function alone cannot reach the spectrum.

    Returns:
        (var_names, var_types, values) where values is an (n_points, n_vars)
        array — complex128 for complex plots (ac, noise), float64 otherwise.
    """
    return parse_plots(path)[-1]


def parse_plots(
    path: str | Path,
) -> list[tuple[list[str], list[str], np.ndarray]]:
    """Parse EVERY plot in a nutmeg rawfile, in file order.

    A rawfile carries more than one plot in two ordinary cases: analyses
    appended by a re-run, and a single ``.noise`` analysis, which writes
    the per-frequency spectral densities and then the integrated totals.

    Returns:
        One (var_names, var_types, values) tuple per plot. Never empty:
        a file with no ``Title:`` at all is treated as one plot, which is
        how a bare header-and-values fragment used to parse.
    """
    path = Path(path)
    buf = path.read_bytes()
    return [_parse_section(sec, str(path))
            for sec in _plot_sections(buf, str(path))]


def _plot_sections(buf: bytes, source: str) -> list[bytes]:
    """Cut a rawfile into one buffer per plot.

    Sections are MEASURED, not searched. Splitting on ``b'Title:'`` is
    what this module used to do, and it is unsound for binary payloads:
    those are arbitrary little-endian float64 bytes and can contain that
    sequence by chance. The header states ``No. Points`` and ``No.
    Variables``, which fixes the payload length exactly, so each binary
    section's end is computed and the next section starts there. ASCII
    bodies hold no such hazard and end at the next line-initial
    ``Title:``.
    """
    sections: list[bytes] = []
    pos, n = 0, len(buf)
    while pos < n:
        start = buf.find(b'Title:', pos)
        if start < 0:
            break
        bidx = buf.find(_BINARY_MARKER, start)
        vidx = buf.find(_VALUES_MARKER.encode(), start)
        if bidx >= 0 and (vidx < 0 or bidx < vidx):
            header = buf[start:bidx].decode('utf-8', 'replace')
            var_names, _types, n_points, is_complex = _parse_header(
                header, source)
            per = 2 if is_complex else 1
            end = (bidx + len(_BINARY_MARKER)
                   + n_points * len(var_names) * per * 8)
        elif vidx >= 0:
            nxt = buf.find(b'\nTitle:', vidx)
            end = n if nxt < 0 else nxt + 1
        else:
            end = n
        sections.append(buf[start:min(end, n)])
        pos = max(end, start + 1)
    return sections or [buf]


def _parse_section(buf: bytes, source: str
                   ) -> tuple[list[str], list[str], np.ndarray]:
    """Parse one plot section (ASCII or binary, auto-detected)."""
    bidx = buf.find(_BINARY_MARKER)
    if bidx < 0:
        return parse_text(buf.decode('utf-8', 'replace'), source=source)

    header = buf[:bidx].decode('utf-8', 'replace')
    var_names, var_types, n_points, is_complex = _parse_header(header, source)
    payload = buf[bidx + len(_BINARY_MARKER):]
    values = _parse_binary(payload, n_points, len(var_names), is_complex,
                           source)
    return var_names, var_types, values


def parse_text(text: str, source: str = '<string>') -> tuple[list[str], list[str], np.ndarray]:
    """Parse ASCII nutmeg rawfile content. See parse_file."""
    sections = text.split('Title:')
    if len(sections) > 1:
        text = 'Title:' + sections[-1]

    idx = text.rfind(_VALUES_MARKER)
    if idx < 0:
        raise ValueError(f'No "Values:" section found in {source}')
    header = text[:idx]
    body = text[idx + len(_VALUES_MARKER):]

    var_names, var_types, n_points, is_complex = _parse_header(header, source)

    if is_complex:
        values = _parse_complex(body, n_points, len(var_names))
    else:
        values = _parse_real(body, n_points, len(var_names))
    return var_names, var_types, values


def build_result(var_names: list[str], values: np.ndarray) -> dict[str, np.ndarray]:
    """Map columns to a name->array dict.

    For complex data the sweep variable (named 'frequency', or any column
    whose imaginary part is identically zero) is returned as real float64.
    """
    result: dict[str, np.ndarray] = {}
    for i, name in enumerate(var_names):
        col = values[:, i]
        if np.iscomplexobj(col) and (name == 'frequency' or np.all(col.imag == 0)):
            result[name] = col.real
        else:
            result[name] = col
    return result


def _parse_header(header: str, source: str) -> tuple[list[str], list[str], int, bool]:
    """Parse the ASCII header lines shared by both raw formats.

    Returns (var_names, var_types, n_points, is_complex).
    """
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
        raise ValueError(f'Could not parse header in {source}')
    if len(var_names) != n_vars:
        raise ValueError(
            f'Expected {n_vars} variables, found {len(var_names)} in {source}'
        )
    return var_names, var_types, n_points, is_complex


def _parse_binary(payload: bytes, n_points: int, n_vars: int,
                  is_complex: bool, source: str) -> np.ndarray:
    """Parse a binary payload: little-endian float64, complex interleaved."""
    per = 2 if is_complex else 1
    expected = n_points * n_vars * per * 8
    if len(payload) < expected:
        raise ValueError(
            f'Binary payload truncated in {source}: '
            f'{len(payload)} bytes, expected {expected}'
        )
    flat = np.frombuffer(payload[:expected], dtype='<f8')
    if is_complex:
        pairs = flat.reshape(n_points, n_vars * 2)
        return (pairs[:, ::2] + 1j * pairs[:, 1::2]).astype(np.complex128)
    return flat.reshape(n_points, n_vars).astype(np.float64)


def _parse_real(body: str, n_points: int, n_vars: int) -> np.ndarray:
    """Parse ASCII real-valued data (tran, dc, op)."""
    values = np.empty((n_points, n_vars), dtype=np.float64)
    tokens = body.split()

    pos = 0
    for i in range(n_points):
        pos += 1  # skip point index
        for j in range(n_vars):
            values[i, j] = float(tokens[pos])
            pos += 1
    return values


def _parse_complex(body: str, n_points: int, n_vars: int) -> np.ndarray:
    """Parse ASCII complex-valued data (ac, noise).

    Commas are treated as separators so each value consumes two tokens;
    this covers both the ``re,im`` (ngspice, VACASK) and ``re, im`` (Xyce)
    spellings.
    """
    values = np.empty((n_points, n_vars), dtype=np.complex128)
    tokens = body.replace(',', ' ').split()

    pos = 0
    for i in range(n_points):
        pos += 1  # skip point index
        for j in range(n_vars):
            values[i, j] = complex(float(tokens[pos]), float(tokens[pos + 1]))
            pos += 2
    return values
