"""Dilute samples by a factor, with the factor and the samples per plate asked in one menu.

Every well ends at the same total. Up to `one_step_max` that takes one step. Past it,
two equal steps through a second plate, so 1600x is 40x and then 40x.

Cyrus's defaults for plate reading: 200 uL in a 96 well plate (1 in 100 is 2 uL and
198 uL) and 100 uL in a 384. Both are base settings near the top of the script.
Samples go with a small tip. Diluent goes with the plan's own tip, in equal loads.
"""
from __future__ import annotations

from math import ceil, floor, sqrt
from pathlib import Path

from .csvscript import limits
from .method import Part, Question, guarded, move, set_var, tips_off, tips_on
from .plan import Plan, Transfer
from .worktable import EvoError

FACTOR_VBS = Path(__file__).with_name("factor_volumes.vbs")
MIXES = 3
TOTAL_UL = {96: 200, 384: 100}
SAMPLE_TIP = {"type": "DiTi 50ul CL Filter LiHa", "liquid_class": "Water free dispense DiTi 50 filter"}


def _cents(value: float) -> float:
    return floor(value * 100 + 0.5) / 100


def volumes(factor: float, final: float, one_step_max: float, sample_range: tuple, diluent_range: tuple) -> dict:
    """Steps, and what each step needs. `diluentUl` is one load, given `loads` times."""
    steps = 1 if factor <= one_step_max else 2
    sample = _cents(final / (factor if steps == 1 else sqrt(factor))) if factor > 1 else 0
    diluent = _cents(final - sample)
    (s_low, s_high), (d_low, d_high) = sample_range, diluent_range
    loads = max(1, ceil(diluent / d_high))
    each = _cents(diluent / loads)
    if not (factor > 1 and s_low <= sample <= s_high and d_low <= each):
        raise EvoError(f"A factor of {factor:g} in {final:g} uL needs {sample:g} uL of sample and {diluent:g} uL of diluent. "
                       f"The sample tip does {s_low:g} to {s_high:g} uL, and the diluent tip {d_low:g} uL or more.")
    return {"nSteps": steps, "sampleUl": sample, "diluentUl": each, "loads": loads, "mixUl": min(_cents(final / 2), s_high)}


def tips_needed(steps: int, samples: list[int]) -> tuple[int, int]:
    """Sample tips, then diluent tips."""
    return sum(steps * 8 * ((n + 7) // 8) for n in samples), sum(steps * 8 for n in samples if n)


def _reset() -> list[str]:
    return [set_var("column", 0), set_var("nCols", 1), *(set_var(f"{k}{r}", 0) for k in "sdm" for r in range(1, 9))]


def _leg(plan: Plan, diluent: str, source: str, dest: str, vbs: Path, name: str, why: str) -> list[str]:
    cells = {k: [f"{k}{r}" for r in range(1, 9)] for k in "sdm"}
    turn = [set_var("column", "column+1"), *guarded(vbs, why)]
    return [f'Comment("Diluent, with one set of tips: {diluent} to {dest}");', set_var("column", 0), tips_on(plan),
            f'BeginLoop("nCols","{name}d");', *turn,
            f'BeginLoop("loads","{name}l");', move(plan, "Aspirate", diluent, cells["d"], loop=f"{name}d"),
            move(plan, "Dispense", dest, cells["d"], loop=f"{name}d"), "EndLoop();", "EndLoop();", tips_off(plan),
            f'Comment("Samples, with new tips for each column, then mix: {source} to {dest}");', set_var("column", 0),
            f'BeginLoop("nCols","{name}s");', *turn, tips_on(plan.second),
            move(plan.second, "Aspirate", source, cells["s"], loop=f"{name}s"),
            move(plan.second, "Dispense", dest, cells["s"], loop=f"{name}s"),
            move(plan.second, "Mix", dest, cells["m"], loop=f"{name}s", extra=f"{MIXES},"), tips_off(plan), "EndLoop();"]


def dilute_samples(plan: Plan, p: dict, folder: Path) -> Part:
    small = plan.second
    ranges = limits(small), limits(plan)
    plates, diluent = p["plates"], p["diluent"]
    ask = {"default": 10, "low": 10, "high": 1600, **(p["factor"] if isinstance(p["factor"], dict) else {"default": p["factor"]})}
    final, one = float(p.get("final_ul", TOTAL_UL[96])), float(p.get("one_step_max", 100))
    f, f_low, f_high = (float(ask[k]) for k in ("default", "low", "high"))
    if not f_low <= f <= f_high:
        raise EvoError(f"The dilution factor {f:g} is outside its own limits, {f_low:g} to {f_high:g}.")
    # The sample volume only falls as the factor of a step rises, so the ends of each stretch are enough.
    ends = {f_low, f, f_high} | ({one, one * 1.0001} if f_low <= one < f_high else set())
    for end in sorted(ends):
        volumes(end, final, one, *ranges)
    v = volumes(f, final, one, *ranges)
    steps, sample, mix = v["nSteps"], v["sampleUl"], v["mixUl"]
    samples = [int(x.get("samples", 96)) for x in plates]
    if any(not 0 <= n <= 96 for n in samples) or not any(samples):
        raise EvoError("Samples per plate must be 0 to 96, and at least one plate needs samples.")
    need = tips_needed(steps, samples)
    for tool, n in zip((small, plan), need):
        if n > tool.tips_there():
            raise EvoError(f"This needs {n} tips of {tool.tip_type}, and the worktable holds {tool.tips_there()}.")
    vbs = folder / FACTOR_VBS.name
    why = "an answer in the start-up menu was refused"
    out = ['Comment("Base settings: total uL in each well, by plate format");',
           set_var("total96Ul", f"{final:g}"), set_var("total384Ul", TOTAL_UL[384]), set_var("finalUl", "total96Ul"),
           'Comment("Worked out by the script");',
           set_var("nSamples", 0), set_var("loads", 1),
           *(set_var(x, 0) for x in ("nSteps", "sampleUl", "diluentUl", "mixUl", "csvOk")), *_reset(),
           'Comment("Check every answer before a tip is picked up");', set_var("column", -1), *guarded(vbs, why)]
    transfers, mixes = [], []
    for n, (x, count) in enumerate(zip(plates, samples), 1):
        a, b, c = x["source"], x["middle"], x["dest"]
        out += [f'IfThen("samplesP{n}",2,"0");', f'Comment("Plate {n}: {a} to {c}");', set_var("nSamples", f"samplesP{n}"),
                *_reset(), *guarded(vbs, why), 'IfThen("nSteps",0,"2");',
                f'Comment("Two equal steps, by way of {b}");',
                *_leg(plan, diluent, a, b, vbs, f"p{n}a", why), *_leg(plan, diluent, b, c, vbs, f"p{n}b", why), "Else();",
                'Comment("One step");', *_leg(plan, diluent, a, c, vbs, f"p{n}c", why), "EndIf();",
                "Else();", f'Comment("Plate {n} skipped: 0 samples");', "EndIf();"]
        for source, dest in ([(a, c)] if steps == 1 else [(a, b), (b, c)]) if count else []:
            wells = range(1, count + 1)
            transfers += [Transfer(diluent, 0, dest, w, v["diluentUl"]) for _ in range(v["loads"]) for w in wells]
            transfers += [Transfer(source, w, dest, w, sample, small.liquid_class) for w in wells]
            mixes += [(dest, w, mix, MIXES) for w in wells]
    questions = [Question("dilFactor", f, "Dilution factor", f_low, f_high)]
    questions += [Question(f"samplesP{n}", s, f"Samples on P{n} (0 = skip)", 0, 96) for n, s in enumerate(samples, 1)]
    questions += [Question("oneStepMax", one), Question("sampleMin", ranges[0][0]), Question("sampleMax", ranges[0][1]),
                  Question("diluentMin", ranges[1][0]), Question("diluentMax", ranges[1][1]),
                  Question("sampleTips", small.tips_there()), Question("diluentTips", plan.tips_there()), Question("plateCount", len(plates))]
    return Part("Dilute samples by a factor", questions, out, transfers, sum(need), mixes)


def stand_in(values: dict) -> None:
    """What factor_volumes.vbs does, for `replay`."""
    values["csvOk"] = 0
    column = round(values["column"])
    if column < 0:
        counts = [values[f"samplesP{n}"] for n in range(1, round(values["plateCount"]) + 1)]
        try:
            v = volumes(values["dilFactor"], values["finalUl"], values["oneStepMax"],
                        (values["sampleMin"], values["sampleMax"]), (values["diluentMin"], values["diluentMax"]))
        except EvoError:
            return
        if not any(counts) or any(n != int(n) or not 0 <= n <= 96 for n in counts):
            return
        need = tips_needed(v["nSteps"], [int(n) for n in counts])
        if need[0] > values["sampleTips"] or need[1] > values["diluentTips"]:
            return
        values.update(v)
    else:
        total = round(values["nSamples"])
        if column == 0:
            values["nCols"] = (total + 7) // 8
        for r in range(1, 9):
            on = 1 if column and (column - 1) * 8 + r <= total else 0
            values.update({f"{k}{r}": on * values[v] for k, v in (("s", "sampleUl"), ("d", "diluentUl"), ("m", "mixUl"))})
    values["csvOk"] = 1
