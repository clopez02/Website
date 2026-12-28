"""Reads what an EVOware run did from its own log, and compares it with the plan.

EVOware starts a new `EVO_*.LOG` for each run. Every move is written like this,
with the well as "column, row" and the place as [grid, site], sites from 1:

    tip 1 : aspirate 52.60ul  1, 1 96 Well DeepWell square [19,1]
                     50.00ul "Water free dispense" DiTi <15.01 - 200.01ul> Single

The first volume includes the liquid class's extra liquid. The second is the
volume the script asked for, and is the one compared.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .plan import Plan, Transfer
from .worktable import EvoError

MOVE = re.compile(r"tip (\d+) : (aspirate|dispense) [\d.]+.l +(\d+), *(\d+) (.+?) \[(\d+),(\d+)\]\s*$")
AMOUNT = re.compile(r'^\s+([\d.]+).l "([^"]+)" (\S+)')
FETCH = re.compile(r"tip (\d+) : fetch DiTis +(\d+), *(\d+) (.+?) \[(\d+),(\d+)\]")
START = re.compile(r'Starting program "([^"]+)"')


def read_run(path: Path, plan: Plan) -> dict:
    """Transfers and tips in the log. Raises if the log is not of one whole run."""
    lines = path.read_text(encoding="cp1252").splitlines()
    places = {(p.grid, p.site + 1): p.label for p in plan.placed.values()}
    held: dict[int, tuple[str, int, float]] = {}
    moved: list[Transfer] = []
    classes: set[str] = set()
    tips = []
    names = [m[1] for line in lines if (m := START.search(line))]
    if len(names) != 1:
        raise EvoError(f"{path.name} holds {len(names)} runs, not one.")
    for n, line in enumerate(lines):
        if m := FETCH.search(line):
            tips.append((int(m[5]), int(m[6]), int(m[2]), int(m[3])))
        m = MOVE.search(line)
        if not m:
            continue
        amount = AMOUNT.match(lines[n + 1]) if n + 1 < len(lines) else None
        label = places.get((int(m[6]), int(m[7])))
        if not amount or not label:
            raise EvoError(f"Log line {n + 1} cannot be read: {line.strip()}")
        kind, tip, volume = plan.kind(label), int(m[1]), float(amount[1])
        well = 0 if kind.is_trough else (int(m[3]) - 1) * kind.rows + int(m[4])
        classes.add(amount[2])
        if m[2] == "aspirate":
            held[tip] = (label, well, volume)
        elif tip not in held or volume > held[tip][2] + 0.006:
            raise EvoError(f"Log line {n + 1}: tip {tip} dispenses more than it took up.")
        else:
            source, source_well, left = held[tip]
            moved.append(Transfer(source, source_well, label, well, volume))
            held[tip] = (source, source_well, left - volume)
    return {"script": names[0], "transfers": moved, "tips": tips, "liquid_classes": classes,
            "finished": any("Script finished." in x for x in lines)}


def compare(plan: Plan, run: dict, tips: int | None = None) -> list[str]:
    """Every difference between the plan and the run. An empty list is a match.

    `tips` is how many the script should pick up, when that is not one per
    transfer: the CSV script picks up a full row of tips for every column.
    """
    def key(t: Transfer):
        return t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 2)

    want, got = Counter(map(key, plan.transfers)), Counter(map(key, run["transfers"]))
    out = [f"missing: {k}" for k in (want - got).elements()] + [f"not asked for: {k}" for k in (got - want).elements()]
    if run["liquid_classes"] - {plan.liquid_class}:
        out.append(f"liquid class: {sorted(run['liquid_classes'])}")
    if len(set(run["tips"])) != len(run["tips"]):
        out.append("a tip position was used twice")
    expected = len(plan.transfers) if tips is None else tips
    if len(run["tips"]) != expected:
        out.append(f"{len(run['tips'])} tips, expected {expected}")
    return out
