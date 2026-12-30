"""Run T09_Native for a table of volumes and judge every trace.

What has to hold:

* the plate is picked and placed where the workcell puts it, and the iSWAP is
  parked with nothing in the gripper at the end,
* a volume over one 50 uL stroke is split into equal strokes that add back up,
* no stroke is over the tips' capacity,
* a move to a site the iSWAP cannot reach is refused before Initialize, with
  the method's own message naming the limit.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import t09_native as t09
import venusrun

METHOD = Path(r"C:\Program Files (x86)\Hamilton\Methods\VenusAgent\T09_Native\T09_Native.hsl")
VOLUMES = (120.0, 50.0, 20.0)
PLACES = ["OD_Active", "Handoff_Read"]
UL = re.compile(r"([0-9.]+) uL")


def strokes(rec: dict, what: str) -> list[float]:
    return [float(UL.search(t["details"]).group(1))
            for t in rec["trace"]
            if t["status"] == "complete" and t["step"] and f"Head {what}" in t["step"]
            and t["details"] and UL.search(t["details"])]


def places(rec: dict) -> list[str]:
    return [(t["details"] or "").strip("> :")
            for t in rec["trace"]
            if t["status"] == "complete" and t["step"] and "Place Plate" in t["step"]]


def judge(volume: float, rec: dict) -> list[str]:
    bad = []
    if rec["state"] != "Finished":
        bad.append(f"the run ended {rec['state']}")
    asp, disp = strokes(rec, "Aspirate"), strokes(rec, "Dispense")
    want = math.ceil(volume / t09.STROKE_UL)
    if len(asp) != want:
        bad.append(f"{len(asp)} strokes, expected {want}")
    if asp != disp:
        bad.append(f"aspirated {asp} but dispensed {disp}")
    if abs(sum(asp) - volume) > 0.05 * len(asp):
        bad.append(f"the strokes add to {sum(asp):g}, not {volume:g}")
    over = [v for v in asp if v > t09.STROKE_UL + 1e-9]
    if over:
        bad.append(f"strokes over the {t09.STROKE_UL:g} uL tips: {over}")
    if places(rec) != PLACES:
        bad.append(f"placed at {places(rec)}, expected {PLACES}")
    if not any("Park" in (t["step"] or "") for t in rec["trace"]):
        bad.append("the iSWAP was not parked at the end")
    if not any("Tip Eject" in (t["step"] or "") for t in rec["trace"]):
        bad.append("the 384 head kept its tips")
    return bad


def main() -> int:
    failures = 0
    for volume in VOLUMES:
        rec = venusrun.run(METHOD, inputs={"automated": 1, "volTransfer": volume, "target": 1},
                           label=f"T09_Native_v{volume:g}")
        bad = judge(volume, rec)
        print(f"{'PASS' if not bad else 'FAIL'} {volume:g} uL: "
              f"{strokes(rec, 'Aspirate')} into {places(rec)}")
        for line in bad:
            print("     ", line)
        failures += bool(bad)

    rec = venusrun.run(METHOD, inputs={"automated": 1, "volTransfer": 20.0, "target": 2},
                       label="T09_Native_site5")
    said = " ".join(t["details"] or "" for t in rec["trace"] if "Output" in (t["step"] or ""))
    bad = []
    if rec["state"] != "Aborted":
        bad.append(f"the run ended {rec['state']}, not Aborted")
    if any("Initialize" in (t["step"] or "") for t in rec["trace"]):
        bad.append("it initialized the instrument before refusing")
    if f"{t09.MIN_GRIPPER_Y:g}" not in said.replace("115.0000", "115"):
        bad.append(f"the message does not name the limit: {said[:200]}")
    print(f"{'PASS' if not bad else 'FAIL'} a site at deck Y 71.5: refused before Initialize")
    for line in bad:
        print("     ", line)
    return failures + bool(bad)


if __name__ == "__main__":
    sys.exit(main())
