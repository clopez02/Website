"""Checks this helper runs on a worklist before anyone loads it into MM4.

These are *our* checks, not MM4's. MM4 is not involved and nothing is
simulated here: the worklist is read back the way MM4 reads it and compared
with what we meant, with the arithmetic done again. Every result says so, so a
clean report is never mistaken for a dry run on the instrument.

Two of them are worth naming:

* **Round trip.** The file we wrote is parsed back with the same reader MM4's
  format describes, and compared channel by channel with the intent. This is
  what catches a value mangled by the format rather than by the arithmetic.
* **Multi-Dispense offsets.** MM4 moves the whole head to reach a destination,
  so a channel at row r, column c reaching well (R, C) needs the head offset by
  (C - c) columns and (R - r) rows. Counting the distinct offsets and the
  dispenses gives the two numbers MM4's own "Test" button reports, which is how
  this check can be compared against MM4 once there is an MM4 to compare with.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .worklist import ROW_LETTERS, Worklist, WorklistError

#: What a check can say. "gap" means we could not check it, not that it passed.
OK, PROBLEM, GAP = "ok", "problem", "gap"


@dataclass
class Check:
    name: str
    status: str
    detail: str
    #: Anything worth showing: counts, the channels at fault, totals.
    data: dict[str, Any] | None = None


def _index(name: str) -> tuple[int, int]:
    """A01 -> (row 0, column 0)."""
    return ROW_LETTERS.index(name[0]), int(name[1:]) - 1


def run_checks(worklist: Worklist, rendered: str, limits: dict | None = None) -> list[Check]:
    """Every check we can run on this worklist, in the order they matter."""
    limits = limits or {}
    checks = [_round_trip(worklist, rendered)]
    if worklist.kind == "multi_dispense":
        checks += [_destinations(worklist, limits), _offsets(worklist)]
    else:
        checks.append(_volumes(worklist))
    checks.append(_tip_capacity(worklist, limits))
    checks.append(_totals(worklist, limits))
    return checks


# ------------------------------------------------------------------- checks
def _round_trip(worklist: Worklist, rendered: str) -> Check:
    try:
        read_back = Worklist.parse_csv(rendered, worklist.kind)
    except WorklistError as exc:
        return Check("round_trip", PROBLEM, f"The worklist we wrote cannot be read back: {exc}")

    if read_back.head != worklist.head:
        return Check(
            "round_trip", PROBLEM,
            f"Reading it back gives a {read_back.head.columns}x{read_back.head.rows} head, "
            f"not {worklist.head.columns}x{worklist.head.rows}.")

    wanted = {c.name: c.render(worklist.code) for c in worklist.channels}
    wanted = {name: text for name, text in wanted.items() if text not in ("", "0")}
    got = {c.name: c.render(read_back.code) for c in read_back.channels}
    differ = sorted(set(wanted) | set(got))
    differ = [n for n in differ if wanted.get(n, "") != got.get(n, "")]
    if differ:
        first = differ[0]
        return Check(
            "round_trip", PROBLEM,
            f"{len(differ)} channel(s) read back differently, first {first}: "
            f"meant {wanted.get(first, 'nothing')!r}, file says {got.get(first, 'nothing')!r}.",
            {"channels": differ[:20]})
    return Check("round_trip", OK,
                 f"All {len(wanted)} instructed channel(s) read back exactly as written.",
                 {"channels": len(wanted)})


def _volumes(worklist: Worklist) -> Check:
    """Aspirate, Dispense, Mix and LLD: a channel either works or sits at zero."""
    working = [c for c in worklist.channels if c.volume_ul > 0]
    idle = [c.name for c in worklist.channels if c.volume_ul <= 0]
    if not working:
        return Check("volumes", PROBLEM, "No channel has a volume, so the command would do nothing.")
    detail = f"{len(working)} of {worklist.head.channels} channels pipette."
    if idle:
        detail += f" {len(idle)} listed channel(s) sit at zero and were left out of the file."
    return Check("volumes", OK, detail,
                 {"working": len(working), "idle": idle[:20],
                  "total_ul": round(sum(c.volume_ul for c in working), 3)})


def _destinations(worklist: Worklist, limits: dict) -> Check:
    """Multi-Dispense: are the destination wells on the plates we were told about?"""
    plates = limits.get("plates") or {}
    unknown_plate, off_plate = [], []
    named = 0
    for channel in worklist.channels:
        for d in channel.dispenses:
            if d.plate:
                named += 1
            plate = plates.get(d.plate) if d.plate else plates.get(worklist.plate)
            if plate is None:
                unknown_plate.append(d.plate or worklist.plate or "(the command's plate)")
                continue
            rows, columns = int(plate.get("rows", 0)), int(plate.get("columns", 0))
            row, column = _index(d.well)
            if not (0 <= row < rows and 0 <= column < columns):
                off_plate.append(f"{d.plate or ''}{':' if d.plate else ''}{d.well}")

    if off_plate:
        return Check("destinations", PROBLEM,
                     f"{len(off_plate)} destination(s) are not wells of the plate they name, "
                     f"for example {off_plate[0]}.", {"wells": off_plate[:20]})
    if unknown_plate:
        missing = sorted(set(unknown_plate))
        return Check("destinations", GAP,
                     "Destination wells were not checked: no well layout was given for "
                     + ", ".join(missing[:5]) + ".", {"plates": missing})
    multi = sum(1 for c in worklist.channels if len(c.dispenses) > 1)
    return Check("destinations", OK,
                 f"Every destination is a well of its plate. {multi} channel(s) feed more than one well"
                 + (f", and {named} destination(s) name their plate." if named else "."),
                 {"multi_destination_channels": multi, "plate_named_destinations": named})


def _offsets(worklist: Worklist) -> Check:
    """How often MM4 would have to move the head, and how many dispenses it makes."""
    offsets: dict[tuple[int, int], int] = {}
    for channel in worklist.channels:
        row, column = _index(channel.name)
        for d in channel.dispenses:
            well_row, well_column = _index(d.well)
            key = (well_column - column, well_row - row)
            offsets[key] = offsets.get(key, 0) + 1
    if not offsets:
        return Check("head_offsets", PROBLEM, "No channel dispenses anywhere.")
    dispenses = sum(offsets.values())
    return Check(
        "head_offsets", OK,
        f"The head would move to {len(offsets)} offset position(s) and dispense {dispenses} time(s). "
        "MM4's own Test button reports these two numbers, so they can be compared directly. "
        "Whether every channel can reach its well also depends on the labware's well spacing, "
        "which this helper does not have.",
        {"offsets": len(offsets), "dispenses": dispenses,
         "busiest_offset": max(offsets.items(), key=lambda kv: kv[1])[0]})


def _tip_capacity(worklist: Worklist, limits: dict) -> Check:
    """Volume plus air gaps against what a tip holds."""
    capacity = limits.get("tip_capacity_ul")
    if not capacity:
        return Check("tip_capacity", GAP,
                     "Tip capacity was not checked: no tip type or capacity was given.")
    capacity = float(capacity)
    over = []
    for channel in worklist.channels:
        if worklist.kind == "multi_dispense":
            load = sum(d.volume_ul for d in channel.dispenses)
        else:
            load = channel.volume_ul + channel.lead_air_gap_ul + channel.trail_air_gap_ul
        if load > capacity:
            over.append((channel.name, round(load, 3)))
    if over:
        return Check("tip_capacity", PROBLEM,
                     f"{len(over)} channel(s) are asked for more than the {capacity:g} uL a tip holds, "
                     f"for example {over[0][0]} at {over[0][1]:g} uL.",
                     {"tip_capacity_ul": capacity, "channels": over[:20]})
    return Check("tip_capacity", OK,
                 f"Every channel stays inside the {capacity:g} uL a tip holds"
                 + (" (liquid plus air gaps)." if worklist.kind != "multi_dispense"
                    else ", counting all of its dispenses as one load."),
                 {"tip_capacity_ul": capacity})


def _totals(worklist: Worklist, limits: dict) -> Check:
    """What each well is asked for, against what the plate's wells hold.

    For a dispense the volume goes into the well, for an aspirate it comes out
    of it. Either way it cannot be more than the well holds, so the comparison
    is the same one; the wording says which direction it is.
    """
    plates = limits.get("plates") or {}
    direction = "drawn from" if worklist.kind in ("aspirate", "lld") else "put into"
    per_well: dict[str, float] = {}
    if worklist.kind == "multi_dispense":
        for channel in worklist.channels:
            for d in channel.dispenses:
                key = f"{d.plate or worklist.plate or ''}|{d.well}"
                per_well[key] = per_well.get(key, 0.0) + d.volume_ul
    else:
        for channel in worklist.channels:
            key = f"{worklist.plate or ''}|{channel.name}"
            per_well[key] = per_well.get(key, 0.0) + channel.volume_ul

    over = []
    checked = 0
    for key, volume in per_well.items():
        plate_name, _, well = key.partition("|")
        capacity = (plates.get(plate_name) or {}).get("well_volume_ul")
        if not capacity:
            continue
        checked += 1
        if volume > float(capacity):
            over.append((f"{plate_name}:{well}" if plate_name else well, round(volume, 3)))

    total = round(sum(per_well.values()), 3)
    if over:
        return Check("well_volumes", PROBLEM,
                     f"{len(over)} well(s) have more {direction} them than the plate's well volume, "
                     f"for example {over[0][0]} at {over[0][1]:g} uL.",
                     {"wells": over[:20], "total_ul": total, "direction": direction})
    if not checked:
        return Check("well_volumes", GAP,
                     f"Well volumes were not checked: no well volume was given for any plate. "
                     f"The worklist moves {total:g} uL in total.",
                     {"total_ul": total, "wells": len(per_well)})
    return Check("well_volumes", OK,
                 f"All {checked} well(s) stay inside the plate's well volume, counting what is "
                 f"{direction} each one. The worklist moves {total:g} uL in total.",
                 {"total_ul": total, "wells": len(per_well), "direction": direction})


def summarize(checks: list[Check]) -> dict:
    return {
        "checks": [asdict(c) for c in checks],
        "problems": sum(1 for c in checks if c.status == PROBLEM),
        "gaps": sum(1 for c in checks if c.status == GAP),
        "checked_by": "this helper's own arithmetic, not an MM4 simulation",
    }
