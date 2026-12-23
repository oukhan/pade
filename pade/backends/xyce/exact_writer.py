"""
Exact netlist writer for Xyce.

`pade.backends.ngspice.exact_writer.ExactNetlistWriter` in the Xyce
dialect: the same items, order, values and ``.end`` (see that module).
Only what Xyce spells differently changes, and where the stock
`XyceNetlistWriter` would guess, this one refuses:

- the file extension is ``.cir``;
- ``Options('<package>', **kv)`` -> ``.options <package> k=v ...``; the
  package must be one Xyce knows (`OPTION_PACKAGES`). There is no
  key-to-package grouping and nothing is dropped: an unknown package is
  an error;
- ``Save`` is refused: Xyce has no ``.save`` (state the output with a raw
  ``.print`` line);
- a B source's expression is written verbatim (Xyce needs it in braces:
  write ``expr='{...}'``);
- everything else -- including ``.dc <param> list ...`` and the generic
  ``.<type> k=v`` analysis that writes ``.sens`` -- is the ngspice
  writer's.
"""

from pade.backends.ngspice.exact_writer import ExactNetlistWriter as _Spice
from pade.backends.xyce.netlist_writer import OPTION_PACKAGES
from pade.statement import Options, Save


class ExactNetlistWriter(_Spice):
    """Writes an ordered item sequence as a Xyce deck, byte for byte."""

    extension = '.cir'
    dialect = 'xyce'

    def _format_options(self, o: Options) -> str:
        package = o.name.lower()
        if package not in OPTION_PACKAGES:
            raise ValueError(
                f'{o!r}: a Xyce .options card names its package; '
                f'{o.name!r} is not one of {sorted(OPTION_PACKAGES)}')
        if not o.params:
            raise ValueError(f'{o!r}: an options card with no option')
        return f'.options {package} {self._kv(o.params)}'

    def _format_save(self, s: Save) -> str:
        raise ValueError(f'{s!r}: Xyce has no .save; write the output as a '
                         'raw .print line')
