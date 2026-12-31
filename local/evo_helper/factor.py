"""Dilute samples by a factor with 8 channels, up to three 96 well plates.

The math is in dilution.py, and sits in plain steps at the top of the script. The VBScript
only does what those steps cannot: count whole columns, and leave out rows without a sample.

Samples up to 50 uL go with a small tip, larger ones with the plan's own tip. Buffer goes
with the plan's own tip, in two equal loads when one tip does not hold it.

A sample can go to more than one read plate. The tip takes the sample for each of them before
it touches any liquid but the source, and mixes them all after that, so more reads take no
more tips.
"""
from __future__ import annotations

from math import floor
from pathlib import Path

from .csvscript import limits
from .dilution import (BASE_DF, MAX_READS, MIN_UL, TOTAL_UL, each_read, math_steps, read_plates, reads_question, reads_steps, settings,
                       stop_if, volumes)
from .method import Part, Question, guarded, move, set_var, tips_off, tips_on
from .plan import Plan, Transfer
from .worktable import EvoError

FACTOR_VBS = Path(__file__).with_name("factor_volumes.vbs")
MIXES = 3
SAMPLE_TIP = {"type": "DiTi 50ul CL Filter LiHa", "liquid_class": "Water free dispense DiTi 50 filter"}


def _cents(value: float) -> float:
    return floor(value * 100 + 0.5) / 100


def tips_needed(steps: int, big: bool, samples: list[int]) -> tuple[int, int]:
    """Small tips, then the plan's own. `big`: the read plate's samples need the plan's own tip."""
    columns = [(n + 7) // 8 for n in samples if n]
    return sum(8 * c * (steps - big) for c in columns), sum(8 * steps + 8 * c * big for c in columns)


def _reset() -> list[str]:
    return [set_var("column", 0), set_var("nCols", 1), *(set_var(f"{k}{r}", 0) for k in "sdm" for r in range(1, 9))]


def _drop_first(steps: list[str], drop: str) -> list[str]:
    """For a check made with tips on: drop them before the script stops itself."""
    return [y for x in steps for y in ([drop, x] if x.startswith("EndScript") else [x])]


def _leg(plan: Plan, buffer: str, source: str, dest: str, vbs: Path, name: str, why: str, step: str, each=None) -> list[str]:
    """`step` is Int for the middle plate, R for the read plates, and `each` then repeats steps for every one of them."""
    each = each or (lambda block: block(dest))
    cells = {k: [f"{k}{r}" for r in range(1, 9)] for k in "sdm"}
    turn = [set_var("column", "column+1"), *guarded(vbs, why)]

    def samples(tool: Plan, loop: str) -> list[str]:
        return [set_var("column", 0), f'BeginLoop("nCols","{loop}");', *turn, tips_on(tool),
                *each(lambda to: [move(tool, "Aspirate", source, cells["s"], loop=loop), move(tool, "Dispense", to, cells["s"], loop=loop)]),
                *each(lambda to: [move(tool, "Mix", to, cells["m"], loop=loop, extra=f"{MIXES},")]), tips_off(plan), "EndLoop();"]
    small = samples(plan.second, f"{name}s")
    if step == "R":
        small = ['IfThen("volSampleR",2,"smallTipMax");', 'Comment("Too much for a small tip");', *samples(plan, f"{name}g"), "Else();", *small, "EndIf();"]
    return [set_var("volSampleNow", f"volSample{step}"), set_var("loads", 1),
            f'IfThen("volBuffer{step}",2,"volMax");', set_var("loads", 2), "Else();", "EndIf();", set_var("volBufferNow", f"volBuffer{step}/loads"),
            f'Comment("Buffer, with one set of tips: {buffer} to {dest}");', set_var("column", 0), tips_on(plan),
            f'BeginLoop("nCols","{name}d");', *_drop_first(turn, tips_off(plan)),
            f'BeginLoop("loads","{name}l");', *each(lambda to: [move(plan, "Aspirate", buffer, cells["d"], loop=f"{name}d"),
                                                          move(plan, "Dispense", to, cells["d"], loop=f"{name}d")]), "EndLoop();", "EndLoop();", tips_off(plan),
            f'Comment("Samples, with new tips for each column, then mix: {source} to {dest}");', *small]


def dilute_samples(plan: Plan, p: dict, folder: Path) -> Part:
    small = plan.second
    (small_low, small_high), (big_low, big_high) = limits(small), limits(plan)
    plates, buffer = p["plates"], p["diluent"]
    ask = {"default": 10, "low": 10, "high": 1600, **(p["factor"] if isinstance(p["factor"], dict) else {"default": p["factor"]})}
    total, base, low = float(p.get("final_ul", TOTAL_UL[96])), float(p.get("base_df", BASE_DF)), float(p.get("min_sample_ul", MIN_UL))
    f, f_low, f_high = (float(ask[k]) for k in ("default", "low", "high"))
    if not f_low <= f <= f_high:
        raise EvoError(f"The dilution factor {f:g} is outside its own limits, {f_low:g} to {f_high:g}.")
    if low < small_low:
        raise EvoError(f"The small tip does {small_low:g} uL or more.")
    # The last step's sample only falls as the factor rises, so the ends of each stretch are enough.
    one = total / low
    for end in sorted({f_low, f, f_high} | ({one, one * 1.0001} if f_low <= one < f_high else set())):
        v = volumes(end, total, base, low)
        used = ["R"] if v["nSteps"] == 1 else ["R", "Int"]
        if v["volSampleR"] > big_high or (v["nSteps"] == 2 and v["volSampleInt"] > small_high):
            raise EvoError(f"A factor of {end:g} needs more sample than a tip holds.")
        for x in used:
            if not big_low <= v[f"volBuffer{x}"] <= 2 * big_high:
                raise EvoError(f"A factor of {end:g} needs {v[f'volBuffer{x}']:g} uL of buffer. The buffer tip does {big_low:g} uL to 2 x {big_high:g} uL.")
    pool = list(p.get("read_plates") or [x["dest"] for x in plates])
    high, reads = min(MAX_READS, len(pool)), int(p.get("reads", 1))
    if not 1 <= reads <= high:
        raise EvoError(f"This deck has {len(pool)} read plates, so each sample plate can fill 1 to {high}.")
    v = volumes(f, total, base, low, reads)
    steps, big, mix = v["nSteps"], v["volSampleR"] > small_high, _cents(min(total / 2, small_high))
    samples = [int(x.get("samples", 96)) for x in plates]
    if any(not 0 <= n <= 96 for n in samples) or not any(samples):
        raise EvoError("Samples per plate must be 0 to 96, and at least one plate needs samples.")
    last = max(n for n, count in enumerate(samples, 1) if count)
    if last * reads > len(pool):
        raise EvoError(f"Sample plate {last} with {reads} read plates each needs {last * reads} read plates, and the worktable has {len(pool)}.")
    need = tips_needed(steps, big, samples)
    for tool, n in zip((small, plan), need):
        if n > tool.tips_there():
            raise EvoError(f"This needs {n} tips of {tool.tip_type}, and the worktable holds {tool.tips_there()}.")
    vbs = folder / FACTOR_VBS.name
    why = "a sample count was refused, or there are not enough tips"
    out = [*math_steps(),
           *stop_if("volSampleR", ">", "volMax", "the read plate needs more sample than a tip holds"),
           *stop_if("volBufferR", ">", "volMax*2", "the read plate needs more buffer than two loads"),
           *stop_if("volBufferR", "<", "bufferMin", "the read plate needs less buffer than the tip can do"),
           'IfThen("nSteps",0,"2");', *stop_if("volSampleInt", ">", "smallTipMax", "baseDF is too low for a small tip"),
           *stop_if("volBufferInt", ">", "volMax*2", "the middle plate needs more buffer than two loads"), "Else();", "EndIf();",
           'IfThen("volMix",2,"smallTipMax");', set_var("volMix", "smallTipMax"), "Else();", "EndIf();",
           'Comment("Worked out as it goes: one column at a time");',
           *(set_var(x, 0) for x in ("nSamples", "volSampleNow", "volBufferNow", "csvOk")), set_var("loads", 1), *_reset(),
           'Comment("Check the sample counts and the tips before a tip is picked up");', set_var("column", -1), *guarded(vbs, why)]
    out += reads_steps(high)
    for n in range(1, len(plates) + 1):
        if n * high > len(pool):
            out += [f'IfThen("samplesP{n}",2,"0");', *stop_if(f"nReads*{n}", ">", "readPlates", f"not enough read plates for sample plate {n}"),
                    "Else();", "EndIf();"]
    transfers, mixes, fills = [], [], {}
    for n, (x, count) in enumerate(zip(plates, samples), 1):
        a, b, c = x["source"], x["middle"], "its read plates"
        each = lambda block, n=n: each_read(n, pool, high, block)
        out += [f'IfThen("samplesP{n}",2,"0");', f'Comment("Plate {n}: {a} to {c}");', set_var("nSamples", f"samplesP{n}"),
                *_reset(), *guarded(vbs, why), 'IfThen("nSteps",0,"2");',
                f'Comment("Two steps, by way of {b}");',
                *_leg(plan, buffer, a, b, vbs, f"p{n}a", why, "Int"), *_leg(plan, buffer, b, c, vbs, f"p{n}b", why, "R", each), "Else();",
                'Comment("One step");', *_leg(plan, buffer, a, c, vbs, f"p{n}c", why, "R", each), "EndIf();",
                "Else();", f'Comment("Plate {n} skipped: 0 samples");', "EndIf();"]
        got = read_plates(n, reads, pool) if count else []
        if got:
            fills[a] = got
        for source, dest, step in ([(a, c, "R") for c in got] if steps == 1 else [(a, b, "Int"), *((b, c, "R") for c in got)]) if count else []:
            wells, give, fill = range(1, count + 1), _cents(v[f"volSample{step}"]), v[f"volBuffer{step}"]
            loads = 2 if fill > big_high else 1
            transfers += [Transfer(buffer, 0, dest, w, _cents(fill / loads)) for _ in range(loads) for w in wells]
            transfers += [Transfer(source, w, dest, w, give, "" if step == "R" and big else small.liquid_class) for w in wells]
            mixes += [(dest, w, mix, MIXES) for w in wells]
    questions = [Question("dilutionFactor", f, "Dilution factor", f_low, f_high), reads_question(reads, high)]
    questions += [Question(f"samplesP{n}", s, f"Samples on P{n} (0 = skip)", 0, 96) for n, s in enumerate(samples, 1)]
    first = settings(questions[0], questions[1:], 96, total, base, low, big_high)
    fixed = first[1 + len(questions):] + [
        'Comment("The tips on this deck");', set_var("bufferMin", f"{big_low:g}"), set_var("smallTipMax", f"{small_high:g}"),
        set_var("smallTips", small.tips_there()), set_var("bigTips", plan.tips_there()), set_var("plateCount", len(plates)),
        set_var("readPlates", len(pool))]
    return Part("Dilute samples by a factor", questions, ['Comment("SETTINGS. Change these, and every volume below follows");', *fixed, *out],
                transfers, sum(need), mixes, fills)


def stand_in(values: dict) -> None:
    """What factor_volumes.vbs does, for `replay`."""
    values["csvOk"] = 0
    column = round(values["column"])
    if column < 0:
        counts = [values[f"samplesP{n}"] for n in range(1, round(values["plateCount"]) + 1)]
        if not any(counts) or any(n != int(n) or not 0 <= n <= 96 for n in counts):
            return
        need = tips_needed(round(values["nSteps"]), values["volSampleR"] > values["smallTipMax"], [int(n) for n in counts])
        if need[0] > values["smallTips"] or need[1] > values["bigTips"]:
            return
    else:
        total = round(values["nSamples"])
        if column == 0:
            values["nCols"] = (total + 7) // 8
        for r in range(1, 9):
            on = 1 if column and (column - 1) * 8 + r <= total else 0
            values.update({f"{k}{r}": on * _cents(values[v]) for k, v in (("s", "volSampleNow"), ("d", "volBufferNow"), ("m", "volMix"))})
    values["csvOk"] = 1
