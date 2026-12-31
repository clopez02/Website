"""Volumes that one tip cannot hold, split into equal passes with the same tips.

A tip keeps going back while its source and destination wells stay the same, so a split
volume costs no extra tips. Rows with less to add get 0 uL once they are full.

The native script uses EVOware's own SAMPLE_CNT to leave tips out of a partly filled last
column. EVOware takes the tips in use off that count at every End Loop, the inner one too,
and ends the loop when nothing is left. So the count is set right before the pipetting steps and
switched off (-1) before each End Loop. The loops then end on their own numbers.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .csvscript import limits, read_csv
from .plan import Plan, Transfer
from .worktable import EvoError, well_name

SPLIT_VBS = Path(__file__).with_name("split_volumes.vbs")
COUNT = "SAMPLE_CNT"


def parts_of(volume: float, most: float) -> list[float]:
    """Equal parts, so none is too small to pipette. Any odd 0.01 uL goes in the first ones."""
    whole, cap = int(volume * 100 + 0.5), int(most * 100 + 0.5)
    count = -(-whole // cap)
    return [(whole // count + (n < whole % count)) / 100 for n in range(count)] if count else []


def most_per_transfer(plan: Plan, asked: object = None) -> float:
    low, high = limits(plan)
    most = float(asked or high)
    if not 2 * low <= most <= high:
        raise EvoError(f"max_transfer_ul must be {2 * low:g} to {high:g} uL for {plan.tip_type} and {plan.liquid_class}.")
    return most


def split_plan(plan: Plan, well_max: float, asked: object = None) -> Plan:
    """The plan with every volume that is too large for one transfer in equal parts."""
    most, filled = most_per_transfer(plan, asked), {}
    for t in plan.transfers:
        filled[t.dest, t.dest_pos] = filled.get((t.dest, t.dest_pos), 0) + t.volume_ul
    for (label, pos), total in filled.items():
        if total > well_max + 1e-6:
            raise EvoError(f"{label} {well_name(pos, plan.kind(label))} would get {total:g} uL, and well_max_ul is {well_max:g}.")
    return replace(plan, transfers=[replace(t, volume_ul=v) for t in plan.transfers
                                    for v in (parts_of(t.volume_ul, most) if t.volume_ul > most else [t.volume_ul])])


def split_fill(plan: Plan, p: dict, folder: Path, asked: bool = True):
    from .method import ROWS, Part, Question, guarded, move, set_var, tips_off, tips_on
    source, dest, path = p["source"], p["dest"], Path(p["csv"]).resolve()
    low, well_max, most = limits(plan)[0], float(p["well_max_ul"]), most_per_transfer(plan, p.get("max_transfer_ul"))
    samples, rows = read_csv(path, p.get("samples"), plan.kind(dest))
    volumes = {r["dest_well"]: r["volume_ul"] for r in rows}
    every = {r["dest_well"]: r["volume_ul"] for r in read_csv(path, None, plan.kind(dest))[1]}
    late = [w for w in every if w > samples]
    if late:
        raise EvoError(f"{well_name(late[0], plan.kind(dest))} has a volume but is past sample {samples}. Count dropouts too, with 0 uL.")
    for well, v in volumes.items():
        if not low <= v <= well_max:
            raise EvoError(f"{well_name(well, plan.kind(dest))}: {v:g} uL is outside {low:g} to {well_max:g} uL.")
    why, vbs, off = "the volume file was refused", folder / SPLIT_VBS.name, set_var(COUNT, -1)
    count, drop = set_var(COUNT, "nTips"), tips_off(plan)
    check = guarded(vbs, why)
    # A check made with tips on puts them in the waste before the script stops itself.
    inner = [y for x in check for y in ([count, drop, off, x] if x.startswith("EndScript") else [x])]
    steps = [
        off, *(set_var(x, v) for x, v in (("column", 0), ("passNo", 0), ("nCols", 1), ("nPasses", 1), ("nTips", 8), ("csvOk", 0))),
        *(set_var(v, 0) for v in ROWS),
        'Comment("Check the whole file before a tip is picked up");', *check,
        f'Comment("Add {source} to {dest}, one column at a time");',
        'BeginLoop("nCols","split");', set_var("column", "column+1"), set_var("passNo", 0), *check,
        'IfThen("nPasses",2,"0");',
        'Comment("SAMPLE_CNT is the number of tips. It is off (-1) at every End Loop, or EVOware ends the loop early");',
        count, tips_on(plan),
        'Comment("As many passes as the largest volume needs, with the same tips");',
        'BeginLoop("nPasses","passes");', set_var("passNo", "passNo+1"), *inner, count,
        move(plan, "Aspirate", source, ROWS, loop="split"), move(plan, "Dispense", dest, ROWS, loop="split"), off, "EndLoop();",
        count, drop, off, "Else();", 'Comment("Nothing to add in this column");', "EndIf();", "EndLoop();"]
    out, tips = [], 0
    for first in range(1, samples + 1, 8):
        wells = range(first, min(first + 8, samples + 1))
        cut = {w: parts_of(volumes.get(w, 0), most) for w in wells}
        out += [Transfer(source, 0 if plan.kind(source).is_trough else w, dest, w, cut[w][n])
                for n in range(max(map(len, cut.values()))) for w in wells if n < len(cut[w])]
        tips += len(wells) * any(cut.values())
    questions = [Question("csvPath", str(path)), Question("nSamples", samples, "Samples, dropouts too" if asked else "", 1, 96),
                 Question("volMaxTransfer", most), Question("volMaxWell", well_max), Question("minUl", low)]
    return Part(f"Add {source} to {dest}, over one transfer", questions, steps, out, tips)


def stand_in(values: dict, plate) -> None:
    """What split_volumes.vbs does, for `replay`."""
    values.update({f"v{r}": 0 for r in range(1, 9)}, csvOk=0)
    total, column, turn = round(values["nSamples"]), round(values["column"]), round(values["passNo"])
    try:
        rows = {r["dest_well"]: r["volume_ul"] for r in read_csv(Path(values["csvPath"]), total, plate)[1]}
        every = {r["dest_well"]: r["volume_ul"] for r in read_csv(Path(values["csvPath"]), None, plate)[1]}
    except EvoError:
        return
    if any(not values["minUl"] <= v <= values["volMaxWell"] for v in every.values()) or max(every, default=0) > total:
        return
    if column == 0:
        values["nCols"] = (total + 7) // 8
    else:
        wells = range(column * 8 - 7, min(column * 8, total) + 1)
        cut = [parts_of(rows.get(w, 0), values["volMaxTransfer"]) for w in wells]
        values.update(nTips=len(wells), nPasses=max(map(len, cut)))
        values.update({f"v{r}": x[turn - 1] for r, x in enumerate(cut, 1) if 1 <= turn <= len(x)})
    values["csvOk"] = 1
