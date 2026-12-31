"""Checks on an output before anyone opens it. Ours, not an EVOware simulation."""
from __future__ import annotations

from collections import Counter

from .plan import Plan, Transfer

BY = "this helper's own reading of the file, not an EVOware simulation"


def _check(name: str, ok: bool | None, detail: str) -> dict:
    return {"name": name, "status": {True: "ok", False: "problem", None: "gap"}[ok], "detail": detail}


def compare(plan: Plan, got: list[Transfer]) -> dict:
    def key(t: Transfer):
        return (t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 3), t.liquid_class or plan.liquid_class)

    want, have = Counter(map(key, plan.transfers)), Counter(map(key, got))
    if want == have:
        return _check("round_trip", True, f"All {len(got)} transfers read back as asked.")
    lost, extra = list((want - have).elements()), list((have - want).elements())
    return _check("round_trip", False, f"{len(lost)} transfers missing and {len(extra)} unexpected, "
                                       f"first: {(lost or extra)[0]}.")


def run_checks(plan: Plan, got: list[Transfer], tips_used: int, by_type: dict | None = None) -> dict:
    checks = [compare(plan, got)]

    capacity = lambda p: p.holds_ul
    names = " and ".join(f"{capacity(p):g} uL" for p in plan.tools.values())
    over = [t.volume_ul for t in plan.transfers if round(plan.tool(t).tip_load(t.volume_ul), 2) > capacity(plan.tool(t))]
    checks.append(_check("tip_capacity", not over,
                         f"{len(over)} transfers do not fit the {names} that a tip and its syringe hold, with their extra liquid and air gap, "
                         f"largest {max(over):g} uL." if over
                         else f"Every transfer fits the {names} that a tip and its syringe hold, with its extra liquid and air gap."))

    ranges = {name: [(lo, hi) for kind, lo, hi in p.liquid_ranges if kind == "DiTi"] for name, p in plan.tools.items()}
    outside = sorted({(t.volume_ul, plan.tool(t).liquid_class) for t in plan.transfers
                      if not any(lo <= t.volume_ul < hi for lo, hi in ranges[plan.tool(t).liquid_class])})
    checks.append(_check(
        "liquid_class", not outside,
        f"{plan.liquid_class} has no settings for disposable tips." if not ranges[plan.liquid_class]
        else f"{outside[0][1]} has no settings for {outside[0][0]:g} uL." if outside
        else f"{' and '.join(plan.tools)} cover{'' if plan.second else 's'} every volume with disposable tips."))

    need = by_type or {plan.tip_type: tips_used}
    there = {p.tip_type: p.tips_there() for p in plan.tools.values()}
    checks.append(_check("tips_on_deck", all(n <= there.get(tip, 0) for tip, n in need.items()), " ".join(
        f"{tip}: {n} tips used, {there.get(tip, 0)} on the worktable if its racks start full." for tip, n in need.items())))

    both = {(t.source, t.source_pos) for t in plan.transfers} & {(t.dest, t.dest_pos) for t in plan.transfers}
    checks.append(_check("order", None if both else True,
                         f"{len(both)} wells are both filled and drawn from, so the order matters. It is kept as given."
                         if both else "No well is both filled and drawn from."))
    checks.append(_check("well_volumes", None, "Not checked: EVOware's labware list does not say how much a "
                                               "well holds, and the starting volumes were not given."))
    return {"checks": checks, "problems": sum(c["status"] == "problem" for c in checks),
            "gaps": sum(c["status"] == "gap" for c in checks), "checked_by": BY}
