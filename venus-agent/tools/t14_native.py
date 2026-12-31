"""Task 14: a row bigger than the tip, and one tip across consecutive rows.

Two rules, both the method's and neither the worklist writer's:

* **Splitting.** A row asking for more than the tip holds becomes as many
  equal aspirate-dispense cycles as it takes. The volumes add back to the
  row's figure; none is over `volTipMax` and none under `volMin`.
* **Carry-over.** One tip serves consecutive transfers that draw from the
  same source well. The tip changes when the source well changes, and once
  more at the end of the worklist. Every cycle of a split row draws from the
  same well, so a split never costs a tip.

The dispense is jet, so the tip never touches what is already in the target
well; that is what makes one tip safe across different targets from one
source. Change the liquid class to a contact dispense and this rule has to
change with it.
"""
from __future__ import annotations

import csv
import io
import math
import re
import sys

import hslgen
import hslnative
import t07_native as t07
import venusrun

WORKLISTS = hslgen.METHOD_DIR / "worklists"
WORKLIST = WORKLISTS / "big-volumes.csv"
MAX_ROWS = 384
MAX_CYCLES = 20
TIP_MAX_UL = 900.0       # the working capacity of a 1000 uL tip
MIN_UL = 2.0

ROWS = [("A1", "A1", 50), ("A1", "B1", 60), ("B1", "C1", 1500), ("B1", "D1", 2500),
        ("C1", "E1", 30), ("C1", "E1", 30), ("D1", "F1", 2), ("D1", "G1", 900)]

UL = re.compile(r"([0-9.]+) uL")


def write_worklist() -> None:
    WORKLISTS.mkdir(parents=True, exist_ok=True)
    with io.open(WORKLIST, "w", newline="\n", encoding="ascii") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["source", "target", "volume"])
        w.writerows(ROWS)


def expected() -> dict:
    """What the two rules say this worklist should do, worked out here."""
    cycles, previous, tips = [], None, 0
    for source, _target, volume in ROWS:
        if volume <= 0:
            continue
        if source != previous:
            tips += 1
            previous = source
        n = math.ceil(volume / TIP_MAX_UL)
        cycles += [round(volume / n, 4)] * n
    return {"transfers": cycles, "tips": tips}


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T14_Native", hslgen.LAYOUT)
    m.libs.append("HSLStrLib.hsl")

    # SETTINGS.
    m.variable("volTipMax", f"{TIP_MAX_UL}")
    m.variable("volMin", f"{MIN_UL}")
    m.variable("strWorklist", '"' + str(WORKLIST).replace("\\", "\\\\") + '"')
    m.variable("strLetters", '"ABCDEFGH"')
    m.variable("strErr", '""')
    m.variable("rows", "0")

    columns = [("source", "strSource", "string"),
               ("target", "strTarget", "string"),
               ("volume", "strVolume", "string")]

    # ----------------------------------------------------------- pass one
    m.file_open("file1", "strWorklist", columns)
    with m.loop("check", str(MAX_ROWS)):
        with m.if_then('0 == file1.Eof() && strErr == ""'):
            m.file_read("file1")
            m.variable("rows", "rows + 1")
            m.variable("dblVolume", "StrFVal(strVolume)")
            t07.well_to_position(m, "strSource", "posSource", "src")
            t07.check_well(m, "strSource", "src", "source")
            t07.well_to_position(m, "strTarget", "posTarget", "tgt")
            t07.check_well(m, "strTarget", "tgt", "target")
            with m.if_then('strErr == "" && dblVolume < 0'):
                m.variable("strErr", '"Row " + IStr(rows) + ": the volume " + '
                                     'FStr(dblVolume) + " is below zero."')
            with m.if_then('strErr == "" && dblVolume > 0 && dblVolume < volMin'):
                m.variable("strErr", '"Row " + IStr(rows) + ": " + FStr(dblVolume) + '
                                     '" uL is under the " + FStr(volMin) + " uL floor."')
            with m.if_then(f'strErr == "" && dblVolume > volTipMax * {MAX_CYCLES}'):
                m.variable("strErr", '"Row " + IStr(rows) + ": " + FStr(dblVolume) + '
                                     f'" uL needs more than {MAX_CYCLES} cycles."')
    m.file_close("file1")
    with m.if_then('strErr == "" && rows == 0'):
        m.variable("strErr", '"The worklist has no rows."')
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This worklist cannot be run", timeout="20")
        m.abort()

    # ----------------------------------------------------------- pass two
    m.step("Initialize")
    m.variable("strPrevSource", '""')
    m.variable("tips", "0")
    m.file_open("file2", "strWorklist", columns)
    with m.loop("row", "rows"):
        m.file_read("file2")
        m.variable("dblVolume", "StrFVal(strVolume)")
        with m.if_then("dblVolume > 0"):
            t07.well_to_position(m, "strSource", "posSource", "src")
            t07.well_to_position(m, "strTarget", "posTarget", "tgt")

            # the tip only changes when the source well does
            with m.if_then("strSource != strPrevSource"):
                with m.if_then("tips > 0"):
                    m.set_position("Waste", "1")
                    t07.one("TipEject", m, "Waste")
                m.variable("tips", "tips + 1")
                m.set_position("Tips1000_1", "tips")
                t07.one("TipPickUp", m, "Tips1000_1")
                m.variable("strPrevSource", "strSource")

            # as few equal cycles as will hold the row's volume
            m.variable("cycles", "1")
            m.variable("volPerCycle", "dblVolume")
            with m.loop("intFit", str(MAX_CYCLES)):
                with m.if_then("volPerCycle > volTipMax"):
                    m.variable("cycles", "cycles + 1")
                    m.variable("volPerCycle", "dblVolume / cycles")

            with m.loop("intCycle", "cycles"):
                m.set_position("PlateRear", "posSource")
                m.set_position("PlateFront", "posTarget")
                t07.one("Aspirate", m, "PlateRear", volume="volPerCycle")
                t07.one("Dispense", m, "PlateFront", volume="volPerCycle")
    m.file_close("file2")

    # the last tip still has to come off
    with m.if_then("tips > 0"):
        m.set_position("Waste", "1")
        eject = t07.one("TipEject", m, "Waste")
    m.on_abort.append(
        f'\tML_STAR._541143FC_7FA2_11D3_AD85_0004ACB1DCB2("{eject}"); // tip off')
    return m


def main() -> int:
    write_worklist()
    want = expected()
    path = build().write(hslgen.METHOD_DIR / "T14_Native")
    print("wrote", path)
    if "--run" not in sys.argv:
        return 0
    rec = venusrun.run(path, label="T14_Native")
    print(venusrun.summarise(rec))
    asp = [float(UL.search(t["details"]).group(1)) for t in rec["trace"]
           if t["status"] == "complete" and t["step"] and "Aspirate" in t["step"]
           and t["details"] and UL.search(t["details"])]
    picks = sum(1 for t in rec["trace"] if t["status"] == "complete"
                and t["step"] and "Tip Pick" in t["step"])
    ejects = sum(1 for t in rec["trace"] if t["status"] == "complete"
                 and t["step"] and "Tip Eject" in t["step"])
    bad = []
    if rec["state"] != "Finished":
        bad.append(f"the run ended {rec['state']}")
    if len(asp) != len(want["transfers"]) or any(
            abs(a - b) > 0.05 for a, b in zip(asp, want["transfers"])):
        bad.append(f"transfers {asp}\n       expected {want['transfers']}")
    if picks != want["tips"] or ejects != want["tips"]:
        bad.append(f"{picks} tips picked up and {ejects} ejected, expected {want['tips']} of each")
    if any(v > TIP_MAX_UL + 1e-9 or v < MIN_UL - 1e-9 for v in asp):
        bad.append("a transfer is outside the tip's range")
    print(f"{'PASS' if not bad else 'FAIL'}: {len(asp)} transfers on {picks} tips")
    for line in bad:
        print("     ", line)
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
