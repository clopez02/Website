"""Dilute samples by a factor, with the factor and the samples per plate asked in one menu.

Every well ends at the same volume. Up to `one_step_max` that takes one step. Past it,
two equal steps through a second plate, so 1600x is 40x and then 40x.
"""
from __future__ import annotations

from math import floor, sqrt
from pathlib import Path

from .csvscript import limits
from .method import Part, Question, guarded, move, set_var, tips_off, tips_on
from .plan import Plan, Transfer
from .worktable import EvoError

FACTOR_VBS = Path(__file__).with_name("factor_volumes.vbs")
MIXES = 3


def _cents(value: float) -> float:
    return floor(value * 100 + 0.5) / 100


def volumes(factor: float, final: float, one_step_max: float, low: float, high: float) -> tuple[int, float, float, float]:
    """Steps, then sample, diluent and mix uL for each step."""
    steps = 1 if factor <= one_step_max else 2
    sample = _cents(final / (factor if steps == 1 else sqrt(factor)))
    diluent = _cents(final - sample)
    if not (factor > 1 and low <= sample <= high and low <= diluent <= high):
        raise EvoError(f"A factor of {factor:g} in {final:g} uL needs {sample:g} uL of sample and {diluent:g} uL of diluent. "
                       f"This tip and liquid class do {low:g} to {high:g} uL.")
    return steps, sample, diluent, min(_cents(final / 2), high)


def tips_needed(steps: int, samples: list[int]) -> int:
    return sum(steps * (8 + 8 * ((n + 7) // 8)) for n in samples if n)


def _reset() -> list[str]:
    return [set_var("column", 0), set_var("nCols", 1), *(set_var(f"{k}{r}", 0) for k in "sdm" for r in range(1, 9))]


def _leg(plan: Plan, diluent: str, source: str, dest: str, vbs: Path, name: str, why: str) -> list[str]:
    cells = {k: [f"{k}{r}" for r in range(1, 9)] for k in "sdm"}
    turn = [set_var("column", "column+1"), *guarded(vbs, why)]
    return [f'Comment("Diluent, with one set of tips: {diluent} to {dest}");', set_var("column", 0), tips_on(plan),
            f'BeginLoop("nCols","{name}d");', *turn,
            move(plan, "Aspirate", diluent, cells["d"], loop=f"{name}d"),
            move(plan, "Dispense", dest, cells["d"], loop=f"{name}d"), "EndLoop();", tips_off(plan),
            f'Comment("Samples, with new tips for each column, then mix: {source} to {dest}");', set_var("column", 0),
            f'BeginLoop("nCols","{name}s");', *turn, tips_on(plan),
            move(plan, "Aspirate", source, cells["s"], loop=f"{name}s"),
            move(plan, "Dispense", dest, cells["s"], loop=f"{name}s"),
            move(plan, "Mix", dest, cells["m"], loop=f"{name}s", extra=f"{MIXES},"), tips_off(plan), "EndLoop();"]


def dilute_samples(plan: Plan, p: dict, folder: Path) -> Part:
    low, high = limits(plan)
    plates, diluent = p["plates"], p["diluent"]
    ask = {"default": 10, "low": 10, "high": 1600, **(p["factor"] if isinstance(p["factor"], dict) else {"default": p["factor"]})}
    final, one = float(p.get("final_ul", 190)), float(p.get("one_step_max", 40))
    f, f_low, f_high = (float(ask[k]) for k in ("default", "low", "high"))
    if not f_low <= f <= f_high:
        raise EvoError(f"The dilution factor {f:g} is outside its own limits, {f_low:g} to {f_high:g}.")
    # The sample volume only falls as the factor of a step rises, so the ends of each stretch are enough.
    ends = {f_low, f, f_high} | ({one, one * 1.0001} if f_low <= one < f_high else set())
    for end in sorted(ends):
        volumes(end, final, one, low, high)
    steps, sample, dil, mix = volumes(f, final, one, low, high)
    samples = [int(x.get("samples", 96)) for x in plates]
    if any(not 0 <= n <= 96 for n in samples) or not any(samples):
        raise EvoError("Samples per plate must be 0 to 96, and at least one plate needs samples.")
    there = sum(x.type == plan.tip_type for x in plan.placed.values()) * plan.types[plan.tip_type].positions
    tips = tips_needed(steps, samples)
    if tips > there:
        raise EvoError(f"This needs {tips} tips, and the worktable holds {there}.")
    vbs = folder / FACTOR_VBS.name
    why = "an answer in the start-up menu was refused"
    out = [set_var("nSamples", 0), *(set_var(v, 0) for v in ("nSteps", "sampleUl", "diluentUl", "mixUl", "csvOk")), *_reset(),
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
            transfers += [Transfer(diluent, 0, dest, w, dil) for w in wells]
            transfers += [Transfer(source, w, dest, w, sample) for w in wells]
            mixes += [(dest, w, mix, MIXES) for w in wells]
    questions = [Question("dilFactor", f, "Dilution factor", f_low, f_high)]
    questions += [Question(f"samplesP{n}", s, f"Samples on P{n} (0 = skip)", 0, 96) for n, s in enumerate(samples, 1)]
    questions += [Question("finalUl", final), Question("oneStepMax", one), Question("minUl", low), Question("maxUl", high),
                  Question("tipsThere", there), Question("plateCount", len(plates))]
    return Part("Dilute samples by a factor", questions, out, transfers, tips, mixes)


def stand_in(values: dict) -> None:
    """What factor_volumes.vbs does, for `replay`."""
    values["csvOk"] = 0
    column = round(values["column"])
    if column < 0:
        counts = [values[f"samplesP{n}"] for n in range(1, round(values["plateCount"]) + 1)]
        try:
            steps, sample, dil, mix = volumes(values["dilFactor"], values["finalUl"], values["oneStepMax"],
                                              values["minUl"], values["maxUl"])
        except EvoError:
            return
        if (not any(counts) or any(n != int(n) or not 0 <= n <= 96 for n in counts)
                or tips_needed(steps, [int(n) for n in counts]) > values["tipsThere"]):
            return
        values.update(nSteps=steps, sampleUl=sample, diluentUl=dil, mixUl=mix)
    else:
        total = round(values["nSamples"])
        if column == 0:
            values["nCols"] = (total + 7) // 8
        for r in range(1, 9):
            on = 1 if column and (column - 1) * 8 + r <= total else 0
            values.update({f"{k}{r}": on * values[v] for k, v in (("s", "sampleUl"), ("d", "diluentUl"), ("m", "mixUl"))})
    values["csvOk"] = 1
