"""Slot-based parallelisation: four plates that take turns without queueing.

Cyrus's design, task 11, 2026-12-30.

The naive way to run four plates through a vacuum step is to do one at a
time, or to start one and wait for it. Both make every plate wait for the
slowest. His way:

- each slot has its own vacuum submethod, ``standard_vac0`` .. ``3``, and its
  own status variable, ``VacStatus0`` .. ``3``;
- a submethod sets its status to ``active`` on entry and ``idle`` on
  completion;
- the driver **skips a slot that is active** and gets on with another one,
  and only waits when the slot it needs next is still busy.

So a slot holds up itself and nothing else. The other slots can be
aspirated and dispensed while one vacuums.

The input is a mock file standing in for the real import: one to four
plates, each with a protocol and a 96-character channel string. The channel
strings and protocols are taken as given -- generating them is lesson 10's
job, not this one's.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import protocol

#: Cyrus's list conventions, the same as ``initlist``: ``+`` separates,
#: because it is the least common character in parsed files, and ``&`` means
#: this position is empty rather than dropping it.
SEPARATOR = "+"
SKIP = "&"

ACTIVE = "active"
IDLE = "idle"

#: Four slots, numbered from 0, because the submethod names are.
SLOTS = 4

#: The profile names come from the Protocol schema, which is the single
#: source of truth. Cyrus wrote ``pulse1min_Vac`` in conversation on
#: 2026-12-30 and ``Pulse_Vac`` in the schema later the same day; the schema
#: wins, and the older spelling is deliberately **not** accepted as an
#: alias, so a file using it fails loudly with the known names listed rather
#: than quietly running the wrong profile.
VACUUM_FAMILIES = tuple(sorted(protocol.VACUUM_SECONDS))


@dataclass(frozen=True)
class Slot:
    """One plate's worth of work, or an empty position."""

    index: int
    plate: str = ""
    protocol: str = ""
    channels: str = ""

    @property
    def empty(self) -> bool:
        return not self.plate

    @property
    def status_variable(self) -> str:
        return f"VacStatus{self.index}"

    @property
    def submethod(self) -> str:
        """``Standard_Vac2``, built from the protocol and the slot."""
        if self.empty:
            raise ValueError(f"slot {self.index} is empty")
        return protocol.submethod_for(self.protocol, self.index)

    @property
    def wells(self) -> int:
        """How many channels this slot turns on."""
        return self.channels.count("1")


def parse_field(line: str) -> list[str]:
    """``a+&+c`` -> ``['a', '', 'c']``. ``&`` is a held-open position."""
    return ["" if part == SKIP else part
            for part in line.strip().split(SEPARATOR)]


def format_field(values: list[str]) -> str:
    """The other way, writing ``&`` where a position is empty."""
    return SEPARATOR.join(v if v else SKIP for v in values)


def read_slots(path: str | Path) -> list[Slot]:
    """Read the mock input file into one :class:`Slot` per position.

    The file is three lines, each a ``+``-delimited list with ``&`` for an
    absent plate::

        Plates=RPC_1+RPC_2+RPC_3+&
        Protocols=Standard_Vac+Standard_Vac+pulse1min_Vac+&
        Channels=1111...+0000...+1010...+&
    """
    fields: dict[str, list[str]] = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        fields[key.strip().lower()] = parse_field(value)

    missing = {"plates", "protocols", "channels"} - set(fields)
    if missing:
        raise ValueError(f"the slot file has no {', '.join(sorted(missing))}")

    widths = {len(v) for v in fields.values()}
    if len(widths) != 1:
        raise ValueError(
            f"the slot file's lists are different lengths: "
            + ", ".join(f"{k}={len(v)}" for k, v in sorted(fields.items())))

    width = widths.pop()
    if not 1 <= width <= SLOTS:
        raise ValueError(f"{width} positions; this deck has {SLOTS} slots")

    return [Slot(index=i,
                 plate=fields["plates"][i],
                 protocol=fields["protocols"][i],
                 channels=fields["channels"][i])
            for i in range(width)]


def next_slot(slots: list[Slot], status: dict[str, str],
              done: set[int] | None = None) -> Slot | None:
    """The slot to start next, or None when there is nothing startable.

    **The whole point of the design is in this function.** A slot whose
    status is ``active`` is skipped rather than waited for, so the driver
    moves on to another plate instead of queueing behind this one.

    Returns None when every slot is either finished, empty, or active --
    which is the only moment the driver has to wait at all.
    """
    done = done or set()
    for slot in slots:
        if slot.index in done or slot.empty:
            continue
        if status.get(slot.status_variable, IDLE) == ACTIVE:
            continue
        return slot
    return None


def everything_waiting(slots: list[Slot], status: dict[str, str],
                       done: set[int] | None = None) -> bool:
    """True when the driver must wait: work left, but all of it active."""
    done = done or set()
    outstanding = [s for s in slots if not s.empty and s.index not in done]
    if not outstanding:
        return False
    return all(status.get(s.status_variable) == ACTIVE for s in outstanding)


def schedule(slots: list[Slot]) -> list[int]:
    """The order slots are started, with nothing running concurrently.

    Used to compare against what a run actually did: a run that matches this
    order **has not parallelised anything**, which is the negative control
    for the whole task.
    """
    return [s.index for s in slots if not s.empty]
