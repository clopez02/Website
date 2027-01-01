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

#: What one tip can hold, in microlitres -- the thing that makes a
#: transfer need more than one pass.
#:
#: The boxes on this deck are DDX-96-1250F, so 1250 uL of tip, and the
#: working figure is below that: a tip filled to its brim is a tip that
#: drips on the way across the deck, and the VVP96 needs air above the
#: liquid for the blowout. 1000 is a round number under the nominal
#: capacity, not a measured one.
#:
#: **This is a placeholder, like the labware definition it comes from.**
#: Cyrus, 2026-12-31: *"I think DD has a cap below 1250 even if the tip
#: says it - not sure which, probably a function of airgaps. 1000
#: blanket is fine for now - can optimize it later"*. So the real
#: figure is not 1250 either, and it is not yet known.
#:
#: Because every split is derived from this, changing it here changes
#: the method, the script and the checks together.
TIP_CAPACITY = 1000.0


def split_volume(volume: float, capacity: float = TIP_CAPACITY) -> list[float]:
    """One step's volume as the passes it takes, in order.

    **Even passes.** Cyrus, 2026-12-31: *"we should always aim for even
    splits"*. 2500 uL at a 1000 uL tip is 833.3 + 833.3 + 833.4, not
    1000 + 1000 + 500.

    The alternative -- full tips first and the remainder last, which is
    the shape he described on EVO for *sample counts* -- falls out badly
    for volumes: 1001 uL becomes a full tip and then 1 uL, and 1 uL in a
    1250 uL tip is not a volume anyone wants pipetted. An even split
    never produces one, and it keeps every pass in the middle of the
    tip's range where it meters best.

    The number of passes is unchanged, so this costs nothing: it is the
    same tipfuls, carrying the same total, just shared out.

    Rounded to 0.1 uL, with the **last** pass carrying whatever the
    rounding left over, so the passes still add up to the volume
    exactly. 2500 / 3 is 833.333..., which no pipette can deliver and
    no VI should claim.
    """
    if capacity <= 0:
        raise ValueError(f"tip capacity {capacity} is not a capacity")
    if volume <= 0:
        raise ValueError(f"volume {volume} does not need any passes")
    # Subtract rather than divide to count the passes: a float division
    # of 3000/1000 can land on 2.9999999999999996, and ceil() of that is
    # 3 only by luck. The epsilon is what keeps a volume exactly at the
    # capacity to one pass instead of a second pass of ~0 uL.
    passes, left = 0, float(volume)
    while left > capacity + 1e-9:
        passes += 1
        left -= capacity
    passes += 1

    # Shared out in whole tenths of a microlitre, so the passes add up
    # to the volume exactly AND no two of them differ by more than one
    # tenth. Putting the whole rounding error on the last pass instead
    # looks even and is not: 12345 uL over 13 passes came to twelve of
    # 949.6 and one of 949.8.
    step = 10 ** PRECISION
    tenths = round(float(volume) * step)
    base, over = divmod(tenths, passes)
    return [(base + 1) / step if i < over else base / step
            for i in range(passes)]


#: Decimal places a pass volume is rounded to. One tenth of a
#: microlitre is what MM4's log reports per channel, so a finer figure
#: could not be checked against a run even if the head could meter it.
PRECISION = 1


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

# --------------------------------------------------------------------------
# The plate reader (task 13)
#
# There is no reader on this workspace and no instrument at all, so one is
# mimicked. Everything here is a stand-in and says so; nothing pretends an
# instrument answered.
# --------------------------------------------------------------------------

#: The location that stands in for the reader. A free deck location, so the
#: gripper really moves a plate there and MM4 really refuses a second plate
#: while one is on it. A *location* rather than a fake device, because a
#: fake device would have to fake a reading, and this way the only fiction
#: is in the numbers -- which the log says are generated.
READER_LOCATION = "Loc_49"

#: Each slot's stack location, read off the LO5042 worktable. A slot's
#: elution plate is plate 1 of the stack, under its RPC column plate.
SLOT_LOCATION = ("Loc_38", "Loc_33", "Loc_40", "Loc_35")

#: Where a slot's column plate is parked while its elution plate is away.
#: One per slot rather than one shared park, because a shared one is a
#: resource two slots can want at once and the whole point of the task is
#: that the pipeline never blocks on the wrong thing.
PARK_LOCATION = ("Loc_50", "Loc_51", "Loc_52", "Loc_53")

#: ``Move Plate(Gripper)`` moves the **top-most** plate at a location --
#: that is MM4's own description of the command, and ``_plateNumber`` does
#: not override it. The elution plate sits *under* its RPC column plate,
#: so it cannot be reached until the column plate is lifted off. That is
#: why the read phase de-stacks, and it is not an inconvenience: lifting
#: the column plate off is what a person does before reading an eluate,
#: and doing it during the previous plate's read is exactly the prep this
#: task is about.

#: A read takes 1 to 5 minutes (Cyrus). Which, within that, is per plate and
#: deterministic, so a run can be checked.
READ_SECONDS_MIN, READ_SECONDS_MAX = 60, 300

#: Absorbance range for the simulated values.
ABS_MIN, ABS_MAX = 0.1, 2.5

#: A plain LCG -- Numerical Recipes' constants -- because the C# script and
#: this file have to produce the *same* numbers and neither language's
#: library random would. All the arithmetic is integer until the final
#: divide, so there is no float to diverge on.
_LCG_A, _LCG_C, _LCG_M = 1103515245, 12345, 2 ** 31


def _lcg(seed: int):
    value = seed % _LCG_M
    while True:
        value = (_LCG_A * value + _LCG_C) % _LCG_M
        yield value


def read_seed(slot: int) -> int:
    """One seed per slot, so each plate reads differently and repeatably."""
    if not 0 <= slot < SLOTS:
        raise ValueError(f"slot {slot} is outside 0-{SLOTS - 1}")
    return 7919 * (slot + 1)


def read_seconds(slot: int, *, simulated: bool = False) -> float:
    """How long that plate's read takes, 60 to 300 s, derived from its seed.

    Scaled in simulation like the vacuum waits, and for the same reason: a
    five-minute wait proves nothing a six-second one does not, and the
    overlap check needs the reads to still differ in length.
    """
    span = READ_SECONDS_MAX - READ_SECONDS_MIN + 1
    seconds = float(READ_SECONDS_MIN + next(_lcg(read_seed(slot))) % span)
    return round(seconds * SIMULATION_SCALE, 1) if simulated else seconds


def absorbances(slot: int, wells: int = 96) -> list[float]:
    """The 96 values that plate's read will report, 0.1 to 2.5 abs.

    Generated, not measured, and the run log says so on the line that
    carries them. Three decimals because that is what a reader reports and
    because an integer count of thousandths keeps the two languages exact.
    """
    steps = int(round((ABS_MAX - ABS_MIN) * 1000)) + 1
    engine = _lcg(read_seed(slot))
    next(engine)  # the first draw is the duration's, so values differ from it
    return [round(ABS_MIN + (next(engine) % steps) / 1000.0, 3)
            for _ in range(wells)]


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
    wells: str | None = None
    """96 characters, '1' for a well that gets the volume. None = all on.

    Not part of Cyrus's schema; an addition, so two plates can run the
    same protocol with different wells on. The VI writes an empty group
    for an off well rather than a zero -- Cyrus, 2026-12-30: "we don't
    have to write 0 for MM4 specifically, we can write nothing for that
    well".
    """

    @property
    def wells_on(self) -> int:
        return 96 if self.wells is None else self.wells.count("1")

    @property
    def passes(self) -> list[float]:
        """The volumes of this step's passes, in order. One when it fits."""
        return split_volume(self.volume)

    @property
    def buffer_source(self) -> str:
        """``Buffer_01``, the plate this step aspirates from.

        Resolved from the same template the method interpolates, so the
        two cannot drift apart: a name that is right here and wrong in
        the method is a run that aspirates from the wrong plate.
        """
        return _resolve(BUFFER_SOURCE_TEMPLATE, self.reagent)

    @property
    def tips_source(self) -> str:
        """``TipsBuff_01``. Tips follow the reagent, so the same buffer reuses
        the same tips and nothing cross-contaminates."""
        return _resolve(TIPS_SOURCE_TEMPLATE, self.reagent)


#: What the method itself holds, rather than a resolved name: MM4 fills
#: ``#cur_reagent#`` in at run time, so one pair of steps serves every
#: reagent instead of one pair per reagent.
#: Cyrus wrote ``Reagent_#cur_reagent#`` and ``Tips_#cur_reagent#`` when
#: he gave the schema, and ``Buffer_#cur_reagent#`` /
#: ``TipsBuff_#cur_reagent#`` in his own working template. The deck has
#: Buffer_01..12 and TipsBuff_01..12 and no Reagent_ or Tips_ anything, so
#: the template's names are the real ones and the schema's were generic.
#: Kept here as the deck has them; the pattern is what he meant.
BUFFER_SOURCE_TEMPLATE = "Buffer_#Cur_Reagent#"
TIPS_SOURCE_TEMPLATE = "TipsBuff_#Cur_Reagent#"


def _resolve(template: str, reagent: str) -> str:
    """Fill a ``#variable#`` template the way MM4 would.

    Case-insensitively, because MM4 is: the template Cyrus wrote says
    ``#cur_reagent#`` and the variable the method creates is
    ``Cur_Reagent``, and his method works.
    """
    return _PLACEHOLDER.sub(reagent, template)


_PLACEHOLDER = re.compile(r"#[A-Za-z_][A-Za-z0-9_]*#")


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


# --------------------------------------------------------------- the batch
#
# Cyrus, 2026-12-30: emitting a list and iterating over it with a plate
# batch is what makes this easy, but the driver needs a **min and a max**.
# ``maxCycles`` bounds the loop so it runs long enough for the longest slot,
# and a skip test stops a slot that has already done all of its own cycles
# from doing more while another slot catches up.
#
# The whole shape is two nested loops:
#
#     for cycle in 1 .. max_cycles(batch, k):
#         for slot, protocol in enumerate(batch):
#             if skip_slot(protocol, k, cycle): continue
#             ... do the transfer for this slot ...


def cycles_for(protocols: list[Protocol | None], k: int) -> str:
    """The cycle count of step ``k`` in each slot: ``3+3+3+&``."""
    return field_for(protocols, k, lambda step: step.cycles)


def max_cycles(protocols: list[Protocol | None], k: int | None = None) -> int:
    """The most cycles any slot wants -- how far the cycle loop must go.

    With ``k``, for that step; without, across every step of every
    protocol. 0 when there is nothing to do, which ends the loop before it
    starts rather than running it once on nothing.
    """
    return max(_cycle_counts(protocols, k), default=0)


def min_cycles(protocols: list[Protocol | None], k: int | None = None) -> int:
    """The fewest any **occupied** slot wants.

    Not the same as 0 for an empty deck: an empty slot is not a slot that
    wants no cycles, so empties are left out rather than counted as zero.
    """
    return min(_cycle_counts(protocols, k), default=0)


def _cycle_counts(protocols: list[Protocol | None],
                  k: int | None) -> list[int]:
    counts = []
    for item in protocols:
        if item is None:
            continue
        steps = [item.step(k)] if k is not None else item.steps
        counts.extend(s.cycles for s in steps if s)
    return counts


def skip_slot(item: Protocol | None, k: int, cycle: int) -> bool:
    """Whether this slot sits out this time round.

    True when the slot is empty, when its protocol has no step ``k``, or
    when ``cycle`` is past the cycles that step asked for -- which is the
    case Cyrus named: another slot wants more cycles, so the loop keeps
    going, and this one must not keep pipetting while it does.

    Cycles count from 1.
    """
    if item is None:
        return True
    step = item.step(k)
    if step is None:
        return True
    return cycle > step.cycles


def priority_bounds(protocols: list[Protocol | None]) -> tuple[int, int]:
    """``(maxPrio, minPrio)`` across the batch, the bounds of the sweep."""
    found = [s.priority for p in protocols if p for s in p.steps]
    if not found:
        return (DEFAULT_PRIORITY, DEFAULT_PRIORITY)
    return (max(found), min(found))


def priority_sweep(protocols: list[Protocol | None]) -> list[int]:
    """Every priority from the highest down to the lowest, inclusive.

    Cyrus: *"we emit maxPrio and minPrio and loop downwards so we do those
    cycles first"*. The sweep includes priorities nothing happens to use,
    which costs an empty pass and keeps the driver a plain countdown rather
    than a lookup -- and means two slots with different priority sets still
    step through in the same order.
    """
    top, bottom = priority_bounds(protocols)
    return [top - n for n in range(priority_range(protocols))]


def priority_range(protocols: list[Protocol | None]) -> int:
    """How many passes the sweep takes -- the loop bound.

    **MM4 cannot count down.** Cyrus, 2026-12-30: *"we can't step -1 even
    if it accepts it"*. A `Loop Until` with a negative `StepSize` is taken
    without complaint and then not honoured, so the obvious max-to-min loop
    looks right and silently does the wrong thing.

    So the method counts **up** from 0 to this number and derives the
    priority as ``maxPrio - counter``. That is why the sweep is defined in
    terms of a range rather than a descending iterator: the Python and the
    emitted method then agree by construction instead of by coincidence.
    """
    top, bottom = priority_bounds(protocols)
    return top - bottom + 1


def steps_at_priority(item: Protocol | None, priority: int) -> list[Step]:
    """That protocol's steps at one priority, in their written order."""
    if item is None:
        return []
    return [s for s in item.steps if s.priority == priority]


def filter_to_priority(protocols: list["Protocol | None"],
                       priority: int) -> list["Protocol | None"]:
    """One priority's worth of a batch, each slot keeping its own order.

    A slot with no steps at this priority becomes an empty protocol, not
    ``None``: it is still a plate on the deck, it simply has nothing to
    do this pass, and dropping it would renumber every slot after it.
    """
    out = []
    for item in protocols:
        if item is None:
            out.append(None)
            continue
        kept = Protocol(item.name, steps_at_priority(item, priority))
        out.append(kept)
    return out


def steps_at_priority_count(protocols: list["Protocol | None"],
                            priority: int) -> int:
    """The loop bound for one priority: the busiest slot's step count.

    Zero is a real answer and the method has to branch around it rather
    than loop zero times, because an MM4 loop is do-while. See the
    ``gap.txt`` fixture.
    """
    return max((len(steps_at_priority(p, priority)) for p in protocols),
               default=0)


def in_priority_order(item: "Protocol | None") -> list["Step"]:
    """A protocol's steps in the order the sweep will actually run them.

    Highest priority first, and within a priority the order they were
    written. This is what the instrument does; the written order is only
    what the file looks like.
    """
    if item is None:
        return []
    return sorted(item.steps, key=lambda s: -s.priority)


def walk(protocols: list["Protocol | None"]
         ) -> list[tuple[int, int, int, int, "Step"]]:
    """Every ``(k, priority, cycle, slot, step)`` the driver will reach.

    One entry per time round the innermost slot body -- so **before**
    the split into passes, which happens inside that body. The nesting
    mirrors the method exactly: step, then priority from the top down,
    then cycle, then slot. Everything else expected of a run is derived
    from this one walk, so the orders cannot disagree with each other.
    """
    out = []
    top, bottom = priority_bounds(protocols)
    for k in range(1, longest(protocols) + 1):
        for mask in range(top, bottom - 1, -1):
            for cycle in range(1, max_cycles(protocols, k) + 1):
                for slot, item in enumerate(protocols):
                    step = _step_at(item, k)
                    if step is None or step.priority != mask:
                        continue
                    if cycle > step.cycles:
                        continue
                    out.append((k, mask, cycle, slot, step))
    return out


def expected_transfers(protocols: list["Protocol | None"]
                       ) -> list[tuple[str, str]]:
    """Every ``(source plate, destination plate)`` the batch should do.

    In the order the driver runs them, so a log can be compared against
    it pair for pair rather than only counted. **One entry per pass**:
    a step whose volume needs two tipfuls visits both plates twice, and
    that is what the log will show.
    """
    return [(step.buffer_source, f"RPC_{slot + 1:02d}")
            for _, _, _, slot, step in walk(protocols)
            for _ in step.passes]


def expected_pass_volumes(protocols: list["Protocol | None"]) -> list[float]:
    """The volume of every pass, in the same order as expected_transfers.

    The pair is what makes an over-capacity run checkable: the transfers
    say where, these say how much, and a split that drops a pass or
    rounds one wrong shows up in one or the other.
    """
    return [volume for _, _, _, _, step in walk(protocols)
            for volume in step.passes]


def expected_tip_loads(protocols: list["Protocol | None"]) -> int:
    """How many times the head should load tips.

    The driver keeps the tips on while the tip source does not change,
    so this counts changes of source rather than transfers -- and the
    passes of one step never change it, which is the reuse the task is
    about. Far fewer loads than transfers is the point; equal numbers
    would mean the reuse is not happening.
    """
    loads, held = 0, None
    for _, _, _, _, step in walk(protocols):
        if step.tips_source != held:
            loads += 1
            held = step.tips_source
    return loads


def passes_for(protocols: list["Protocol | None"], k: int) -> str:
    """``Cur_Passes`` for step ``k``: how many tipfuls each slot needs."""
    return field_for(protocols, k, lambda step: len(step.passes))


def pass_volumes_for(protocols: list["Protocol | None"], k: int,
                     inner: str = "~") -> str:
    """``Cur_PassVols``: the slot list, each slot's passes joined by ``~``.

    Two delimiters, because the value is two-dimensional: ``+`` between
    slots as everywhere else, and a second one between the passes within
    a slot. MM4's List Parser takes the delimiter as a parameter, so the
    driver parses the slot out with ``+`` and then the pass out of that
    with ``~``. The character has to be one the VI string cannot
    contain, which rules out ``,`` and ``;``.
    """
    return field_for(
        protocols, k,
        lambda step: inner.join(_num(v) for v in step.passes))


def _num(volume: float) -> str:
    """``700`` not ``700.0``, matching what the script writes into the VI."""
    text = f"{volume:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def _step_at(item: "Protocol | None", k: int) -> "Step | None":
    if item is None or len(item.steps) < k:
        return None
    return item.steps[k - 1]


#: The script is the source of truth for the protocols now, because
#: Cyrus asked for them to live there. Python reads them out of it
#: rather than keeping a second copy: a mirror that can drift is worse
#: than no mirror, and the drift would show up as a method that runs
#: perfectly against the wrong protocol.
_CSHARP_PROTOCOL = re.compile(r'new\s+Protocol\s*\(\s*"([^"]+)"\s*,(.*?)\)\s*,?\s*(?=new\s+Protocol|\}\s*;)',
                              re.S)
_CSHARP_STEP = re.compile(r'\bS\s*\(([^()]*)\)')


def _strip_comments(text: str) -> str:
    """C# source with its comments blanked out.

    The protocol regex steps from one ``new Protocol`` to the next
    across whitespace only, so a comment sitting between two of them
    makes the first match swallow the second -- silently, as a library
    one protocol short. Blanking rather than deleting keeps every
    offset, so an error can still point at the right place.

    Quotes are tracked because a ``//`` inside a string literal is not
    a comment. Verbatim strings and char literals do not appear in this
    file and are not handled.
    """
    out = []
    i, n, quoted = 0, len(text), False
    while i < n:
        c = text[i]
        if quoted:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                quoted = False
            i += 1
        elif c == '"':
            quoted = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i))
            i = end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("".join(ch if ch == "\n" else " "
                               for ch in text[i:end]))
            i = end
        else:
            out.append(c)
            i += 1
    return "".join(out)


def read_csharp(path: str) -> dict[str, "Protocol"]:
    """The protocol library as the C# script defines it.

    Only the ``Library()`` block is read, so the ``S(...)`` helpers'
    own overloads further down the file are not mistaken for protocol
    steps.
    """
    text = _strip_comments(_read_text(path))
    try:
        body = text[text.index("List<Protocol> Library()"):]
        body = body[:body.index("public void Execute")]
    except ValueError as exc:
        raise ValueError(
            f"{path} has no Library() block before Execute(); the "
            f"protocols are supposed to live there."
        ) from exc

    out: dict[str, Protocol] = {}
    for name, block in _CSHARP_PROTOCOL.findall(body + "};"):
        steps = [_csharp_step(call) for call in _CSHARP_STEP.findall(block)]
        if not steps:
            raise ValueError(f"protocol {name} in {path} has no steps")
        if name in out:
            raise ValueError(f"{path} defines {name} twice")
        out[name] = Protocol(name, steps)
    if not out:
        raise ValueError(f"{path} defines no protocols")
    return out


def _csharp_step(call: str) -> "Step":
    parts = [p.strip() for p in call.split(",")]
    if len(parts) < 4:
        raise ValueError(f"S({call}) needs at least reagent, volume, "
                         f"cycles and a vacuum profile")
    reagent = parts[0].strip('"')
    vacuum = parts[3].strip('"')
    priority = int(parts[4]) if len(parts) > 4 and parts[4] != "null" else 0
    wells = (parts[5].strip('"')
             if len(parts) > 5 and parts[5] != "null" else None)
    if wells is not None and len(wells) != 96:
        raise ValueError(f"S({call}) has a {len(wells)}-character wells "
                         f"mask; it has to be 96, one per well")
    return Step(reagent=reagent, volume=int(parts[1]),
                cycles=int(parts[2]), vacuum=vacuum, priority=priority,
                wells=wells)


def read_deck(path: str, library: dict[str, "Protocol"],
              slots: int = SLOTS) -> list["Protocol | None"]:
    """The deck file: one line per plate, ``<plate> <protocol>``.

    A plate asking for a protocol the library does not define is an
    empty slot, which is what the script does too -- "if it exists in
    C#, run it with this driver".
    """
    deck: list[Protocol | None] = [None] * slots
    for line in _read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.replace(",", " ").replace("\t", " ").split()
        if len(fields) < 2 or not fields[0].isdigit():
            continue
        plate = int(fields[0])
        if not 1 <= plate <= slots:
            continue
        name = fields[1].strip('"')
        if name and name != SKIP:
            deck[plate - 1] = library.get(name)
    return deck


def deck_names(path: str, slots: int = SLOTS) -> list[str | None]:
    """What each plate asks for, whether or not the library has it."""
    out: list[str | None] = [None] * slots
    for line in _read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.replace(",", " ").replace("\t", " ").split()
        if len(fields) < 2 or not fields[0].isdigit():
            continue
        plate = int(fields[0])
        if 1 <= plate <= slots:
            name = fields[1].strip('"')
            out[plate - 1] = None if name in ("", SKIP) else name
    return out


def _read_text(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------- pooling

#: The deep-well plate this workspace actually has measured numbers for.
#: `96 DWP 2200uL Plate` carries the default shallow plate's geometry and
#: must not be used -- see PLAYBOOK, "a labware definition's name is not
#: its geometry".
POOL_LABWARE = "Abgene Storage 96 DWP"
WELL_SIDE = 8.25        # mm, square
WELL_DEPTH = 38.5       # mm
TAPER_HEIGHT = 6.5      # mm of V-bottom at the base
#: How far the tip stays above the pool it is dispensing into.
POOL_CLEARANCE = 3.0    # mm
#: Leave the top of the well alone: a pool planned to the brim is a
#: pool that splashes.
POOL_FILL_LIMIT = 0.90


def well_capacity(side: float = WELL_SIDE, depth: float = WELL_DEPTH,
                  taper: float = TAPER_HEIGHT) -> float:
    """A square V-bottom well's volume in uL, from its geometry.

    MM4's labware file stores no maximum volume -- every definition in
    this workspace leaves it out -- so the only honest capacity is the
    one the dimensions give. A cone of the same base and height is a
    third of the prism, so the taper contributes a third of its slab.
    """
    area = side * side
    return round(area * (depth - taper) + area * taper / 3.0, 1)


def pool_height(volume: float, side: float = WELL_SIDE,
                taper: float = TAPER_HEIGHT) -> float:
    """How high a pool of ``volume`` uL stands above the well bottom."""
    if volume <= 0:
        return 0.0
    area = side * side
    in_taper = area * taper / 3.0
    if volume <= in_taper:
        # Still inside the cone: h scales with the cube root.
        return round(taper * (volume / in_taper) ** (1 / 3), 2)
    return round(taper + (volume - in_taper) / area, 2)


def dispense_heights(picks: list[float], *, clearance: float = POOL_CLEARANCE,
                     side: float = WELL_SIDE, taper: float = TAPER_HEIGHT,
                     depth: float = WELL_DEPTH) -> list[float]:
    """The height for each dispense, so the tip never enters the pool.

    Each entry is taken BEFORE that pick is added, because the tip has
    to clear what is already there, not what will be there afterwards.
    """
    heights, so_far = [], 0.0
    for volume in picks:
        h = pool_height(so_far, side, taper) + clearance
        heights.append(round(min(max(h, clearance), depth), 2))
        so_far += volume
    return heights


def check_pool(picks: dict[str, float], *, capacity: float | None = None,
               tip: float = TIP_CAPACITY) -> list[str]:
    """Everything worth refusing to build over. Empty list means fine."""
    problems = []
    if not picks:
        problems.append("no picks")
    total = round(sum(picks.values()), 1)
    cap = well_capacity() if capacity is None else capacity
    usable = round(cap * POOL_FILL_LIMIT, 1)
    if total > usable:
        problems.append(
            f"the pool is {total} uL and the well holds {cap} uL, of which "
            f"{usable} uL is usable at {POOL_FILL_LIMIT:.0%} fill")
    for well, volume in sorted(picks.items()):
        if volume <= 0:
            problems.append(f"{well}: {volume} uL is not a volume")
        elif volume > tip:
            passes = len(split_volume(volume, tip))
            problems.append(
                f"{well}: {volume} uL is over the {tip} uL tip, "
                f"so it needs {passes} passes")
    return problems
