"""ExactTestbench - a Testbench that remembers the ORDER of its deck.

The exact writers (`pade.backends.ngspice.exact_writer`,
`pade.backends.xyce.exact_writer`) write an ordered sequence of items
(raw lines, statements, subcircuit definitions, instances) and nothing
else. A plain `Testbench` keeps only its subcells, so it cannot say where
a comment, a model line or a definition goes between them. An
`ExactTestbench` keeps that order in `items`, so a simulator's
``prepare(cell, statements)`` (which calls
``writer.write_netlist(cell, dir, statements)``) can hand the exact
writer one object: the deck is ``tb.items`` followed by ``statements``.
"""

from typing import Optional

from pade.core.testbench import Testbench


class ExactTestbench(Testbench):
    """A Testbench with an ordered item list (`add`).

    Cells are still created with ``parent=tb`` (so their terminals can be
    connected by net name); `add` only records where each goes in the
    deck. An item may be added once only.
    """

    def __init__(self, name: Optional[str] = None, **kwargs) -> None:
        super().__init__(name, **kwargs)
        object.__setattr__(self, 'items', [])

    def add(self, *items):
        """Append items, in order; returns the last one (or None)."""
        for item in items:
            if any(item is seen for seen in self.items):
                raise ValueError(f'{item!r} is already in the deck of '
                                 f'{self.cell_name}')
            self.items.append(item)
        return items[-1] if items else None
