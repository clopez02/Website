"""Task 8: a UV plate from a dilution factor, as a method the editor can open.

The operator gives one number, the dilution factor. The method works out how
many serial dilutions that needs so no sample transfer falls below `volMin`,
and refuses a factor its settings cannot reach.

The maths is `tools/dilution.py`, the same block of names and numbers the EVO
agent uses: every stage but the last is a straight 1 in `baseDF`, and the last
one carries the rest, so the stages always multiply back to exactly what was
asked for. Nothing below is written into a step: change `volTotalUV`, `baseDF`
or `volMin` at the top and the stage count and every volume follow.

    stage 1 of 3   PlateRear   -> PlateFront    1 in baseDF
    stage 2 of 3   PlateFront  -> PlateRear2    1 in baseDF
    last stage     <whichever> -> PlateFront2   the rest of the factor

Buffer comes from the Trough, and goes into the well before the sample does.
"""
from __future__ import annotations

import json
import sys

import dilution
import hslgen
import hslnative
import venusrun

LIQUID = "HighVolume_Water_DispenseJet_Empty"
ALL_POSITIONS = {"3Optimizing channel use": "1"}
TIMEOUT = "5"
SAMPLES = 8                      # one column, the maths is what is on trial here
PLATES = ("PlateRear", "PlateFront", "PlateRear2", "PlateFront2")

# The factors the task asks for, and one that is out of range.
FACTORS = (10, 100, 101, 200, 1000, 50000, 200000)


def _seq(m: hslnative.NativeMethod, kind: str, sequence: str, volume: str | None = None):
    full = f"ML_STAR.{sequence}"
    values = {"1SequenceObject": full, "1SequenceName": full, **ALL_POSITIONS}
    if kind in ("Aspirate", "Dispense"):
        values["1LiquidName"] = LIQUID
    var = {"TipPickUp": "tipPickupSequence", "Aspirate": "aspirateSequence",
           "Dispense": "dispenseSequence", "TipEject": "tipEjectSequence"}[kind]
    return m.step(kind, values, {full: "SequenceObject"}, volume=volume,
                  sequences_by_var={var: full})


def transfer(m: hslnative.NativeMethod, source: str, target: str, volume: str) -> None:
    """One tip cycle: fresh tips, aspirate, dispense, and the tips in the waste."""
    for plate in (source, target):
        if plate in PLATES:
            m.set_position(plate, "1")
            m.set_count(plate, "samples")
        else:
            m.set_position(plate, "1")
    _seq(m, "TipPickUp", "Tips1000_1")
    _seq(m, "Aspirate", source, volume)
    _seq(m, "Dispense", target, volume)
    m.set_position("Waste", "1")
    _seq(m, "TipEject", "Waste")


def stage(m: hslnative.NativeMethod, source: str, target: str,
          sample: str, buffer: str) -> None:
    """Buffer into the well first, then the sample on top of it."""
    transfer(m, "Trough", target, buffer)
    transfer(m, source, target, sample)


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T08_Native", hslgen.LAYOUT)
    # Set by the WebAPI as inputs, so no step may assign them at the top.
    m.declare("automated")
    m.declare("dilutionFactor")
    with m.if_then("automated != 1"):
        m.variable("dilutionFactor", "40")
        m.custom_dialog("UV plate setup", [
            ("dilutionFactor", "Dilution factor", "40", "2"),
        ], timeout=TIMEOUT)

    # SETTINGS. Change these, and every volume below follows.
    m.variable("volTotalUV", f"{dilution.TOTAL_UL[96]}.0")
    m.variable("baseDF", f"{dilution.BASE_DF}.0")
    m.variable("volMin", f"{dilution.MIN_UL}.0")
    m.variable("samples", str(SAMPLES))
    # A factor typed as a whole number would make every division below an
    # integer division, which silently loses the fraction. One multiplication
    # by 1.0 keeps the rest of the maths in floating point.
    m.variable("dblFactor", "dilutionFactor * 1.0")
    m.variable("factorLimit", "volTotalUV / volMin * baseDF * baseDF")

    # STAGING. One stage while the sample is big enough to pipette, otherwise
    # two, otherwise three. Each `if` only fires when the one above it left a
    # sample below the floor.
    m.variable("nSteps", "1")
    m.variable("volSampleR", "volTotalUV / dblFactor")
    with m.if_then("volSampleR < volMin"):
        m.variable("nSteps", "2")
        m.variable("volSampleR", "volTotalUV / (dblFactor / baseDF)")
    with m.if_then("volSampleR < volMin"):
        m.variable("nSteps", "3")
        m.variable("volSampleR", "volTotalUV / (dblFactor / (baseDF * baseDF))")
    m.variable("volBufferR", "volTotalUV - volSampleR")
    m.variable("volSampleInt", "volTotalUV / baseDF")
    m.variable("volBufferInt", "volTotalUV - volSampleInt")

    # REFUSAL, before anything is initialized.
    m.variable("strErr", '""')
    with m.if_then("dblFactor <= 1.0"):
        m.variable("strErr", '"A dilution factor has to be more than 1."')
    with m.if_then("strErr == \"\" && volSampleR < volMin"):
        m.variable("strErr",
                   '"A factor of " + FStr(dblFactor) + " needs " + FStr(volSampleR) '
                   '+ " uL of sample in its last step. The smallest is " + FStr(volMin) '
                   '+ " uL, so in 3 steps with baseDF " + FStr(baseDF) '
                   '+ " the highest factor is " + FStr(factorLimit) + "."')
    with m.if_then("strErr != \"\""):
        m.user_output("strErr", "This dilution cannot be run", timeout="20")
        m.abort()

    m.step("Initialize")
    with m.if_then("nSteps >= 2"):
        stage(m, "PlateRear", "PlateFront", "volSampleInt", "volBufferInt")
    with m.if_then("nSteps >= 3"):
        stage(m, "PlateFront", "PlateRear2", "volSampleInt", "volBufferInt")

    # The last stage always runs, into the UV plate. Only its source depends
    # on how many stages came before it.
    transfer(m, "Trough", "PlateFront2", "volBufferR")
    for plate in PLATES[:3]:
        m.set_position(plate, "1")
        m.set_count(plate, "samples")
    m.set_position("PlateFront2", "1")
    m.set_count("PlateFront2", "samples")
    _seq(m, "TipPickUp", "Tips1000_1")
    for n, source in enumerate(("PlateRear", "PlateFront", "PlateRear2"), start=1):
        with m.if_then(f"nSteps == {n}"):
            _seq(m, "Aspirate", source, "volSampleR")
    _seq(m, "Dispense", "PlateFront2", "volSampleR")
    m.set_position("Waste", "1")
    _seq(m, "TipEject", "Waste")
    return m


if __name__ == "__main__":
    path = build().write(hslgen.METHOD_DIR / "T08_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        for factor in FACTORS:
            rec = venusrun.run(path, inputs={"automated": 1, "dilutionFactor": float(factor)},
                               label=f"T08_Native_f{factor}")
            print(venusrun.summarise(rec))
