"""Task 13: the workcell run, with every parameter out of a file.

No dialog anywhere in the method. It reads one row of `workcell/params.csv`,
works out how many strokes of the 384 head the volume needs, checks what it
was given, and only then initializes. Three parameter sets are written here
with what each one should do, before any of them is run; `main()` runs all
three and compares.

    params.csv   volTransfer, sourcePlate, target

`sourcePlate` is 1 for MP01 or 2 for MP02, `target` is 1 for OD_Active or 2
for CC_Active. A sequence cannot be chosen by a variable in an editor step,
so each choice is an `if` around a step of its own.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

import hslnative
import t09_native as t09
import venusrun

FILES = t09.METHOD_DIR / "workcell"
PARAMS = FILES / "params.csv"
EXPECTED = Path(__file__).resolve().parent.parent / "expected"
MAX_STROKES = 20

SOURCES = {1: "MP01", 2: "MP02"}
TARGETS = {1: "OD_Active", 2: "CC_Active"}

# volTransfer, sourcePlate, target
SETS = {"a": (120.0, 1, 1), "b": (50.0, 2, 2), "c": (200.0, 1, 2)}

UL = re.compile(r"([0-9.]+) uL")


def expected(volume: float, source: int, target: int) -> dict:
    n = math.ceil(volume / t09.STROKE_UL)
    return {"strokes": [round(volume / n, 4)] * n,
            "source": SOURCES[source],
            "places": [TARGETS[target], "Handoff_Read"]}


def write_params(name: str) -> None:
    FILES.mkdir(parents=True, exist_ok=True)
    volume, source, target = SETS[name]
    with PARAMS.open("w", newline="", encoding="ascii") as fh:
        w = csv.writer(fh)
        w.writerow(["volTransfer", "sourcePlate", "target"])
        w.writerow([volume, source, target])


def build() -> hslnative.NativeMethod:
    y = t09.deck_y()
    m = hslnative.NativeMethod("T13_Workcell", t09.WORKCELL)

    m.variable("volStroke", f"{t09.STROKE_UL}")
    m.variable("minGripperY", f"{t09.MIN_GRIPPER_Y}")
    m.variable("strParams", '"' + str(PARAMS).replace("\\", "\\\\") + '"')
    m.file_open("fileIn", "strParams",
                [("volTransfer", "dblVol", "float"),
                 ("sourcePlate", "intSource", "integer"),
                 ("target", "intTarget", "integer")])
    m.file_read("fileIn")
    m.file_close("fileIn")

    # Where the chosen target sits, read out of the layout by the generator.
    m.variable("yTarget", f'{y[TARGETS[1]]}')
    with m.if_then("intTarget == 2"):
        m.variable("yTarget", f'{y[TARGETS[2]]}')

    m.variable("strokes", "1")
    m.variable("volPerStroke", "dblVol")
    with m.loop("intFit", str(MAX_STROKES)):
        with m.if_then("volPerStroke > volStroke"):
            m.variable("strokes", "strokes + 1")
            m.variable("volPerStroke", "dblVol / strokes")

    m.variable("strErr", '""')
    with m.if_then("dblVol <= 0.0"):
        m.variable("strErr", '"The file asks for a volume of " + FStr(dblVol) + " uL."')
    with m.if_then('strErr == "" && (intSource < 1 || intSource > 2)'):
        m.variable("strErr", '"The file asks for source plate " + IStr(intSource) '
                             '+ ". There are two, 1 and 2."')
    with m.if_then('strErr == "" && (intTarget < 1 || intTarget > 2)'):
        m.variable("strErr", '"The file asks for target " + IStr(intTarget) '
                             '+ ". There are two, 1 and 2."')
    with m.if_then('strErr == "" && yTarget < minGripperY'):
        m.variable("strErr", '"The iSWAP cannot reach a site at deck Y " + FStr(yTarget) '
                             '+ " mm."')
    with m.if_then('strErr == "" && volPerStroke > volStroke'):
        m.variable("strErr", '"A volume of " + FStr(dblVol) + " uL needs more strokes '
                             'than this method allows."')
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This run cannot start", timeout="20")
        m.abort()

    m.step("Initialize")
    for n, name in TARGETS.items():
        with m.if_then(f"intTarget == {n}"):
            m.step_demo("iSWAPTransport", {t09.ACTIVE: f"ML_STAR.{name}"})

    m.step_demo("Head384TipPickUp", {t09.TIPS: t09.TIPS})
    with m.loop("intStroke", "strokes"):
        for plate in SOURCES.values():
            m.set_position(plate, "1")
        m.set_position("UV_OD_01", "1")
        for n, plate in SOURCES.items():
            with m.if_then(f"intSource == {n}"):
                m.step_demo("Head384Aspirate", {t09.SOURCE_PLATE: f"ML_STAR.{plate}"},
                            volume="volPerStroke")
        m.step_demo("Head384Dispense", {t09.UV_PLATE: t09.UV_PLATE}, volume="volPerStroke")
    eject = m.step_demo("Head384TipEject")

    for n, name in TARGETS.items():
        with m.if_then(f"intTarget == {n}"):
            m.step_demo("iSWAPTransport", {t09.ACTIVE: t09.HANDOFF},
                        values={"3ParkISwapAfterUse": "1"})
    m.on_abort.append(
        f'\tML_STAR._F80572BC_ED64_4dc5_8D51_2BB7EA308DCD("{eject}"); // tips off')
    return m


def seen(rec: dict) -> dict:
    asp = [t for t in rec["trace"] if t["status"] == "complete" and t["step"]
           and "Head Aspirate" in t["step"] and t["details"]]
    return {"strokes": [float(UL.search(t["details"]).group(1)) for t in asp],
            "source": (asp[0]["details"].split(":")[1].split(",")[0].strip() if asp else ""),
            "places": [(t["details"] or "").strip("> :") for t in rec["trace"]
                       if t["status"] == "complete" and t["step"] and "Place Plate" in t["step"]]}


def main() -> int:
    EXPECTED.mkdir(parents=True, exist_ok=True)
    want = {name: expected(*values) for name, values in SETS.items()}
    (EXPECTED / "T13_Workcell.json").write_text(json.dumps(want, indent=2), encoding="utf-8")

    path = build().write(t09.METHOD_DIR / "T13_Workcell")
    failures = 0
    for name in SETS:
        write_params(name)
        rec = venusrun.run(path, label=f"T13_Workcell_{name}")
        got = seen(rec)
        bad = []
        if rec["state"] != "Finished":
            bad.append(f"the run ended {rec['state']}")
        if len(got["strokes"]) != len(want[name]["strokes"]) or any(
                abs(a - b) > 0.05 for a, b in zip(got["strokes"], want[name]["strokes"])):
            bad.append(f"strokes {got['strokes']}, expected {want[name]['strokes']}")
        for key in ("source", "places"):
            if got[key] != want[name][key]:
                bad.append(f"{key} {got[key]!r}, expected {want[name][key]!r}")
        if any("Dialog" in (t["step"] or "") for t in rec["trace"]):
            bad.append("a dialog appeared")
        volume, _, _ = SETS[name]
        print(f"{'PASS' if not bad else 'FAIL'} set {name} ({volume:g} uL from "
              f"{want[name]['source']} to {want[name]['places'][0]}): {got['strokes']}")
        for line in bad:
            print("     ", line)
        failures += bool(bad)
    return failures


if __name__ == "__main__":
    sys.exit(main())
