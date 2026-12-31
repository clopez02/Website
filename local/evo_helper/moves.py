"""The file behind a worklist: every move, with its labels, wells and volume (Cyrus).

    source,source_well,dest,dest_well,volume_ul
    TS1,1,DWP Stamp 1,A1,50

Labels are the ones on the worktable. A well is A1 style or a position number. How many
moves there are is the number of lines, so nothing else is asked. A volume of 0 is a dropout:
it is left out, and said so. The columns can be in any order.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .plan import Plan
from .worktable import EvoError, well_index

COLUMNS = ("source", "source_well", "dest", "dest_well", "volume_ul")


def read_moves(path: object, plan: Plan) -> tuple[list[dict], list[str]]:
    """The moves, and a line for each that is left out. `plan` is only used for its worktable."""
    try:
        with Path(str(path)).open(encoding="utf-8-sig", newline="") as f:
            rows = [[c.strip() for c in r] for r in csv.reader(f)]
    except (OSError, UnicodeDecodeError) as exc:
        raise EvoError(f"The worklist file cannot be read: {exc}") from None
    head = [c.lower() for c in rows[0]] if rows else []
    if sorted(head) != sorted(COLUMNS):
        raise EvoError(f"The worklist file must start with the line: {','.join(COLUMNS)}")
    out, left_out, seen = [], [], {}
    for n, row in enumerate(rows[1:], 2):
        if not any(row):
            continue
        try:
            if len(row) != len(head):
                raise EvoError(f"it has {len(row)} values, not {len(head)}")
            x = dict(zip(head, row))
            gaps = [k for k in COLUMNS if not x[k] and k != "source_well"]
            if gaps:
                raise EvoError(f"{', '.join(gaps)} is missing")
            for k in ("source", "dest"):
                if x[k] not in plan.placed:
                    raise EvoError(f"there is no {x[k]!r} on the worktable {plan.worktable.name}")
            source, dest = plan.kind(x["source"]), plan.kind(x["dest"])
            if not source.is_trough and not x["source_well"]:
                raise EvoError("source_well is missing")
            a = 0 if source.is_trough else well_index(x["source_well"], source)
            b = well_index(x["dest_well"], dest)
            try:
                volume = float(x["volume_ul"])
            except ValueError:
                volume = -1
            if not 0 <= volume < float("inf"):
                raise EvoError(f"{x['volume_ul']!r} is not a volume")
            key = (x["source"], a, x["dest"], b)
            if key in seen:
                raise EvoError(f"the same move is already on line {seen[key]}")
        except EvoError as exc:
            raise EvoError(f"Worklist file, line {n}: {exc}.".replace("..", ".")) from None
        seen[key] = n
        if volume:
            out.append({"source": x["source"], "source_well": a or None, "dest": x["dest"], "dest_well": b, "volume_ul": volume})
        else:
            left_out.append(f"{x['dest']} {x['dest_well']}: 0 uL.")
    if not out:
        raise EvoError("The worklist file has no moves.")
    return out, left_out
