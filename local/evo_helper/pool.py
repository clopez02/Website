"""Picks from several source wells, combined in one well.

Every source well gets its own new tip on its own channel, so up to 8 picks are drawn in one trip.
Only one tip fits in the pool's well, so the channels take turns there. They dispense from above the
liquid, which keeps them clean: a pick too large for one tip goes back with the same one. A last, new
tip mixes the pool.

The volumes are settings at the top. The script adds them up and stops before a tip is picked up when
the pool would be more than its well holds.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .csvscript import limits
from .dilution import stop_if
from .method import set_var
from .plan import Plan, Transfer
from .script import AIR_GAP, AIR_SPEED, read_selection, selection
from .worktable import EvoError, well_name

MIX_TIMES = 5
CLEARANCE_MM = 5.0              # our choice: between the pool and a tip that dispenses into it


def plan_spec(spec: dict) -> dict:
    """The request with its picks as transfers, for `make_plan`."""
    picks, dest = spec.get("picks"), spec.get("dest")
    gaps = [k for k in ("picks", "dest", "dest_well", "well_max_ul") if not spec.get(k)]
    if gaps:
        raise EvoError(f"Still needed: {', '.join(gaps)}.")
    return {**spec, "transfers": [{"source": spec.get("source"), **p, "dest": dest, "dest_well": spec["dest_well"]} for p in picks]}


def design(spec: dict, plan: Plan) -> dict:
    """Checks the request, and says how each pick is split and how the pool is mixed."""
    low, high = limits(plan)
    most = float(spec.get("max_transfer_ul") or high)
    picks, pool = plan.transfers, sum(t.volume_ul for t in plan.transfers)
    well_max, have, dead = float(spec["well_max_ul"]), spec.get("source_ul"), float(spec.get("dead_ul") or 0)
    if "free dispense" not in plan.liquid_class:
        raise EvoError("Pooling needs a free dispense liquid class, so that no tip touches the pool and goes back to a source.")
    if not low <= most <= high:
        raise EvoError(f"max_transfer_ul must be {low:g} to {high:g} uL for {plan.tip_type} and {plan.liquid_class}.")
    for t in picks:
        name = f"{t.source} {well_name(t.source_pos, plan.kind(t.source))}"
        if plan.kind(t.source).is_trough or (t.source, t.source_pos) == (t.dest, t.dest_pos):
            raise EvoError(f"{t.source} cannot be a pick: it is a trough, or the pool itself.")
        if t.volume_ul < low:
            raise EvoError(f"{name}: {t.volume_ul:g} uL is less than {low:g} uL, the least for this tip and liquid class.")
        if have is not None and t.volume_ul > float(have) - dead:
            raise EvoError(f"{name}: {t.volume_ul:g} uL is more than the {float(have) - dead:g} uL that can be drawn from it.")
    twice = [k for k, n in Counter((t.source, t.source_pos) for t in picks).items() if n > 1]
    if twice:
        raise EvoError(f"{twice[0][0]} {well_name(twice[0][1], plan.kind(twice[0][0]))} is picked twice. Give it once, with its whole volume.")
    if pool > well_max:
        raise EvoError(f"The pool would be {pool:g} uL, and its well holds {well_max:g} uL.")
    mix = spec.get("mix", True)
    mix_ul = 0.0 if mix is False else float(spec.get("mix_ul") or min(pool / 2, high) // 1)
    if mix_ul and not low <= mix_ul <= min(high, pool - 1):
        raise EvoError(f"mix_ul must be {low:g} to {min(high, pool - 1):g} uL: less than the pool, and no more than the tip takes.")
    return {"pool": pool, "well_max": well_max, "most": most, "mix_ul": mix_ul, "times": int(spec.get("mix_times") or MIX_TIMES),
            "passes": [int(-(-round(t.volume_ul, 2) // most)) for t in picks]}


def _one(plan: Plan, command: str, channel: int, label: str, well: int, volume: str, extra: str = "") -> str:
    """A step for one channel (from 0) in one well."""
    place, volumes = plan.placed[label], ["0"] * 12
    volumes[channel] = f'"{volume}"'
    return (f'{command}({1 << channel},"{plan.liquid_class}",{",".join(volumes)},{place.grid},{place.site},1,'
            f'"{selection(plan.kind(label), [well])}",{extra}0,0);')


def steps(spec: dict, plan: Plan) -> tuple[list[str], dict]:
    d, waste = design(spec, plan), plan.placed[plan.waste]
    get = lambda mask: f'GetDITI2({mask},"{plan.tip_type}",0,0,{AIR_GAP},{AIR_SPEED});'
    drop = lambda mask: f"DropDITI({mask},{waste.grid},{waste.site},{AIR_GAP},{AIR_SPEED},0);"
    at = lambda label, well: f"{label} {well_name(well, plan.kind(label))}"
    to = plan.transfers[0]
    pool = at(to.dest, to.dest_pos)
    numbered = list(enumerate(zip(plan.transfers, d["passes"]), 1))
    out = ['Comment("SETTINGS. The uL from each source well, and what the pool well holds");',
           *(y for n, (t, _) in numbered for y in (f'Comment("Pick {n} is {at(t.source, t.source_pos)}");', set_var(f"volPick{n}", f"{t.volume_ul:g}"))),
           set_var("volWellMax", f"{d['well_max']:g}"), set_var("volTipMax", f"{d['most']:g}"), set_var("volMix", f"{d['mix_ul']:g}"),
           'Comment("CHECK. Add up the pool before a tip is picked up");', set_var("volPool", 0),
           *(set_var("volPool", f"volPool+volPick{n}") for n, _ in numbered),
           *stop_if("volPool", ">", "volWellMax", "the pool is more than its well holds")]
    for n, (_, passes) in numbered:
        out += [set_var(f"volPart{n}", f"volPick{n}/{passes}"),
                *stop_if(f"volPart{n}", ">", "volTipMax", f"pick {n} does not fit its tip in {passes} {'pass' if passes == 1 else 'passes'}")]
    if d["mix_ul"]:
        out += stop_if("volMix", ">", "volPool-1", "the mix volume is not less than the pool")
    # The top rows go to the first channels, so the arm does not have to reach over the back of the deck.
    order = sorted(numbered, key=lambda x: ((x[1][0].source_pos - 1) % plan.kind(x[1][0].source).rows, x[0]))
    for first in range(0, len(order), plan.channels):
        trip = list(enumerate(order[first:first + plan.channels]))
        mask = (1 << len(trip)) - 1
        out += [f'Comment("A new tip for each of {len(trip)} source wells");', get(mask)]
        for turn in range(1, max(p for _, (_, (_, p)) in trip) + 1):
            now = [(c, n, t) for c, (n, (t, p)) in trip if p >= turn]
            out += [f'Comment("Draw {"" if turn == 1 else "again, with the same tips, "}from {len(now)} source wells");',
                    *(_one(plan, "Aspirate", c, t.source, t.source_pos, f"volPart{n}") for c, n, t in now),
                    f'Comment("One channel at a time into {pool}, from above the liquid");',
                    *(_one(plan, "Dispense", c, t.dest, t.dest_pos, f"volPart{n}") for c, n, t in now)]
        out.append(drop(mask))
    if d["mix_ul"]:
        out += [f'Comment("Mix {pool} with a new tip");', get(1),
                _one(plan, "Mix", 0, to.dest, to.dest_pos, "volMix", f"{d['times']},"), drop(1)]
    return out, d


def parts(plan: Plan, d: dict) -> list[Transfer]:
    """Every transfer of the script, split picks in their parts."""
    return [Transfer(t.source, t.source_pos, t.dest, t.dest_pos, t.volume_ul / n) for t, n in zip(plan.transfers, d["passes"]) for _ in range(n)]


def mixes(plan: Plan, d: dict) -> list[tuple]:
    t = plan.transfers[0]
    return [(t.dest, t.dest_pos, d["mix_ul"], d["times"])] if d["mix_ul"] else []


# ------------------------------------------------------------------ checking
def height(database: Path, kind: str, volume: float) -> tuple[float, float]:
    """mm from the bottom of a straight well: the top of the liquid, and a dispense at the height
    in EVOware's labware list. Worked out from the well's area and its heights, in 0.1 mm."""
    for line in (database / "Carrier.cfg").read_bytes().decode("latin-1").split("\r\n"):
        f = line.split(";")
        if f[:2] == ["15", kind]:
            heights = [float(x) for x in f[5].split("/")]
            return volume / float(f[6]), (heights[0] - max(heights[1:])) / 10
    raise EvoError(f"{kind} is not in this PC's labware list.")


def one_source_each(moves: list[tuple[str, int, str, int]]) -> list[str]:
    """`moves`: get, aspirate or mix, the channel, and the labware and well. No tip may be in two wells it could carry over."""
    out, seen = [], {}
    for what, tip, label, well in moves:
        if what == "get":
            seen[tip] = None
        elif seen.get(tip) not in (None, (what, label, well)):
            out.append(f"the tip on channel {tip} was in {seen[tip][1]} and then in {label}, another well")
        else:
            seen[tip] = (what, label, well)
    return out


def step_moves(steps: list[str], plan: Plan) -> list[tuple[str, int, str, int]]:
    """The same list from the steps of a script, as `replay` gives them."""
    places, out = {(p.grid, p.site): p.label for p in plan.placed.values()}, []
    for line in steps:
        name, _, rest = line.partition("(")
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest)]
        on = [c for c in range(8) if name in ("GetDITI2", "Aspirate", "Mix") and int(a[0]) >> c & 1]
        if name == "GetDITI2":
            out += [("get", c + 1, "", 0) for c in on]
        elif on:
            label = places[int(a[14]), int(a[15])]
            out += [(name.lower(), c + 1, label, w) for c, w in zip(on, read_selection(a[17], plan.kind(label)))]
    return out


_LINE = re.compile(r"tip (\d+) : (fetch DiTis|aspirate|mix)\b.*? (\d+), *(\d+) (.+?) \[(\d+),(\d+)\]")


def log_moves(text: str, plan: Plan) -> list[tuple[str, int, str, int]]:
    places = {(p.grid, p.site + 1): p.label for p in plan.placed.values()}
    return [("get" if m[2].startswith("fetch") else m[2], int(m[1]), places.get((int(m[6]), int(m[7])), "?"), (int(m[3]) - 1) * 8 + int(m[4]))
            for m in _LINE.finditer(text)]
