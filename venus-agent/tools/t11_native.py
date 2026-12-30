"""Task 11: task 8 again, with the arithmetic in a submethod of its own.

Task 8 reads as fifteen assignment steps before the first tip is picked up.
Here the same work is one line, `DilutionStages(...)`, and the method's
variable list holds only what the rest of the method uses: the working
variables of the calculation stay inside the function.

The pipetting is task 8's, imported rather than copied, so the two methods
can only differ in how the numbers are worked out. `t11_check.py` runs both
over the same factors and compares the traces transfer by transfer.
"""
from __future__ import annotations

import sys

import dilution
import hslgen
import hslnative
import t08_native as t08
import venusrun

OUTPUTS = ("nSteps", "volSampleR", "volBufferR", "volSampleInt", "volBufferInt", "strErr")
SIGNATURE = ", ".join(f"variable& {n}" for n in
                      ("factor", "total", "base", "low") + OUTPUTS)


def stages_body() -> list[str]:
    """The same rule as `dilution.volumes`, written in HSL."""
    return [
        "nSteps = 1;",
        "volSampleR = total / factor;",
        "if (volSampleR < low)",
        "{ nSteps = 2; volSampleR = total / (factor / base); }",
        "if (volSampleR < low)",
        "{ nSteps = 3; volSampleR = total / (factor / (base * base)); }",
        "volBufferR = total - volSampleR;",
        "volSampleInt = total / base;",
        "volBufferInt = total - volSampleInt;",
        "factorLimit = total / low * base * base;",
        'strErr = "";',
        "if (factor <= 1.0)",
        '{ strErr = "A dilution factor has to be more than 1."; }',
        'if (strErr == "" && volSampleR < low)',
        '{ strErr = "A factor of " + FStr(factor) + " needs " + FStr(volSampleR)',
        '  + " uL of sample in its last step. The smallest is " + FStr(low)',
        '  + " uL, so in 3 steps with baseDF " + FStr(base)',
        '  + " the highest factor is " + FStr(factorLimit) + "."; }',
    ]


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T11_Native", hslgen.LAYOUT)
    # factorLimit is the calculation's own working value and has no business
    # in the method's variable list, so it is declared inside the function.
    m.submethod("DilutionStages", SIGNATURE, stages_body(), locals_=["factorLimit"])

    m.declare("automated")
    m.declare("dilutionFactor")
    with m.if_then("automated != 1"):
        m.variable("dilutionFactor", "40")
        m.custom_dialog("UV plate setup", [
            ("dilutionFactor", "Dilution factor", "40", "2"),
        ], timeout="5")

    # SETTINGS, the only lines a scientist changes.
    m.variable("volTotalUV", f"{dilution.TOTAL_UL[96]}.0")
    m.variable("baseDF", f"{dilution.BASE_DF}.0")
    m.variable("volMin", f"{dilution.MIN_UL}.0")
    m.variable("samples", str(t08.SAMPLES))
    m.variable("dblFactor", "dilutionFactor * 1.0")
    for name in OUTPUTS:
        m.variable(name, '""' if name == "strErr" else "0")

    m.call("DilutionStages(dblFactor, volTotalUV, baseDF, volMin, "
           + ", ".join(OUTPUTS) + ");",
           "how many stages, and every volume")

    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This dilution cannot be run", timeout="20")
        m.abort()

    m.step("Initialize")
    with m.if_then("nSteps >= 2"):
        t08.stage(m, "PlateRear", "PlateFront", "volSampleInt", "volBufferInt")
    with m.if_then("nSteps >= 3"):
        t08.stage(m, "PlateFront", "PlateRear2", "volSampleInt", "volBufferInt")
    t08.transfer(m, "Trough", "PlateFront2", "volBufferR")
    for plate in t08.PLATES:
        m.set_position(plate, "1")
        m.set_count(plate, "samples")
    t08._seq(m, "TipPickUp", "Tips1000_1")
    for n, source in enumerate(("PlateRear", "PlateFront", "PlateRear2"), start=1):
        with m.if_then(f"nSteps == {n}"):
            t08._seq(m, "Aspirate", source, "volSampleR")
    t08._seq(m, "Dispense", "PlateFront2", "volSampleR")
    m.set_position("Waste", "1")
    t08._seq(m, "TipEject", "Waste")
    return m


if __name__ == "__main__":
    path = build().write(hslgen.METHOD_DIR / "T11_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        for factor in t08.FACTORS:
            rec = venusrun.run(path, inputs={"automated": 1, "dilutionFactor": float(factor)},
                               label=f"T11_Native_f{factor}")
            print(venusrun.summarise(rec))
