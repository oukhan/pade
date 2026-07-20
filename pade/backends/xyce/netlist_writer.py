"""
Xyce netlist writer.

Xyce speaks a SPICE dialect close to ngspice's, so this writer subclasses
SpiceNetlistWriter and overrides only the dialect deltas:

- output extension is .cir
- no ``.options filetype=ascii`` — ASCII rawfiles come from the ``-a`` CLI flag
- no ``.save`` — with ``-r`` Xyce dumps all solution variables to the rawfile
- ``.options`` must name a Xyce package: ``.options timeint reltol=...``
- ``Include(selector='section=x')`` maps to ``.lib "path" x``
- behavioral B-source expressions must be brace-wrapped: ``V={expr}``
"""

from typing import Optional, Union

from pathlib import Path
from pade.backends.ngspice.netlist_writer import SpiceNetlistWriter
from pade.core.cell import Cell
from pade.statement import Statement, Options, Save, Include
from pade.logging import logger


# Valid first arguments to .options (Xyce Reference Guide, ch. 2.1.21)
OPTION_PACKAGES = {
    'timeint', 'device', 'nonlin', 'nonlin-tran', 'nonlin-hb', 'linsol',
    'linsol-hb', 'output', 'parser', 'op', 'pss', 'hbint', 'sensitivity',
    'restart', 'dist', 'measure',
}

# Common ngspice-style option keys -> owning Xyce package
KEY_TO_PACKAGE = {
    'reltol': 'timeint',
    'abstol': 'timeint',
    'method': 'timeint',
    'temp': 'device',
    'tnom': 'device',
    'gmin': 'device',
    'vntol': 'device',
}


class XyceNetlistWriter(SpiceNetlistWriter):
    """Generates SPICE netlists in the Xyce dialect."""

    def __init__(self, global_nets: str = '0'):
        # ascii_output=False suppresses the ngspice-only `.options filetype=ascii`;
        # ASCII rawfile output is requested via the -a command-line flag instead.
        super().__init__(global_nets=global_nets, ascii_output=False)

    def write_netlist(self, cell: Cell, output_dir: Union[str, Path],
                      statements: Optional[list[Statement]] = None) -> Path:
        """Write netlist to <cell_name>.cir and return its path."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / f'{cell.cell_name}.cir'
        with open(path, 'w') as f:
            f.write(self.generate_netlist(cell, statements))
        return path

    def _format_options(self, options: Options) -> str:
        """Format options grouped into `.options <package> k=v` lines."""
        if options.name.lower() in OPTION_PACKAGES:
            params = ' '.join(f'{k}={self._format_value(v)}'
                              for k, v in options.params.items())
            return f'.options {options.name.lower()} {params}'

        by_package: dict[str, list[str]] = {}
        for k, v in options.params.items():
            package = KEY_TO_PACKAGE.get(k.lower())
            if package is None:
                logger.warning(
                    f'Dropping option {k}={v}: no known Xyce package '
                    f'(use Options("<package>", ...) to state it explicitly)'
                )
                continue
            by_package.setdefault(package, []).append(
                f'{k}={self._format_value(v)}')
        return '\n'.join(f'.options {package} {" ".join(params)}'
                         for package, params in by_package.items())

    def _format_save(self, save: Save) -> str:
        """Xyce has no .save; the -r rawfile carries all solution variables."""
        return ('* save: handled by the -r rawfile '
                '(Xyce dumps all solution variables)')

    def _format_include(self, include: Include) -> str:
        """Sectioned includes use .lib; plain includes stay .include."""
        if include.selector:
            section = include.selector.removeprefix('section=')
            return f'.lib "{include.path}" {section}'
        return f'.include "{include.path}"'

    def _format_bsource(self, inst_name: str, nets: str, cell: Cell) -> str:
        """Format behavioral source; Xyce requires braces around the expression."""
        line = super()._format_bsource(inst_name, nets, cell)
        head, sep, expr = line.partition('=')
        if not expr.startswith('{'):
            line = f'{head}{sep}{{{expr}}}'
        return line
