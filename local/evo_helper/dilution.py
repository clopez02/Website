"""The dilution math, as plain Set Variable steps at the top of a script (Cyrus).

A scientist changes the settings and nothing else. One step when the sample is big enough
to pipette, otherwise two: 1 in baseDF in a middle plate, and the rest in the read plate.

    volSample    = volTotalUV / dilutionFactor              volBuffer    = volTotalUV - volSample
    volSampleInt = volTotalUV / baseDF                      volBufferInt = volTotalUV - volSampleInt
    volSampleR   = volTotalUV / (dilutionFactor / baseDF)   volBufferR   = volTotalUV - volSampleR

1 in 200 in 200 uL is 5 + 195, then 40 + 160: 40 x 5 = 200. In one step, volSampleR is volSample.
"""
from __future__ import annotations

from .method import Question, ask, set_var
from .worktable import EvoError

TOTAL_UL = {96: 200, 384: 100}          # Cyrus's defaults for plate reading
BASE_DF, MIN_UL = 40, 2


def volumes(factor: float, total: float, base: float = BASE_DF, low: float = MIN_UL) -> dict:
    """The same math, for the checks."""
    if not (factor > 1 and total > 0 and base > 1):
        raise EvoError("The dilution factor and baseDF must be more than 1, and the total more than 0.")
    steps = 2 if total / factor < low else 1
    sample, middle = total / (factor / base) if steps == 2 else total / factor, total / base
    if sample < low:
        raise EvoError(f"A factor of {factor:g} needs {sample:.2f} uL of sample in its last step. The smallest is {low:g} uL, "
                       f"so with baseDF {base:g} the highest factor is {total * base / low:g}.")
    if total - sample < low:
        raise EvoError(f"A factor of {factor:g} with baseDF {base:g} leaves no room for buffer in its last step.")
    if steps == 2 and middle < low:
        raise EvoError(f"A baseDF of {base:g} needs {middle:.2f} uL of sample in the first step. The smallest is {low:g} uL.")
    return {"nSteps": steps, "volSampleInt": middle, "volBufferInt": total - middle, "volSampleR": sample, "volBufferR": total - sample}


def stop_if(left: str, sign: str, right: str, why: str) -> list[str]:
    return [f'IfThen("{left}",{dict(((">", 2), ("<", 3)))[sign]},"{right}");', f'Comment("Stopped: {why}");', "EndScript(3);", "Else();", "EndIf();"]


def settings(factor: Question, others: list[Question], form: int, total: float, base: float, low: float, high: float) -> list[str]:
    """What a scientist may change. Everything after this follows from it."""
    totals = {**TOTAL_UL, form: total}
    return ['Comment("SETTINGS. Change these, and every volume below follows. The first ones are asked when the script starts");',
            ask(factor), *map(ask, others),
            *(set_var(f"volTotal{k}", f"{v:g}") for k, v in totals.items()), set_var("volTotalUV", f"volTotal{form}"),
            set_var("baseDF", f"{base:g}"), set_var("volMin", f"{low:g}"), set_var("volMax", f"{high:g}")]


def math_steps() -> list[str]:
    return ['Comment("MATH. Sample = total / dilution factor, buffer = total - sample");',
            set_var("volSample", "volTotalUV/dilutionFactor"), set_var("volBuffer", "volTotalUV-volSample"),
            'Comment("Middle plate, for two steps: 1 in baseDF");',
            set_var("volSampleInt", "volTotalUV/baseDF"), set_var("volBufferInt", "volTotalUV-volSampleInt"),
            'Comment("Read plate: in one step when the sample is at least volMin, otherwise the rest of the factor from the middle plate");',
            'IfThen("volSample",3,"volMin");', set_var("nSteps", 2), set_var("volSampleR", "volTotalUV/(dilutionFactor/baseDF)"),
            "Else();", set_var("nSteps", 1), set_var("volSampleR", "volSample"), "EndIf();",
            set_var("volBufferR", "volTotalUV-volSampleR"), set_var("volMix", "volTotalUV/2"),
            'Comment("Stop here if a setting asks for something these tips cannot do");',
            *stop_if("volSampleR", "<", "volMin", "the dilution factor is too high for this baseDF"),
            *stop_if("volBufferR", "<", "volMin", "no room for buffer. Raise the dilution factor or lower baseDF"),
            'IfThen("nSteps",0,"2");', *stop_if("volSampleInt", "<", "volMin", "baseDF is too high for this total"), "Else();", "EndIf();"]
