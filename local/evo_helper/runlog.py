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
MIX = re.compile(r"tip \d+ : mix ([\d.]+).l \((\d+)x\) +(\d+), *(\d+) .+? \[(\d+),(\d+)\]\s*$")
AMOUNT = re.compile(r'^\s+([\d.]+).l "([^"]+)" (\S+)')
FETCH = re.compile(r"tip (\d+) : fetch DiTis +(\d+), *(\d+) (.+?) \[(\d+),(\d+)\]")
START = re.compile(r'Starting program "([^"]+)"')


def read_run(path: Path, plan: Plan) -> dict:
    """Transfers and tips in the log. Raises if the log is not of one whole run."""
    lines = path.read_text(encoding="cp1252").splitlines()
    places = {(p.grid, p.site + 1): p.label for p in plan.placed.values()}
    held: dict[int, tuple[str, int, float]] = {}
    moved: list[Transfer] = []
    racks: dict[int, str] = {}
    wrong_tips = 0
    tips, mixes, channels = [], [], []
    names = [m[1] for line in lines if (m := START.search(line))]
    if len(names) != 1:
        raise EvoError(f"{path.name} holds {len(names)} runs, not one.")
    for n, line in enumerate(lines):
        if m := FETCH.search(line):
            tips.append((int(m[5]), int(m[6]), int(m[2]), int(m[3])))
            racks[int(m[1])] = m[4]
        if m := MIX.search(line):
            label = places.get((int(m[5]), int(m[6])))
            if not label:
                raise EvoError(f"Log line {n + 1} cannot be read: {line.strip()}")
            mixes.append((label, (int(m[3]) - 1) * plan.kind(label).rows + int(m[4]), float(m[1]), int(m[2])))
        m = MOVE.search(line)
        if not m:
            continue
        amount = AMOUNT.match(lines[n + 1]) if n + 1 < len(lines) else None
        label = places.get((int(m[6]), int(m[7])))
        if not amount or not label:
            raise EvoError(f"Log line {n + 1} cannot be read: {line.strip()}")
        kind, tip, volume = plan.kind(label), int(m[1]), float(amount[1])
        well = 0 if kind.is_trough else (int(m[3]) - 1) * kind.rows + int(m[4])
        wrong_tips += amount[2] not in plan.tools or racks.get(tip) != plan.tools[amount[2]].tip_type
        if m[2] == "aspirate":
            held[tip] = (label, well, volume)
        elif tip not in held or volume > held[tip][2] + 0.006:
            raise EvoError(f"Log line {n + 1}: tip {tip} dispenses more than it took up.")
        else:
            source, source_well, left = held[tip]
            moved.append(Transfer(source, source_well, label, well, volume, amount[2]))
            channels.append(tip)
            held[tip] = (source, source_well, left - volume)
    return {"script": names[0], "transfers": moved, "channels": channels, "tips": tips, "mixes": mixes, "wrong_tips": wrong_tips,
            "finished": _finished(lines)}


def _finished(lines: list[str]) -> bool:
    """A run started in the window logs "Script finished.". One started through the API
    logs that its thread ended, cancelled or not, and then answers IDLE if it went well."""
    if any("Script finished." in x for x in lines):
        return True
    ended = next((n for n, x in enumerate(lines) if "CScript::Execute finished" in x), None)
    if ended is None or any('Answer  "0;ERROR"' in x for x in lines):
        return False
    return any('Answer  "0;IDLE"' in x for x in lines[ended:])


def _drawn_after(transfers) -> Counter:
    """For each transfer, how many times its source well had been filled before it."""
    fills: Counter = Counter()
    out: Counter = Counter()
    for t in transfers:
        if t.source_pos and fills[t.source, t.source_pos]:
            out[t.source, t.source_pos, t.dest, t.dest_pos, fills[t.source, t.source_pos]] += 1
        fills[t.dest, t.dest_pos] += 1
    return out


def compare(plan: Plan, run: dict, tips: int | None = None, mixes: list = ()) -> list[str]:
    """Every difference between the plan and the run. An empty list is a match.

    `tips` is how many the script should pick up, when that is not one per
    transfer: the CSV script picks up a full row of tips for every column.
    """
    def key(t: Transfer):
        return t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 2), t.liquid_class or plan.liquid_class

    want, got = Counter(map(key, plan.transfers)), Counter(map(key, run["transfers"]))
    out = [f"missing: {k}" for k in (want - got).elements()] + [f"not asked for: {k}" for k in (got - want).elements()]
    if not out and _drawn_after(plan.transfers) != _drawn_after(run["transfers"]):
        out.append("order: a well is drawn from before, or after, it should have been filled")
    wrong = (Counter(mixes) - Counter(run["mixes"])) + (Counter(run["mixes"]) - Counter(mixes))
    out += [f"mix differs: {m}" for m in wrong.elements()]
    if run["wrong_tips"]:
        out.append(f"{run['wrong_tips']} moves used a tip that does not go with their liquid class")
    if len(set(run["tips"])) != len(run["tips"]):
        out.append("a tip position was used twice")
    expected = len(plan.transfers) if tips is None else tips
    if len(run["tips"]) != expected:
        out.append(f"{len(run['tips'])} tips, expected {expected}")
    return out
