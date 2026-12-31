"""Normalization volumes, the same maths on every platform.

A UV reading becomes a concentration, and a concentration becomes the sample
and buffer a well needs to come out at the target. Same shape as
`dilution.py`: a settings block a scientist changes, and nothing below it
written into a step.

    concentration = od * odToConc * dilutionFactor
    volSample     = concTarget * volTotalNorm / concentration
    volBuffer     = volTotalNorm - volSample

A well that cannot get there is reported, not forced: too concentrated and the
sample would be under `volMin`, too dilute and it would be more than the well
holds.
"""
from __future__ import annotations

OD_TO_CONC = 50.0        # ng/uL per A260 unit, double-stranded DNA
CONC_TARGET = 20.0       # ng/uL
TOTAL_NORM_UL = 100.0
MIN_UL = 2.0

OK, TOO_HIGH, TOO_LOW = "ok", "below the minimum", "too dilute"


def concentration(od: float, factor: float, od_to_conc: float = OD_TO_CONC) -> float:
    return od * od_to_conc * factor


def well(od: float, factor: float, target: float = CONC_TARGET,
         total: float = TOTAL_NORM_UL, low: float = MIN_UL,
         od_to_conc: float = OD_TO_CONC) -> dict:
    """What one well needs, and whether it can get there."""
    conc = concentration(od, factor, od_to_conc)
    if conc <= 0:
        return {"conc": 0.0, "volSample": 0.0, "volBuffer": 0.0, "status": TOO_LOW}
    sample = target * total / conc
    if sample < low:
        return {"conc": conc, "volSample": 0.0, "volBuffer": 0.0, "status": TOO_HIGH}
    if sample > total:
        return {"conc": conc, "volSample": 0.0, "volBuffer": 0.0, "status": TOO_LOW}
    return {"conc": conc, "volSample": sample, "volBuffer": total - sample, "status": OK}
