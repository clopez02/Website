"""Prove the dilution settings in a real run, and against tools/dilution.py.

Writes a method that does nothing but the settings and the math, runs it in
simulation for a few dilution factors, and compares what VENUS traced with what
the Python says. Pipetting is not involved: this is the arithmetic a scientist
will change at the top of every UV method.
"""
from __future__ import annotations

import sys
from pathlib import Path

import dilution
import hslgen
import venusrun

FACTORS = ((10, 96), (100, 96), (200, 96), (400, 384))


def method(factor: float, wells: int) -> hslgen.Method:
    m = hslgen.Method(f"T0X_Dilution_f{factor:g}_w{wells}")
    m.decls.append("variable dilutionFactor;")
    m.lines.append(f"dilutionFactor = {factor:g};")
    m.dilution_settings(wells)
    return m


def main() -> int:
    bad = 0
    for factor, wells in FACTORS:
        m = method(factor, wells)
        path = m.write(hslgen.METHOD_DIR)
        rec = venusrun.run(path, label=m.name)
        traced = next((t["details"] for t in rec["trace"]
                       if t["details"] and "AGENT|DILUTION" in t["details"]), "")
        want = dilution.volumes(factor, dilution.TOTAL_UL[wells])
        ok = (rec["ok"]
              and f"steps={want['nSteps']}" in traced.replace(" ", "")
              and f"sample={want['volSampleR']:g}" in traced.replace(" ", ""))
        print(f"{'PASS' if ok else 'FAIL'} factor {factor:g} in {wells} wells: {traced.strip()}")
        if not ok:
            print(f"     python said {want}")
            bad += 1
    return bad


if __name__ == "__main__":
    sys.exit(main())
