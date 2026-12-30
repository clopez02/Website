"""Run T08_Native for a table of dilution factors and judge every trace.

Nothing here trusts the generator. Each run's own trace is read back, the
stage factors are worked out from the volumes VENUS actually pipetted, and
they have to multiply back to the factor that was asked for.
"""
from __future__ import annotations

import json
import re
import sys

import dilution
import hslgen
import venusrun

METHOD = hslgen.METHOD_DIR / "T08_Native" / "T08_Native.hsl"
TOTAL = dilution.TOTAL_UL[96]
FACTORS = (10, 100, 101, 200, 1000, 50000)
OUT_OF_RANGE = 200000
CHANNEL1 = re.compile(r"channel 1: ([A-Za-z0-9_]+), *([A-Za-z0-9]+), *([0-9.]+) uL")


def transfers(rec: dict) -> list[tuple[str, str, str, float]]:
    """Every aspirate and dispense in the trace, as (op, labware, well, uL)."""
    out = []
    for t in rec["trace"]:
        if t["status"] != "complete" or not t["details"]:
            continue
        op = "aspirate" if "Aspirate" in (t["step"] or "") else (
            "dispense" if "Dispense" in (t["step"] or "") else None)
        if not op:
            continue
        m = CHANNEL1.search(t["details"])
        if m:
            out.append((op, m.group(1), m.group(2), float(m.group(3))))
    return out


def judge(factor: float, rec: dict) -> list[str]:
    want = dilution.volumes(factor, TOTAL)
    bad = []
    moves = transfers(rec)
    if rec["state"] != "Finished":
        bad.append(f"the run ended {rec['state']}")
    # the sample transfers are the ones that do not come out of the Trough
    samples = [v for op, lab, _w, v in moves if op == "aspirate" and lab != "Trough"]
    if len(samples) != want["nSteps"]:
        bad.append(f"{len(samples)} sample transfers, expected {want['nSteps']} stages")
    stage_factors = [TOTAL / v for v in samples]
    product = 1.0
    for f in stage_factors:
        product *= f
    # The trace, and the pump behind it, resolve a volume to 0.1 uL, so a
    # stage factor read back from a volume is only ever that accurate. Half a
    # tenth on the smallest transfer the floor allows is the tolerance.
    slack = 0.05 / dilution.MIN_UL
    if abs(product - factor) > factor * slack:
        bad.append(f"the stages multiply to {product:g}, not {factor:g}")
    if len(samples) > dilution.MAX_STAGES:
        bad.append(f"{len(samples)} stages, more than {dilution.MAX_STAGES}")
    low = [(lab, v) for op, lab, _w, v in moves if v < dilution.MIN_UL]
    if low:
        bad.append(f"transfers below {dilution.MIN_UL} uL: {low}")
    if samples and abs(samples[-1] - want["volSampleR"]) > 0.05:
        bad.append(f"last sample {samples[-1]:g} uL, expected {want['volSampleR']:g}")
    return bad


def main() -> int:
    failures = 0
    for factor in FACTORS:
        rec = venusrun.run(METHOD, inputs={"automated": 1, "dilutionFactor": float(factor)},
                           label=f"T08_Native_f{factor}")
        bad = judge(factor, rec)
        want = dilution.volumes(factor, TOTAL)
        moves = [f"{lab}:{v:g}" for op, lab, _w, v in transfers(rec) if op == "aspirate"]
        print(f"{'PASS' if not bad else 'FAIL'} factor {factor:g}: {want['nSteps']} stage(s), "
              f"aspirated {', '.join(moves)}")
        for line in bad:
            print("     ", line)
        failures += bool(bad)

    rec = venusrun.run(METHOD, inputs={"automated": 1, "dilutionFactor": float(OUT_OF_RANGE)},
                       label=f"T08_Native_f{OUT_OF_RANGE}")
    said = " ".join(t["details"] or "" for t in rec["trace"] if "Output" in (t["step"] or ""))
    limit = dilution.limit(TOTAL)
    bad = []
    if rec["state"] != "Aborted":
        bad.append(f"the run ended {rec['state']}, not Aborted")
    if any("Initialize" in (t["step"] or "") for t in rec["trace"]):
        bad.append("it initialized the instrument before refusing")
    if f"{limit:g}" not in said.replace(".0.", "."):
        bad.append(f"the message does not name the limit {limit:g}: {said[:200]}")
    print(f"{'PASS' if not bad else 'FAIL'} factor {OUT_OF_RANGE:g}: refused before Initialize")
    for line in bad:
        print("     ", line)
    failures += bool(bad)
    return failures


if __name__ == "__main__":
    sys.exit(main())
