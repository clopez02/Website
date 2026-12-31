"""Task 12, module 3: readings in, normalization volumes out.

The third of the workflow's five modules, and the first to be built because
it touches no labware: it reads the plate reader's file and writes the file
the normalization module will pipette from. What one module hands the next
goes through a file with a named format, never through a global.

    readings.csv        well, od, dilutionFactor
    normalization.csv   well, volSample, volBuffer, status

The maths is `tools/normalize.py`, in a submethod so the method itself reads
as a settings block, a loop and one call.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import hslgen
import hslnative
import normalize
import venusrun

FILES = hslgen.METHOD_DIR / "modules"
READINGS = FILES / "readings.csv"
VOLUMES = FILES / "normalization.csv"
MAX_ROWS = 384

SIGNATURE = ", ".join(f"variable& {n}" for n in
                      ("od", "factor", "target", "total", "low", "odToConc",
                       "conc", "volSample", "volBuffer", "status"))

# eight wells: two that normalize, one too concentrated, one too dilute, and
# four ordinary ones, so every branch of the maths is exercised in one run.
SAMPLE_READINGS = [
    ("A1", 0.400, 40), ("B1", 0.250, 40), ("C1", 2.000, 40), ("D1", 0.020, 1),
    ("E1", 0.100, 40), ("F1", 0.080, 40), ("G1", 0.300, 40), ("H1", 0.500, 40),
]


def stages_body() -> list[str]:
    """`normalize.well`, in HSL."""
    return [
        "conc = od * odToConc * factor;",
        'status = "ok";',
        "volSample = 0.0;",
        "volBuffer = 0.0;",
        "if (conc <= 0.0)",
        f'{{ status = "{normalize.TOO_LOW}"; return; }}',
        "volSample = target * total / conc;",
        "if (volSample < low)",
        f'{{ volSample = 0.0; status = "{normalize.TOO_HIGH}"; return; }}',
        "if (volSample > total)",
        f'{{ volSample = 0.0; status = "{normalize.TOO_LOW}"; return; }}',
        "volBuffer = total - volSample;",
    ]


def write_readings() -> None:
    FILES.mkdir(parents=True, exist_ok=True)
    with READINGS.open("w", newline="", encoding="ascii") as fh:
        w = csv.writer(fh)
        w.writerow(["well", "od", "dilutionFactor"])
        w.writerows(SAMPLE_READINGS)


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T12_Normalize", hslgen.LAYOUT)
    m.submethod("NormalizeWell", SIGNATURE, stages_body())

    # SETTINGS.
    m.variable("odToConc", f"{normalize.OD_TO_CONC}")
    m.variable("concTarget", f"{normalize.CONC_TARGET}")
    m.variable("volTotalNorm", f"{normalize.TOTAL_NORM_UL}")
    m.variable("volMin", f"{normalize.MIN_UL}")
    m.variable("strReadings", '"' + str(READINGS).replace("\\", "\\\\") + '"')
    m.variable("strVolumes", '"' + str(VOLUMES).replace("\\", "\\\\") + '"')
    m.variable("rows", "0")
    m.variable("usable", "0")

    m.file_open("fileIn", "strReadings",
                [("well", "strWell", "string"), ("od", "dblOd", "float"),
                 ("dilutionFactor", "dblFactor", "float")])
    # the two files name different variables, so a row read is never the row
    # written by accident
    m.variable("strOutWell", '""')
    m.variable("dblConc", "0.0")
    m.variable("dblSample", "0.0")
    m.variable("dblBuffer", "0.0")
    m.variable("strStatus", '""')
    m.file_open("fileOut", "strVolumes",
                [("well", "strOutWell", "string"), ("volSample", "dblSample", "float"),
                 ("volBuffer", "dblBuffer", "float"), ("conc", "dblConc", "float"),
                 ("status", "strStatus", "string")], mode="write")

    with m.loop("intRow", str(MAX_ROWS)):
        with m.if_then("0 == fileIn.Eof()"):
            m.file_read("fileIn")
            m.variable("rows", "rows + 1")
            m.variable("strOutWell", "strWell")
            m.call("NormalizeWell(dblOd, dblFactor, concTarget, volTotalNorm, volMin, "
                   "odToConc, dblConc, dblSample, dblBuffer, strStatus);",
                   "the volumes this well needs")
            with m.if_then("dblSample > 0.0"):
                m.variable("usable", "usable + 1")
            m.file_write("fileOut")
    m.file_close("fileIn")
    m.file_close("fileOut")
    return m


def check() -> int:
    """Compare the file the method wrote with what the Python says."""
    want = {well: normalize.well(od, factor) for well, od, factor in SAMPLE_READINGS}
    rows = list(csv.DictReader(VOLUMES.open(encoding="ascii")))
    bad = 0
    if len(rows) != len(SAMPLE_READINGS):
        print(f"FAIL {len(rows)} rows written, expected {len(SAMPLE_READINGS)}")
        bad += 1
    for row in rows:
        well = row["well"].strip('"')
        w = want[well]
        same = (abs(float(row["volSample"]) - w["volSample"]) < 0.001
                and abs(float(row["volBuffer"]) - w["volBuffer"]) < 0.001
                and abs(float(row["conc"]) - w["conc"]) < 0.001
                and row["status"].strip('"') == w["status"])
        print(f"{'PASS' if same else 'FAIL'} {well}: conc {float(row['conc']):g} ng/uL, "
              f"{float(row['volSample']):g} + {float(row['volBuffer']):g} uL, {row['status']}")
        if not same:
            print("      python said", w)
            bad += 1
    return bad


if __name__ == "__main__":
    write_readings()
    if VOLUMES.exists():
        VOLUMES.unlink()
    path = build().write(hslgen.METHOD_DIR / "T12_Normalize")
    print("wrote", path)
    if "--run" in sys.argv:
        rec = venusrun.run(path, label="T12_Normalize")
        print(venusrun.summarise(rec))
        sys.exit(check() if rec["ok"] else 1)
