"""
Shared nutmeg rawfile parsing (ASCII and binary).

The ngspice, Xyce and VACASK backends all emit the classic nutmeg rawfile
format (Title/Plotname/Flags/No. Variables/No. Points/Variables:/ then a
``Values:`` ASCII block or a ``Binary:`` float64 block). This module holds
the common parsing core; each backend's results_reader keeps its own file
resolution and variable-name normalization.

Dialect variations handled here:
- appended plots (re-runs): only the last plot is parsed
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

    Returns:
        (var_names, var_types, values) where values is an (n_points, n_vars)
        array — complex128 for complex plots (ac, noise), float64 otherwise.
    """
    path = Path(path)
    buf = path.read_bytes()

    # A rawfile may contain multiple plots (appended on re-run); parse only
    # the last one. (A binary payload could in principle contain the byte
    # sequence 'Title:'; per-run output files make that a non-issue here.)
    sections = buf.split(b'Title:')
    if len(sections) > 1:
        buf = b'Title:' + sections[-1]

    bidx = buf.find(_BINARY_MARKER)
    if bidx < 0:
        return parse_text(buf.decode('utf-8', 'replace'), source=str(path))

    header = buf[:bidx].decode('utf-8', 'replace')
    var_names, var_types, n_points, is_complex = _parse_header(
        header, str(path))
    payload = buf[bidx + len(_BINARY_MARKER):]
    values = _parse_binary(payload, n_points, len(var_names), is_complex,
                           str(path))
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
