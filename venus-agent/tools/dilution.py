"""The dilution math, the same on every platform (Cyrus).

A scientist changes the settings at the top of the method and nothing else.
One step when the sample is big enough to pipette, otherwise two: 1 in baseDF
into a middle plate, and the rest of the factor into the read plate.

    volSample    = volTotalUV / dilutionFactor              volBuffer    = volTotalUV - volSample
    volSampleInt = volTotalUV / baseDF                      volBufferInt = volTotalUV - volSampleInt
    volSampleR   = volTotalUV / (dilutionFactor / baseDF)   volBufferR   = volTotalUV - volSampleR

1 in 200 in 200 uL is 5 + 195, then 40 + 160: 40 x 5 = 200. In one step,
volSampleR is volSample.

Same names and same numbers as the EVO agent's ``local/evo_helper/dilution.py``,
so a method reads the same whichever platform writes it.
"""
from __future__ import annotations

TOTAL_UL = {96: 200, 384: 100}      # Cyrus's defaults for plate reading
BASE_DF, MIN_UL = 40, 2


class DilutionError(ValueError):
    """A setting asks for something these tips cannot do."""


def volumes(factor: float, total: float, base: float = BASE_DF, low: float = MIN_UL) -> dict:
    """The volumes a given factor needs, and how many steps it takes."""
    if not (factor > 1 and total > 0 and base > 1):
        raise DilutionError("The dilution factor and baseDF must be more than 1, and the total more than 0.")
    steps = 2 if total / factor < low else 1
    middle = total / base
    sample = total / (factor / base) if steps == 2 else total / factor
    if sample < low:
        raise DilutionError(
            f"A factor of {factor:g} needs {sample:.2f} uL of sample in its last step. The smallest is "
            f"{low:g} uL, so with baseDF {base:g} the highest factor is {total * base / low:g}.")
    if total - sample < low:
        raise DilutionError(f"A factor of {factor:g} with baseDF {base:g} leaves no room for buffer.")
    if steps == 2 and middle < low:
        raise DilutionError(f"A baseDF of {base:g} needs {middle:.2f} uL of sample in the first step.")
    return {"nSteps": steps, "volSampleInt": middle, "volBufferInt": total - middle,
            "volSampleR": sample, "volBufferR": total - sample}


def settings_hsl(wells: int = 96, base: float = BASE_DF, low: float = MIN_UL) -> list[str]:
    """The settings block: the only lines a scientist should ever change."""
    return [
        "// SETTINGS. Change these, and every volume below follows.",
        f"volTotal96 = {TOTAL_UL[96]};",
        f"volTotal384 = {TOTAL_UL[384]};",
        f"volTotalUV = volTotal{wells};",
        f"baseDF = {base:g};",
        f"volMin = {low:g};",
    ]


def math_hsl() -> list[str]:
    """The math, in the same order and with the same names as on the EVO."""
    return [
        "// MATH. Sample = total / dilution factor, buffer = total - sample.",
        "volSample = volTotalUV / dilutionFactor;",
        "volBuffer = volTotalUV - volSample;",
        "// Middle plate, for two steps: 1 in baseDF.",
        "volSampleInt = volTotalUV / baseDF;",
        "volBufferInt = volTotalUV - volSampleInt;",
        "// Read plate: one step while the sample is at least volMin, otherwise",
        "// the rest of the factor out of the middle plate.",
        "if (volSample < volMin)",
        "{",
        "nSteps = 2;",
        "volSampleR = volTotalUV / (dilutionFactor / baseDF);",
        "}",
        "else",
        "{",
        "nSteps = 1;",
        "volSampleR = volSample;",
        "}",
        "volBufferR = volTotalUV - volSampleR;",
    ]


NAMES = ("dilutionFactor", "volTotal96", "volTotal384", "volTotalUV", "baseDF", "volMin",
         "nSteps", "volSample", "volBuffer", "volSampleInt", "volBufferInt", "volSampleR", "volBufferR")
