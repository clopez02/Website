"""Two checks a plan or a method must pass before it is called done.

Both come from mistakes made in review on 2026-12-31, so they are checked by a
script from now on rather than remembered.

1. **A tip may serve many destinations, never two sources.** Reusing tips
   across destination plates is fine when the dispense is jet and never touches
   what is already in the well. Carrying one tip from source well A1 to source
   well A2 moves sample between wells, which is contamination, not economy.
2. **A mix is smaller than what the well holds at that moment.** Mixing 500 uL
   in a well holding 400 uL pulls air, spits, and on a deep-well plate climbs
   the tip. The volume present is tracked as the plan runs, so the check sees
   the well as it is at that step, not as it was loaded.

A plan is a list of dicts, each with an ``op``:

    {"op": "load",    "well": "Source:A1", "volume": 400}
    {"op": "pickup",  "tips": ["t1"]}            # or one "tip"
    {"op": "mix",     "tip": "t1", "well": "Source:A1", "volume": 200, "cycles": 3}
    {"op": "aspirate","tip": "t1", "well": "Source:A1", "volume": 30}
    {"op": "dispense","tip": "t1", "well": "Plate1:A1", "volume": 30}
    {"op": "eject",   "tips": ["t1"]}

``check_plan`` returns a list of failures, empty when the plan passes.
"""
from __future__ import annotations

MIX_FRACTION = 0.8   # a mix over this much of what is in the well is too close


class PlanError(ValueError):
    """A plan breaks one of the rules above."""


def _tips(op: dict) -> list[str]:
    if "tips" in op:
        return list(op["tips"])
    return [op["tip"]] if "tip" in op else []


def check_plan(plan: list[dict], mix_fraction: float = MIX_FRACTION) -> list[str]:
    """Every way this plan breaks rule 13 or rule 14, in the order it breaks them."""
    bad: list[str] = []
    held: dict[str, float] = {}        # well -> uL in it now
    source_of: dict[str, str] = {}     # tip instance -> the source well it owns
    instance: dict[str, int] = {}      # tip -> how many times it has been picked up

    def inst(tip: str) -> str:
        return f"{tip}#{instance.get(tip, 0)}"

    for n, op in enumerate(plan, 1):
        kind = op["op"]
        where = f"step {n} ({kind})"

        if kind == "load":
            held[op["well"]] = held.get(op["well"], 0.0) + float(op["volume"])

        elif kind == "pickup":
            for tip in _tips(op):
                instance[tip] = instance.get(tip, 0) + 1
                source_of.pop(inst(tip), None)

        elif kind == "eject":
            for tip in _tips(op):
                source_of.pop(inst(tip), None)

        elif kind == "mix":
            well, vol = op["well"], float(op["volume"])
            present = held.get(well, 0.0)
            if vol >= present:
                bad.append(f"{where}: mixes {vol:g} uL in {well}, which holds "
                           f"{present:g} uL. A mix must be less than that.")
            elif vol > present * mix_fraction:
                bad.append(f"{where}: mixes {vol:g} uL in {well} of the {present:g} uL "
                           f"present, over {mix_fraction:.0%} of it. Leave more margin.")
            for tip in _tips(op):
                owner = source_of.setdefault(inst(tip), well)
                if owner != well:
                    bad.append(f"{where}: tip {tip} mixes in {well} after working in "
                               f"{owner}. One tip, one source well.")

        elif kind == "aspirate":
            well, vol = op["well"], float(op["volume"])
            present = held.get(well, 0.0)
            if vol > present:
                bad.append(f"{where}: draws {vol:g} uL from {well}, which holds "
                           f"{present:g} uL.")
            held[well] = present - vol
            for tip in _tips(op):
                owner = source_of.setdefault(inst(tip), well)
                if owner != well:
                    bad.append(f"{where}: tip {tip} draws from {well} after drawing "
                               f"from {owner}. One tip, one source well; pick up a "
                               f"fresh tip for each source.")

        elif kind == "dispense":
            held[op["well"]] = held.get(op["well"], 0.0) + float(op["volume"])

        else:
            bad.append(f"{where}: unknown op {kind!r}.")

    return bad


def require(plan: list[dict], mix_fraction: float = MIX_FRACTION) -> None:
    """Raise unless the plan passes both checks."""
    bad = check_plan(plan, mix_fraction)
    if bad:
        raise PlanError("\n".join(bad))


def _self_test() -> None:
    # The stamp as it should be: 96 tips, each well keeping its own.
    good: list[dict] = [{"op": "load", "well": f"Source:{w}", "volume": 400}
                        for w in ("A1", "A2")]
    good.append({"op": "pickup", "tips": ["tA1", "tA2"]})
    for w in ("A1", "A2"):
        good.append({"op": "mix", "tip": f"t{w}", "well": f"Source:{w}",
                     "volume": 200, "cycles": 3})
    for plate in range(1, 11):
        for w in ("A1", "A2"):
            good.append({"op": "aspirate", "tip": f"t{w}", "well": f"Source:{w}",
                         "volume": 30})
            good.append({"op": "dispense", "tip": f"t{w}", "well": f"Plate{plate}:{w}",
                         "volume": 30})
    good.append({"op": "eject", "tips": ["tA1", "tA2"]})
    assert check_plan(good) == [], check_plan(good)

    # One tip across two source wells: the first mistake.
    shared = [{"op": "load", "well": "Source:A1", "volume": 400},
              {"op": "load", "well": "Source:A2", "volume": 400},
              {"op": "pickup", "tips": ["t1"]},
              {"op": "aspirate", "tip": "t1", "well": "Source:A1", "volume": 30},
              {"op": "aspirate", "tip": "t1", "well": "Source:A2", "volume": 30}]
    assert any("One tip, one source well" in m for m in check_plan(shared))
    # The same tip is fine again once it has been changed.
    shared.insert(4, {"op": "eject", "tips": ["t1"]})
    shared.insert(5, {"op": "pickup", "tips": ["t1"]})
    assert check_plan(shared) == [], check_plan(shared)

    # A mix bigger than the well holds: the second mistake.
    over = [{"op": "load", "well": "Source:A1", "volume": 400},
            {"op": "pickup", "tips": ["t1"]},
            {"op": "mix", "tip": "t1", "well": "Source:A1", "volume": 500}]
    assert any("must be less than that" in m for m in check_plan(over))
    over[2]["volume"] = 360          # inside the well but too close to the surface
    assert any("Leave more margin" in m for m in check_plan(over))
    over[2]["volume"] = 200
    assert check_plan(over) == []
    print("check_plan: both rules hold, on the plans that pass and the ones that fail.")


if __name__ == "__main__":
    _self_test()
