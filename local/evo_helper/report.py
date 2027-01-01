"""What goes back with a script: a readable print of it, and EVOware's own reports of a run.

The reports come from an Export Data step at the end of the script. EVOware writes one
comma-separated file for each labware, named by its label, with a line for every move.
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

from .plan import Plan
from .script import read_selection
from .worktable import EvoError, well_name

TEXT_FORMAT = 32                  # help, Appendix A: 1 lotus, 2 dbase, 4 excel, 8 paradox, 16 quattro, 32 text
COMPARE = {"0": "=", "1": "is not", "2": ">", "3": "<"}


def labware_in(steps: list[str], plan: Plan) -> list[str]:
    """Every labware the steps can touch, whether or not today's answers reach it."""
    at = {(p.grid, p.site): p.label for p in plan.placed.values()}
    found = (re.findall(r'"[^"]*"|[^,]+', s) for s in steps if s.startswith(("Aspirate(", "Dispense(", "Mix(")))
    return list(dict.fromkeys(at[int(a[14]), int(a[15])] for a in found))


def export_step(steps: list[str], plan: Plan) -> str:
    """Reports for the labware in the script. Moves already reported are not reported again."""
    used = [plan.placed[x] for x in labware_in(steps, plan)]
    places = "".join(f",{p.grid},{p.site}" for p in used)
    return f"Export(0,{TEXT_FORMAT},1,0,{len(used)}{places},1);"


def _cells(volumes: list[str]) -> str:
    if len(set(volumes)) == 1:
        return volumes[0]
    return f"{volumes[0]} to {volumes[-1]}" if re.fullmatch(r"[a-z]+1", volumes[0]) else ", ".join(volumes)


def in_words(steps: list[str], plan: Plan) -> list[str]:
    """The script as a person would read it, one line for each step."""
    out, depth = [], 0
    for step in steps:
        name, _, rest = step.partition("(")
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest.removesuffix(");"))]
        if name in ("EndLoop", "EndIf", "Else"):
            depth -= 1
        if name == "Variable":
            words = f"Ask at the start: {a[3]} (now {a[1]}, allowed {float(a[5]):g} to {float(a[6]):g})" if a[2] == "1" \
                else f"Set {a[0]} = {a[1]}"
        elif name in ("Aspirate", "Dispense", "Mix"):
            label = next(p.label for p in plan.placed.values() if (p.grid, p.site) == (int(a[14]), int(a[15])))
            kind, looped = plan.kind(label), a[19 if name == "Mix" else 18] == "1"
            wells = read_selection(a[17], kind)
            where = "" if kind.is_trough else f" {well_name(wells[0], kind)} to {well_name(wells[-1], kind)}" if len(wells) > 1 \
                else f" {well_name(wells[0], kind)}"
            words = f"{name} {_cells(a[2:10])} uL {'from' if name == 'Aspirate' else 'in' if name == 'Mix' else 'to'} {label}{where}"
            words += (f", {a[18]} times" if name == "Mix" else "") + (", one column further each turn" if looped else "")
        else:
            words = {"Comment": lambda: f"-- {a[0]}", "BeginLoop": lambda: f"Repeat {a[0]} times:",
                     "EndLoop": lambda: "End of repeat", "IfThen": lambda: f"If {a[0]} {COMPARE.get(a[1], a[1])} {a[2]}:",
                     "Else": lambda: "Otherwise:", "EndIf": lambda: "End of if",
                     "GetDITI2": lambda: f"Pick up tips: {a[1]}", "DropDITI": lambda: "Drop tips in the waste",
                     "Execute_VBscript": lambda: f"{'Make up the readings' if Path(a[0]).name == 'mock_read.vbs' else 'Work out the volumes'}: {Path(a[0]).name}",
                     "Subroutine": lambda: f"Run {Path(a[0]).name}", "EndScript": lambda: "Stop the script",
                     "Export": lambda: "Export a report of every move, one file for each labware"}.get(name, lambda: step)()
        out.append("   " * depth + words)
        if name in ("BeginLoop", "IfThen", "Else"):
            depth += 1
    return out


def printout(name: str, path: Path, plan: Plan, steps: list[str]) -> str:
    used = labware_in(steps, plan) or dict.fromkeys(x for t in plan.transfers for x in (t.source, t.dest))
    deck = [f"  {x:22}{plan.placed[x].type:28}grid {plan.placed[x].grid}, site {plan.placed[x].site + 1}" for x in used]
    return "\n".join([name, "=" * len(name), "", f"Script:        {path}", f"Worktable:     {plan.worktable.name}",
                      *(f"Tip:           {p.tip_type}, with {p.liquid_class}" for p in plan.tools.values()),
                      f"Channels:      {plan.channels}", "",
                      "Labware used", *deck, "", "Steps",
                      *(f"{n:4}  {x}" for n, x in enumerate(in_words(steps, plan), 1)), ""])


def read_export(path: Path) -> dict:
    """One labware report. Volumes are + for a dispense and - for an aspirate."""
    lines = path.read_text(encoding="cp1252", errors="replace").splitlines()
    rows = list(csv.reader(lines[:1] + lines[2:]))       # line 2 is about the labware, with a stamp of any four bytes in it
    if len(lines) < 2 or rows[0][:1] != ["Position"]:
        raise EvoError(f"{path.name} is not an EVOware labware report.")
    head = rows[0]
    moves = [dict(zip(head, r)) for r in rows[1:] if r and r[0]]
    return {"labware": path.stem, "file": str(path), "moves": [
        {"position": int(float(m["Position"])), "volume_ul": float(m["Volume"]), "from": m["SRCRackID"],
         "from_position": int(float(m["SRCPos"] or 0)), "tip": m["TipNumber"], "error": m["Error"], "time": m["Time"]}
        for m in moves]}


def compare_exports(plan: Plan, reports: list[dict]) -> list[str]:
    """EVOware's reports of what each plate received, held against the plan."""
    want = Counter((t.source, t.dest, t.dest_pos, round(t.volume_ul, 2)) for t in plan.transfers)
    got = Counter((m["from"], r["labware"], m["position"], round(m["volume_ul"], 2)) for r in reports for m in r["moves"] if m["volume_ul"] > 0)
    return [f"not in the reports: {k}" for k in (want - got).elements()] + \
           [f"only in the reports: {k}" for k in (got - want).elements()]
