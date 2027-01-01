"""Cherry picks from scattered wells, from a workflow spec, as a native script.

Each pick has its own channel and new tip. Picks from scattered wells are drawn one channel at a
time. When their destination wells follow each other down a column, all the tips dispense in one step.
"""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from pathlib import Path

from .checks import run_checks
from .csvscript import limits
from .method import replay, set_var
from .plan import Plan, Transfer, make_plan
from .pool import _one, one_source_each, step_moves
from .report import export_step
from .runlog import AMOUNT, MOVE, compare, read_run
from .script import AIR_GAP, AIR_SPEED, read_steps_back, selection
from .worktable import EvoError, well_name


def plan_of(spec: dict, setup: dict, config) -> Plan:
    """The spec's own transfer rows, on the labels that `setup` gives its plates."""
    rows = list(csv.DictReader(io.StringIO(spec["transfers"]["csv"])))
    places, most = setup["labware"], float(setup["dest_max_ul"])
    plan = make_plan({**setup, "transfers": [{**r, "source": places[r["source"]], "dest": places[r["dest"]]} for r in rows]}, config)
    low, high = limits(plan)
    for t in plan.transfers:
        if not low <= t.volume_ul <= high:
            raise EvoError(f"{t.volume_ul:g} uL is outside {low:g} to {high:g} uL for one tip, and this method does not split.")
    for side, text in ((lambda t: (t.source, t.source_pos), "drawn from"), (lambda t: (t.dest, t.dest_pos), "filled")):
        for (label, pos), n in Counter(map(side, plan.transfers)).items():
            if n > 1:
                raise EvoError(f"{label} {well_name(pos, plan.kind(label))} is {text} {n} times.")
    if not detects(config.database, plan.liquid_class):
        raise EvoError(f"{plan.liquid_class} does not look for the liquid level when it aspirates, and the request needs that.")
    over = [t for t in plan.transfers if t.volume_ul > most]
    if over:
        raise EvoError(f"{over[0].volume_ul:g} uL does not fit a destination well of {most:g} uL.")
    return plan


def detects(database: Path, liquid_class: str, tip: str = "DiTi") -> bool:
    """Whether every range of the liquid class finds the liquid level before it aspirates."""
    for file in ("CustomLCs.XML", "DefaultLCs.XML"):
        text = (database / file).read_bytes().decode("utf-8-sig", "replace") if (database / file).is_file() else ""
        found = re.search(rf'<LiquidClass name="{re.escape(liquid_class)}".*?</LiquidClass>', text, re.S)
        if found:
            aspirates = re.findall(rf'<SubClass tipType="{tip}".*?<Aspirate>(.*?)</Aspirate>', found[0], re.S)
            return bool(aspirates) and all('<LLD detect="True"' in a for a in aspirates)
    return False


def trips(plan: Plan) -> list[list[Transfer]]:
    """Runs of picks whose destination wells follow each other down one column."""
    out: list[list[Transfer]] = []
    for t in plan.transfers:
        last = out[-1] if out else []
        rows = plan.kind(t.dest).rows
        if last and len(last) < plan.channels and last[0].dest == t.dest and t.dest_pos == last[-1].dest_pos + 1 \
                and (t.dest_pos - 1) // rows == (last[0].dest_pos - 1) // rows:
            last.append(t)
        else:
            out.append([t])
    return out


def steps(plan: Plan) -> list[str]:
    waste, n = plan.placed[plan.waste], 0
    out = [f'Comment("{re.sub(r"[^A-Za-z0-9 ._-]", " ", plan.name)[:60]}");', 'Comment("SETTINGS. The uL of each pick");']
    for k, t in enumerate(plan.transfers, 1):
        names = [f"{x} {well_name(p, plan.kind(x))}" for x, p in ((t.source, t.source_pos), (t.dest, t.dest_pos))]
        out += [f'Comment("Pick {k} is {names[0]} to {names[1]}");', set_var(f"volPick{k}", f"{t.volume_ul:g}")]
    for trip in trips(plan):
        mask, names = (1 << len(trip)) - 1, [f"volPick{n + k}" for k in range(1, len(trip) + 1)]
        place, kind = plan.placed[trip[0].dest], plan.kind(trip[0].dest)
        volumes = ",".join([f'"{v}"' for v in names] + ["0"] * (12 - len(names)))
        out += [f'Comment("A new tip for each of {len(trip)} picks");',
                f'GetDITI2({mask},"{plan.tip_type}",0,0,{AIR_GAP},{AIR_SPEED});',
                *(_one(plan, "Aspirate", c, t.source, t.source_pos, names[c]) for c, t in enumerate(trip)),
                f'Comment("All {len(trip)} tips dispense together");',
                f'Dispense({mask},"{plan.liquid_class}",{volumes},{place.grid},{place.site},1,"{selection(kind, [t.dest_pos for t in trip])}",0,0);',
                f"DropDITI({mask},{waste.grid},{waste.site},{AIR_GAP},{AIR_SPEED},0);"]
        n += len(trip)
    return out + [export_step(out, plan)]


def check(plan: Plan, lines: list[str]) -> dict:
    """Our own reading of the steps, before anything is saved."""
    flat, stopped = replay(lines, plan, {}, {})
    report = run_checks(plan, *read_steps_back(flat, plan))
    shared = one_source_each(step_moves(flat, plan))
    if report["problems"] or stopped or shared:
        raise EvoError("Not written: " + " ".join([c["detail"] for c in report["checks"] if c["status"] == "problem"] + shared))
    report["steps"] = Counter(x.partition("(")[0] for x in flat)
    return report


def from_log(path, plan: Plan) -> dict:
    """Every transfer as EVOware logged it: tip, wells and volumes, and how many steps made them."""
    places = {(p.grid, p.site + 1): p.label for p in plan.placed.values()}
    lines, held, rows, count, step = path.read_text(encoding="cp1252").splitlines(), {}, [], Counter(), ""
    for n, line in enumerate(lines):
        if m := re.search(r"Line +\d+ : (.+?)\s*$", line):
            step = m[1]
            count[step] += step in ("Aspirate", "Dispense", "Mix")
        if step == "Aspirate" and re.search(r"> C5,MDT\d", line):       # the arm's "move, detect liquid, submerge, track"
            count["level detection"] += 1
        m = MOVE.search(line)
        amount = AMOUNT.match(lines[n + 1]) if m and n + 1 < len(lines) else None
        if not amount:
            continue
        label = places[int(m[6]), int(m[7])]
        well = f"{label} {well_name((int(m[3]) - 1) * plan.kind(label).rows + int(m[4]), plan.kind(label))}"
        count[m[2] + " by one tip"] += 1
        if m[2] == "aspirate":
            held[int(m[1])] = (well, float(amount[1]))
        else:
            rows.append({"tip": int(m[1]), "source": held[int(m[1])][0], "aspirated_ul": held[int(m[1])][1],
                         "dest": well, "dispensed_ul": float(amount[1])})
    run = read_run(path, plan)
    return {"rows": rows, "count": {k: v for k, v in count.items() if v}, "script": run["script"],
            "differences": compare(plan, run) + ([] if run["finished"] else ["the log has no end of script"])}
