"""Checks on an output before anyone opens it. Ours, not an EVOware simulation."""
from __future__ import annotations

from collections import Counter

from .plan import Plan, Transfer

BY = "this helper's own reading of the file, not an EVOware simulation"


def _check(name: str, ok: bool | None, detail: str) -> dict:
    return {"name": name, "status": {True: "ok", False: "problem", None: "gap"}[ok], "detail": detail}


def compare(plan: Plan, got: list[Transfer]) -> dict:
    def key(t: Transfer):
        return (t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 3))

    want, have = Counter(map(key, plan.transfers)), Counter(map(key, got))
    if want == have:
        return _check("round_trip", True, f"All {len(got)} transfers read back as asked.")
    lost, extra = list((want - have).elements()), list((have - want).elements())
    return _check("round_trip", False, f"{len(lost)} transfers missing and {len(extra)} unexpected, "
                                       f"first: {(lost or extra)[0]}.")


def run_checks(plan: Plan, got: list[Transfer], tips_used: int) -> dict:
    volumes = [t.volume_ul for t in plan.transfers]
    capacity = plan.types[plan.tip_type].tip_capacity_ul
    checks = [compare(plan, got)]

    over = [v for v in volumes if round(plan.tip_load(v), 2) > capacity]
    checks.append(_check("tip_capacity", not over,
                         f"{len(over)} transfers do not fit the {capacity:g} uL tip with their extra liquid and air gap, "
                         f"largest {max(over):g} uL." if over
                         else f"Every transfer fits the {capacity:g} uL tip, with its extra liquid and air gap."))

    ranges = [(lo, hi) for kind, lo, hi in plan.liquid_ranges if kind == "DiTi"]
    outside = sorted({v for v in volumes if not any(lo <= v < hi for lo, hi in ranges)})
    checks.append(_check(
        "liquid_class", not outside,
        f"{plan.liquid_class} has no settings for disposable tips." if not ranges
        else f"{plan.liquid_class} has no settings for {outside[0]:g} uL." if outside
        else f"{plan.liquid_class} covers every volume with disposable tips."))

    racks = sum(p.type == plan.tip_type for p in plan.placed.values())
    there = racks * plan.types[plan.tip_type].positions
    checks.append(_check("tips_on_deck", tips_used <= there,
                         f"{tips_used} tips used, {there} on the worktable if its {racks} racks start full."))

    both = {(t.source, t.source_pos) for t in plan.transfers} & {(t.dest, t.dest_pos) for t in plan.transfers}
    checks.append(_check("order", None if both else True,
                         f"{len(both)} wells are both filled and drawn from, so the order matters. It is kept as given."
                         if both else "No well is both filled and drawn from."))
    checks.append(_check("well_volumes", None, "Not checked: EVOware's labware list does not say how much a "
                                               "well holds, and the starting volumes were not given."))
    return {"checks": checks, "problems": sum(c["status"] == "problem" for c in checks),
            "gaps": sum(c["status"] == "gap" for c in checks), "checked_by": BY}
