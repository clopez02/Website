"""Turns measured concentrations into sample and diluent volumes.

The file has a header, then one line per well:  well,conc
The request carries: concentrations, target_conc, final_ul, sample, diluent, dest.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from .worktable import EvoError

SMALLEST_UL = 3.0        # lowest volume of the liquid classes checked so far


def volumes(path: Path, target: float, final: float, smallest: float = SMALLEST_UL) -> tuple[list[tuple], list[str]]:
    """(well, sample uL, diluent uL) for each well that can be made, and a line for each that cannot."""
    if target <= 0 or final <= 0:
        raise EvoError("target_conc and final_ul must be above 0.")
    try:
        rows = [[c.strip() for c in r] for r in csv.reader(path.read_text(encoding="ascii").splitlines()) if r]
    except (OSError, UnicodeDecodeError) as exc:
        raise EvoError(f"The concentration file cannot be read: {exc}") from None
    if not rows or [c.lower() for c in rows[0]] != ["well", "conc"]:
        raise EvoError("The concentration file must start with the line: well,conc")
    made, flagged, seen = [], [], set()
    for n, row in enumerate(rows[1:], 2):
        name = row[0].upper()
        if len(row) != 2 or not re.fullmatch(r"[A-H]([1-9]|1[0-2])", name) or name in seen:
            raise EvoError(f"Concentration file, row {n}: not a new well and a number.")
        seen.add(name)
        try:
            conc = float(row[1])
        except ValueError:
            raise EvoError(f"Concentration file, row {n}: {row[1]!r} is not a number.") from None
        if not 0 <= conc < 1e6:
            raise EvoError(f"Concentration file, row {n}: {row[1]} is not a possible concentration.")
        if conc < target:
            flagged.append(f"{name}: {conc:g} is already below the target of {target:g}.")
            continue
        sample = round(target * final / conc, 2)
        diluent = round(final - sample, 2)
        low = [f"{what} {v:g} uL" for what, v in (("sample", sample), ("diluent", diluent)) if 0 < v < smallest]
        if low:
            flagged.append(f"{name}: {' and '.join(low)} is under {smallest:g} uL.")
        else:
            made.append((name, sample, diluent))
    if not made:
        raise EvoError("No well in the concentration file can be pipetted. " + " ".join(flagged[:4]))
    return made, flagged


def expand(spec: dict) -> tuple[dict, list[str]]:
    """The same request with its transfers worked out. Diluent goes in first."""
    if "concentrations" not in spec:
        return spec, []
    gaps = [k for k in ("target_conc", "final_ul", "sample", "diluent", "dest") if not spec.get(k)]
    if gaps:
        raise EvoError(f"Still needed: {', '.join(gaps)}.")
    made, flagged = volumes(Path(spec["concentrations"]), float(spec["target_conc"]), float(spec["final_ul"]))
    move = lambda source, well, ul: {"source": source, **({"source_well": well} if source == spec["sample"] else {}),
                                     "dest": spec["dest"], "dest_well": well, "volume_ul": ul}
    transfers = [move(spec["diluent"], w, d) for w, _, d in made if d] + [move(spec["sample"], w, s) for w, s, _ in made]
    return {**spec, "transfers": transfers}, flagged
