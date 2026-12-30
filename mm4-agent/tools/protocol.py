"""The Protocol class: what each plate has done to it, and in what order.

Cyrus's schema, given 2026-12-30::

    s(<reagent>, <volume>, <cycles>, <sub vacuum profile>, <priority>)

    "M1"
        s("01",700,3,"Standard_Vac",)
        s("02",700,3,"Standard_Vac",)
        ...

A protocol is a named list of steps. Up to four plates are in flight at
once, each running its own protocol, and the driver walks step ``k`` of all
four together. That is why the reagent for step ``k`` is emitted as one
``+``-delimited list across the slots, with ``&`` where a slot's protocol
has no step ``k``::

    k = 1  ->  Reagents = 01+01+01+05

From that list the driver reads the slot it is working on and builds two
names by interpolation, which is how a single pair of steps serves every
reagent::

    BufferSource = "Reagent_#cur_reagent#"
    TipsSource   = "Tips_#cur_reagent#"

**Priority** decides which cycles happen first. Blank means 0. The driver
emits the highest and lowest priority present and loops **downwards**, so
priority 2 is done before 1, before the unprioritised 0, before -1. Steps
of the same priority belong to the same block and may run together; steps
of different priorities never do.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SEPARATOR = "+"
SKIP = "&"

#: Up to four plates idle at the vacuum at once.
SLOTS = 4

#: Blank priority. Cyrus: "default = 0 or null".
DEFAULT_PRIORITY = 0

#: How long each vacuum profile really takes, in seconds (Cyrus,
#: 2026-12-30). These are the numbers the instrument will use.
VACUUM_SECONDS = {"Standard_Vac": 25.0, "Pulse_Vac": 60.0}

#: In simulation the wait is scaled down -- what matters is that the right
#: sub is **called**, not that it takes the right time. Keeping the real
#: numbers in one table and scaling them means the simulated run still shows
#: which profile is longer, so a parallelisation check that depends on one
#: slot outlasting another still means something.
SIMULATION_SCALE = 0.12

#: Appended to the profile to name the submethod: Standard_Vac + 2.
def submethod_for(vacuum: str, slot: int) -> str:
    """``Standard_Vac2``. Cyrus: append the slot and call that sub."""
    if not 0 <= slot < SLOTS:
        raise ValueError(f"slot {slot} is outside 0-{SLOTS - 1}")
    if vacuum not in VACUUM_SECONDS:
        # Loudly, with the known names listed. Cyrus wrote pulse1min_Vac in
        # conversation and Pulse_Vac in the schema; accepting both as
        # aliases would mean a typo quietly runs the wrong profile, so the
        # schema's spelling is the only one.
        raise ValueError(
            f"unknown vacuum profile {vacuum!r}; known: "
            f"{', '.join(sorted(VACUUM_SECONDS))}")
    return f"{vacuum}{slot}"


def seconds_for(vacuum: str, *, simulated: bool = False) -> float:
    """How long that profile waits. Unknown profiles are an error, not 0."""
    if vacuum not in VACUUM_SECONDS:
        raise ValueError(
            f"no duration known for {vacuum!r}; known: "
            f"{', '.join(sorted(VACUUM_SECONDS))}")
    seconds = VACUUM_SECONDS[vacuum]
    return round(seconds * SIMULATION_SCALE, 1) if simulated else seconds

_NAME = re.compile(r'^\s*"([^"]+)"\s*$')
_STEP = re.compile(
    r'^\s*s\(\s*"(?P<reagent>[^"]*)"\s*,'
    r'\s*(?P<volume>-?\d+(?:\.\d+)?)\s*,'
    r'\s*(?P<cycles>-?\d+)\s*,'
    r'\s*"(?P<vacuum>[^"]*)"\s*,'
    r'\s*(?P<priority>-?\d+)?\s*\)\s*$')


@dataclass(frozen=True)
class Step:
    """One line of a protocol."""

    reagent: str
    volume: float
    cycles: int
    vacuum: str
    priority: int = DEFAULT_PRIORITY

    @property
    def buffer_source(self) -> str:
        """``Reagent_01``, the plate this step aspirates from."""
        return f"Reagent_{self.reagent}"

    @property
    def tips_source(self) -> str:
        """``Tips_01``. Tips follow the reagent, so the same buffer reuses
        the same tips and nothing cross-contaminates."""
        return f"Tips_{self.reagent}"


#: What the method itself holds, rather than a resolved name: MM4 fills
#: ``#cur_reagent#`` in at run time, so one pair of steps serves every
#: reagent instead of one pair per reagent.
BUFFER_SOURCE_TEMPLATE = "Reagent_#cur_reagent#"
TIPS_SOURCE_TEMPLATE = "Tips_#cur_reagent#"


@dataclass
class Protocol:
    """A named sequence of steps, run against one plate."""

    name: str
    steps: list[Step] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.steps)

    def step(self, k: int) -> Step | None:
        """Step ``k``, counting from 1, or None if this protocol is shorter.

        Counting from 1 because that is how Cyrus writes it, and because the
        None is the thing that matters: a protocol that has run out is what
        puts ``&`` in the emitted list.
        """
        if k < 1 or k > len(self.steps):
            return None
        return self.steps[k - 1]

    @property
    def priorities(self) -> list[int]:
        """Every priority present, **highest first**, which is run order."""
        return sorted({s.priority for s in self.steps}, reverse=True)

    def blocks(self) -> list[tuple[int, list[Step]]]:
        """Steps grouped by priority, in the order they are to be done.

        Steps sharing a priority are one block and may run together; steps
        of different priorities must not.
        """
        return [(p, [s for s in self.steps if s.priority == p])
                for p in self.priorities]


def parse(text: str) -> dict[str, Protocol]:
    """Read the schema. Indentation groups steps under the name above them."""
    protocols: dict[str, Protocol] = {}
    current: Protocol | None = None

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("s("):
            match = _STEP.match(line)
            if not match:
                raise ValueError(f"line {number}: cannot read step {line!r}")
            if current is None:
                raise ValueError(f"line {number}: a step before any protocol")
            got = match.groupdict()
            current.steps.append(Step(
                reagent=got["reagent"],
                volume=float(got["volume"]),
                cycles=int(got["cycles"]),
                vacuum=got["vacuum"],
                priority=(DEFAULT_PRIORITY if got["priority"] is None
                          else int(got["priority"]))))
            continue
        name = _NAME.match(line)
        if not name:
            raise ValueError(f"line {number}: cannot read {line!r}")
        if name.group(1) in protocols:
            raise ValueError(f"line {number}: {name.group(1)!r} twice")
        current = Protocol(name=name.group(1))
        protocols[current.name] = current

    return protocols


def read(path: str | Path) -> dict[str, Protocol]:
    return parse(Path(path).read_text(encoding="utf-8"))


def reagents_for(protocols: list[Protocol | None], k: int) -> str:
    """The reagent at step ``k`` of each slot, as one emitted list.

    ``&`` where a slot is empty **or** its protocol has no step ``k``. The
    two cases look the same to the driver, which is right: either way there
    is nothing to do in that slot this time round.

        >>> reagents_for([m1, m2, m3, m4], 1)
        '01+01+01+05'
    """
    if len(protocols) > SLOTS:
        raise ValueError(f"{len(protocols)} protocols; there are {SLOTS} slots")
    out = []
    for protocol in protocols:
        step = protocol.step(k) if protocol else None
        out.append(step.reagent if step else SKIP)
    return SEPARATOR.join(out)


def field_for(protocols: list[Protocol | None], k: int,
              get) -> str:
    """The same emission for any per-step value: volumes, cycles, vacuums."""
    out = []
    for protocol in protocols:
        step = protocol.step(k) if protocol else None
        out.append(str(get(step)) if step else SKIP)
    return SEPARATOR.join(out)


def vacuum_profiles_for(protocols: list[Protocol | None], k: int) -> str:
    """``Cur_VacProfiles`` for step ``k``: ``a+b+c+d`` across the slots.

    The driver appends its slot number to its own entry and calls that
    submethod, so one emitted list drives four different vacuums.
    """
    return field_for(protocols, k, lambda step: step.vacuum)


def longest(protocols: list[Protocol | None]) -> int:
    """How many times round the step loop the batch needs."""
    return max((len(p) for p in protocols if p), default=0)


def done_after(protocol: Protocol | None, k: int) -> bool:
    """Whether this slot has finished, as of step ``k``.

    Cyrus's rule from the four-plate design: skip the work when the cycle
    count is already past what this slot asked for.
    """
    return protocol is None or k >= len(protocol)
