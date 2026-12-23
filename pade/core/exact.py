"""ExactTestbench - a Testbench that remembers the ORDER of its deck.

The exact writers (`pade.backends.ngspice.exact_writer`,
`pade.backends.xyce.exact_writer`) write an ordered sequence of items
(raw lines, statements, subcircuit definitions, instances) and nothing
else. A plain `Testbench` keeps only its subcells, so it cannot say where
a comment, a model line or a definition goes between them. An
`ExactTestbench` keeps that order in `items`, so a simulator's
``prepare(cell, statements)`` (which calls
``writer.write_netlist(cell, dir, statements)``) can hand the exact
writer one object: the deck is ``tb.items`` followed by ``statements``,
then ``.end``, then the testbench's `trailer`.

The TRAILER is raw text written after the ``.end`` card, verbatim (e.g. a
comment that makes a repeat run's text -- and so a content-addressed
cache key -- differ from the first run's while nothing simulated
changes). A simulator stops reading at ``.end``, so a card there would
read as live while it is not: the trailer may hold only comment lines
(``*``) and blank lines, and a non-empty one must end with a newline
(`check_trailer`).
"""

from typing import Optional

from pade.core.cell import Cell
from pade.core.testbench import Testbench


def check_trailer(text: str) -> str:
    """Return `text` if it is a legal trailer (module docstring); raise
    otherwise: not a str, a line that is not a comment or blank, or a
    non-empty text not ending with a newline."""
    if not isinstance(text, str):
        raise TypeError(f'a trailer is text, not {type(text).__name__}: '
                        f'{text!r}')
    if text and not text.endswith('\n'):
        raise ValueError(f'a trailer must end with a newline: {text!r}')
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith('*'):
            raise ValueError(
                f'trailer line {line!r} is not a comment: nothing after '
                '.end is read by the simulator, so a card there would '
                'read as live while it is not')
    return text


class ExactTestbench(Testbench):
    """A Testbench with an ordered item list (`add`, `remove`) and a
    `trailer` after ``.end`` (`set_trailer`).

    Cells are still created with ``parent=tb`` (so their terminals can be
    connected by net name); `add` only records where each goes in the
    deck. An item may be added once only.
    """

    def __init__(self, name: Optional[str] = None,
                 trailer: str = '', **kwargs) -> None:
        super().__init__(name, **kwargs)
        object.__setattr__(self, 'items', [])
        object.__setattr__(self, 'trailer', check_trailer(trailer))

    def add(self, *items):
        """Append items, in order; returns the last one (or None)."""
        for item in items:
            if any(item is seen for seen in self.items):
                raise ValueError(f'{item!r} is already in the deck of '
                                 f'{self.cell_name}')
            self.items.append(item)
        return items[-1] if items else None

    def remove(self, item):
        """Take `item` (that very object) out of the deck and return it. A
        cell instance is also disconnected from its nets and dropped from
        this testbench's subcells, so its instance name is free again.
        An item not in the deck raises."""
        k = next((i for i, seen in enumerate(self.items) if seen is item),
                 None)
        if k is None:
            raise ValueError(f'{item!r} is not in the deck of '
                             f'{self.cell_name}')
        del self.items[k]
        if isinstance(item, Cell) and item.parent_cell is self:
            for t in item.get_all_terminals():
                t.disconnect()
            item.disconnect()
        return item

    def set_trailer(self, text: str) -> None:
        """Set the raw text written after ``.end`` (module docstring)."""
        object.__setattr__(self, 'trailer', check_trailer(text))
