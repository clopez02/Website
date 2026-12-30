"""Run T11 over task 8's factors and compare it with task 8, transfer by transfer.

A submethod has earned its place only if the run is identical and the method
is shorter, so this checks both: every aspirate and dispense against the
stored T08 trace, and the two methods' step and variable counts.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import hslgen
import t08_check
import venusrun

RUNS = Path(__file__).resolve().parent.parent / "runs"
METHOD = hslgen.METHOD_DIR / "T11_Native" / "T11_Native.hsl"
MARKER = re.compile(r'^// \{\{ \d+ 1 0 ', re.M)
DECL = re.compile(r"^variable (\w+);", re.M)


def size(name: str) -> tuple[int, int]:
    """How many steps the method's main holds, and how many variables."""
    text = (hslgen.METHOD_DIR / name / f"{name}.hsl").read_bytes().decode("cp1252")
    return len(MARKER.findall(text)), len(DECL.findall(text))


def main() -> int:
    failures = 0
    for factor in t08_check.FACTORS:
        before = json.loads((RUNS / f"T08_Native_f{factor}.json").read_text(encoding="utf-8"))
        rec = venusrun.run(METHOD, inputs={"automated": 1, "dilutionFactor": float(factor)},
                           label=f"T11_Native_f{factor}")
        a, b = t08_check.transfers(before), t08_check.transfers(rec)
        bad = []
        if rec["state"] != "Finished":
            bad.append(f"the run ended {rec['state']}")
        if a != b:
            bad.append(f"task 8 did {a}\n       task 11 did {b}")
        print(f"{'PASS' if not bad else 'FAIL'} factor {factor:g}: {len(b)} transfers, "
              f"the same as task 8")
        for line in bad:
            print("     ", line)
        failures += bool(bad)

    s8, v8 = size("T08_Native")
    s11, v11 = size("T11_Native")
    print(f"size: task 8 {s8} steps and {v8} variables, "
          f"task 11 {s11} steps and {v11} variables")
    if s11 >= s8 or v11 >= v8:
        print("      the submethod did not make the method any shorter")
        failures += 1
    return failures


if __name__ == "__main__":
    sys.exit(main())
