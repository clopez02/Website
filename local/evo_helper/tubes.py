"""Moves tubes into a plate. From a file, or one to one when there is none.

Tubes are numbered straight through the racks in the order given: with 16 tubes to a
rack, tube 17 is the first one in the second rack. One to one means tube 1 to A1,
tube 2 to B1, and so on down the columns.

The file has a header, then one line per move:  tube,well,volume_ul
"""
from __future__ import annotations

import csv
from pathlib import Path

from .plan import Plan
from .worktable import EvoError, well_index


def _tube(text: object, plan: Plan, racks: list[str]) -> dict:
    try:
        tube = int(str(text))
    except ValueError:
        raise EvoError(f"{text!r} is not a tube number.") from None
    left = tube
    for rack in racks:
        holds = plan.kind(rack).positions
        if 1 <= left <= holds:
            return {"source": rack, "source_well": left}
        left -= holds
    raise EvoError(f"There is no tube {tube}: the racks hold {tube - left if tube > 0 else 'tubes from 1'}.")


def transfers(spec: dict, plan: Plan) -> list[dict]:
    racks, dest = [str(r) for r in spec["racks"]], str(spec["dest"])
    plate = plan.kind(dest)
    if spec.get("tubes_csv"):
        try:
            with Path(spec["tubes_csv"]).open(encoding="ascii", newline="") as f:
                rows = [[c.strip() for c in r] for r in csv.reader(f) if any(c.strip() for c in r)]
        except (OSError, UnicodeDecodeError) as exc:
            raise EvoError(f"The tube file cannot be read: {exc}") from None
        if not rows or [c.lower() for c in rows[0]] != ["tube", "well", "volume_ul"]:
            raise EvoError("The tube file must start with the line: tube,well,volume_ul")
        out, seen = [], set()
        for n, row in enumerate(rows[1:], 2):
            try:
                tube, well, volume = row
                volume, at = float(volume), well_index(well, plate)
                if not 0 < volume < float("inf"):
                    raise ValueError(f"{volume:g} is not a volume")
                source = _tube(tube, plan, racks)
            except (EvoError, ValueError) as exc:
                raise EvoError(f"Tube file, row {n}: {exc}") from None
            if at in seen:
                raise EvoError(f"Tube file, row {n}: {well} is filled twice.")
            seen.add(at)
            out.append({**source, "dest": dest, "dest_well": at, "volume_ul": volume})
        if not out:
            raise EvoError("The tube file has no rows.")
        return out
    gaps = [k for k in ("samples", "volume_ul") if not spec.get(k)]
    if gaps:
        raise EvoError(f"Without a file, one to one still needs: {', '.join(gaps)}.")
    count = int(spec["samples"])
    if not 1 <= count <= plate.positions:
        raise EvoError(f"The number of tubes must be 1 to {plate.positions}, the wells in {dest}.")
    return [{**_tube(n, plan, racks), "dest": dest, "dest_well": n, "volume_ul": spec["volume_ul"]}
            for n in range(1, count + 1)]
