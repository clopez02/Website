"""Task 16: pooling - many wells into one vessel.

Picks from six wells of a 2.2 mL deep-well plate go into A1 of a second one,
1,200 uL in all. Pooling is not a transfer with a constant target: what makes
it its own task is what the single vessel forces.

* **A tip per source well.** The picks are meant to mix *in the pool*, never
  in each other's wells, so a tip that has been in A1 never goes into A7.
  Rule 13 of the playbook, and `tools/check_plan.py` enforces it on the plan
  before the method is written.
* **The vessel is checked before anything moves.** The picks are summed in a
  first pass over the file and compared with the vessel's working volume. A
  pool that would overflow costs a message, not a spill.
* **The dispense never touches what is already in the pool.** Jet, with
  liquid following off, so the tip stays above the rising surface. A contact
  dispense into a pool carries every well into every later tip.
* **A pick bigger than the tip is split**, into equal cycles that add back to
  the pick; the `--split` run proves it by lowering the tip's capacity until
  the same picks have to divide.
* **The pool is mixed at the end**, with a volume below what the pool holds -
  the mistake caught in review on 2026-12-31 was a mix bigger than the well.
* **One destination well means one channel.** Channels sit 9 mm apart, so
  eight of them cannot reach one well; they can only work together when the
  vessel is a trough that spans the column. Pooling into a well is serial,
  and that is a property of the geometry, not of the method.

    python t16_pooling.py             # write the method
    python t16_pooling.py --run       # write it, then run it
    python t16_pooling.py --run --split   # and again with a 150 uL tip
"""
from __future__ import annotations

import csv
import io
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_pooling_deck                            # noqa: E402
import check_plan                                    # noqa: E402
import hslgen                                        # noqa: E402
import hslnative                                     # noqa: E402
import t07_native as t07                             # noqa: E402
import venusrun                                      # noqa: E402

LAYOUT = hslgen.METHOD_DIR / "VenusAgentPooling.lay"
WORKLISTS = hslgen.METHOD_DIR / "worklists"
PICKS_FILE = WORKLISTS / "pool-picks.csv"
LOG_FILE = hslgen.METHOD_DIR / "modules" / "pool-log.csv"

#: source well -> uL, as the Logistics agent asked for it
PICKS = [("A1", 200.0), ("A7", 200.0), ("B5", 300.0), ("C6", 300.0),
         ("H2", 100.0), ("H4", 100.0)]
POOL_WELL = "A1"                     # of PoolPlate
POOL_POSITION = 1                    # A1 is position 1 of the sequence
VESSEL_UL = build_pooling_deck.POOL_VESSEL_UL        # 2000 uL of working volume
TIP_MAX_UL = 900.0                   # a 1000 uL tip
SPLIT_TIP_UL = 150.0                 # the --split run, to make the picks divide
MIN_UL = 2.0
MIX_CYCLES = 3
MIX_UL = 500.0                       # below the 1,200 uL pool, as rule 14 asks
SMALL_VESSEL_UL = 1000.0             # the --overflow run: smaller than the picks
MAX_PICKS = 96
MAX_CYCLES = 20

UL = re.compile(r"([0-9.]+) uL")
TOTAL = sum(v for _w, v in PICKS)


# --------------------------------------------------------------- the plan
def plan(tip_max: float = TIP_MAX_UL) -> list[dict]:
    """The same pooling run as a plan, so `check_plan` can judge it first."""
    ops: list[dict] = [{"op": "load", "well": f"SourcePlate:{w}", "volume": v + 100}
                       for w, v in PICKS]
    for n, (well, volume) in enumerate(PICKS, start=1):
        tip = f"t{n}"
        ops.append({"op": "pickup", "tips": [tip]})
        for each in split(volume, tip_max):
            ops.append({"op": "aspirate", "tip": tip, "well": f"SourcePlate:{well}",
                        "volume": each})
            ops.append({"op": "dispense", "tip": tip,
                        "well": f"PoolPlate:{POOL_WELL}", "volume": each})
        ops.append({"op": "eject", "tips": [tip]})
    ops.append({"op": "pickup", "tips": ["tmix"]})
    for _ in range(MIX_CYCLES):
        ops.append({"op": "aspirate", "tip": "tmix", "well": f"PoolPlate:{POOL_WELL}",
                    "volume": MIX_UL})
        ops.append({"op": "dispense", "tip": "tmix", "well": f"PoolPlate:{POOL_WELL}",
                    "volume": MIX_UL})
    ops.append({"op": "eject", "tips": ["tmix"]})
    return ops


def split(volume: float, tip_max: float) -> list[float]:
    """Equal cycles, none over the tip, adding back to the pick."""
    n = max(1, math.ceil(volume / tip_max))
    return [round(volume / n, 4)] * n


def expected(tip_max: float = TIP_MAX_UL) -> dict:
    picks = [each for _w, v in PICKS for each in split(v, tip_max)]
    return {"picks": picks, "total": TOTAL, "tips": len(PICKS) + 1,
            "mix": [MIX_UL] * MIX_CYCLES}


def write_picks() -> None:
    WORKLISTS.mkdir(parents=True, exist_ok=True)
    with io.open(PICKS_FILE, "w", newline="\n", encoding="ascii") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["source", "volume"])
        w.writerows([[well, f"{vol:g}"] for well, vol in PICKS])


# ------------------------------------------------------------- the method
def build(tip_max: float = TIP_MAX_UL,
          vessel: float = VESSEL_UL) -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T16_Pooling", LAYOUT)
    m.libs.append("HSLStrLib.hsl")

    # SETTINGS. A scientist changes these and nothing else.
    m.variable("volTipMax", f"{tip_max}")
    m.variable("volMin", f"{MIN_UL}")
    m.variable("volVessel", f"{vessel}")
    m.variable("volMix", f"{MIX_UL}")
    m.variable("mixCycles", f"{MIX_CYCLES}")
    m.variable("posPool", f"{POOL_POSITION}")
    m.variable("strPicks", '"' + str(PICKS_FILE).replace("\\", "\\\\") + '"')
    m.variable("strLog", '"' + str(LOG_FILE).replace("\\", "\\\\") + '"')
    m.variable("strLetters", '"ABCDEFGH"')
    m.variable("strErr", '""')
    m.variable("picks", "0")
    m.variable("volTotal", "0")

    columns = [("source", "strSource", "string"), ("volume", "strVolume", "string")]

    # --------------------------------------------- pass one: before anything moves
    m.file_open("file1", "strPicks", columns)
    with m.loop("check", str(MAX_PICKS)):
        with m.if_then('0 == file1.Eof() && strErr == ""'):
            m.file_read("file1")
            m.variable("picks", "picks + 1")
            m.variable("dblVolume", "StrFVal(strVolume)")
            t07.well_to_position(m, "strSource", "posSource", "src")
            t07.check_well(m, "strSource", "src", "source", counter="picks")
            with m.if_then('strErr == "" && dblVolume < volMin'):
                m.variable("strErr", '"Pick " + IStr(picks) + ": " + FStr(dblVolume) + '
                                     '" uL is under the " + FStr(volMin) + " uL floor."')
            with m.if_then(f'strErr == "" && dblVolume > volTipMax * {MAX_CYCLES}'):
                m.variable("strErr", '"Pick " + IStr(picks) + ": " + FStr(dblVolume) + '
                                     f'" uL needs more than {MAX_CYCLES} cycles."')
            m.variable("volTotal", "volTotal + dblVolume")
    m.file_close("file1")

    with m.if_then('strErr == "" && picks == 0'):
        m.variable("strErr", '"There is nothing to pool."')
    # the vessel check: the whole point of summing first
    with m.if_then('strErr == "" && volTotal > volVessel'):
        m.variable("strErr", '"The pool would be " + FStr(volTotal) + " uL and the '
                             'vessel holds " + FStr(volVessel) + " uL."')
    # and the mix has to be smaller than what it is mixing
    with m.if_then('strErr == "" && volMix >= volTotal'):
        m.variable("strErr", '"The " + FStr(volMix) + " uL mix is not smaller than the '
                             '" + FStr(volTotal) + " uL pool."')
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This pool cannot be built", timeout="20")
        m.abort()

    # --------------------------------------------- pass two: the pooling itself
    m.step("Initialize")
    m.variable("tips", "0")
    m.variable("volInPool", "0")
    m.file_open("fileLog", "strLog", [("source", "strSource", "string"),
                                      ("volume", "strVolume", "string"),
                                      ("cycle", "strCycle", "string"),
                                      ("poolAfter", "strPoolAfter", "string")],
                mode="write")
    m.file_open("file2", "strPicks", columns)
    with m.loop("pick", "picks"):
        m.file_read("file2")
        m.variable("dblVolume", "StrFVal(strVolume)")
        t07.well_to_position(m, "strSource", "posSource", "src")

        # a new tip for this source well, always
        m.variable("tips", "tips + 1")
        m.set_position("Tips1000_1", "tips")
        t07.one("TipPickUp", m, "Tips1000_1")

        # as few equal cycles as will hold the pick
        m.variable("cycles", "1")
        m.variable("volPerCycle", "dblVolume")
        with m.loop("intFit", str(MAX_CYCLES)):
            with m.if_then("volPerCycle > volTipMax"):
                m.variable("cycles", "cycles + 1")
                m.variable("volPerCycle", "dblVolume / cycles")

        with m.loop("intCycle", "cycles"):
            m.set_position("SourcePlate", "posSource")
            m.set_position("PoolPlate", "posPool")
            t07.one("Aspirate", m, "SourcePlate", volume="volPerCycle")
            t07.one("Dispense", m, "PoolPlate", volume="volPerCycle")
            m.variable("volInPool", "volInPool + volPerCycle")
            m.variable("strCycle", "IStr(intCycle)")
            m.variable("strPoolAfter", "FStr(volInPool)")
            m.file_write("fileLog")

        # the tip goes before the next source well is touched
        m.set_position("Waste", "1")
        t07.one("TipEject", m, "Waste")
    m.file_close("file2")

    # --------------------------------------------- the mix, on a tip of its own
    m.variable("tips", "tips + 1")
    m.set_position("Tips1000_1", "tips")
    t07.one("TipPickUp", m, "Tips1000_1")
    with m.loop("intMix", "mixCycles"):
        m.set_position("PoolPlate", "posPool")
        t07.one("Aspirate", m, "PoolPlate", volume="volMix")
        m.set_position("PoolPlate", "posPool")
        t07.one("Dispense", m, "PoolPlate", volume="volMix")
    m.variable("strSource", '"mix"')
    m.variable("strVolume", "FStr(volMix)")
    m.variable("strCycle", "IStr(mixCycles)")
    m.variable("strPoolAfter", "FStr(volInPool)")
    m.file_write("fileLog")
    m.file_close("fileLog")

    m.set_position("Waste", "1")
    eject = t07.one("TipEject", m, "Waste")
    m.on_abort.append(
        f'\tML_STAR._541143FC_7FA2_11D3_AD85_0004ACB1DCB2("{eject}"); // tip off')
    return m


# ------------------------------------------------------------- the checking
def volumes(rec: dict, step: str, labware: str) -> list[float]:
    out = []
    for t in rec["trace"]:
        if (t["status"] == "complete" and t["step"] and step in t["step"]
                and t["details"] and labware in t["details"]):
            found = UL.search(t["details"])
            if found:
                out.append(float(found.group(1)))
    return out


def check(rec: dict, want: dict) -> list[str]:
    bad = []
    if rec["state"] != "Finished":
        bad.append(f"the run ended {rec['state']}")
    errors = [t for t in rec["trace"] if "error" in t["status"]]
    if errors:
        bad.append(f"{len(errors)} error lines, first: {errors[0]['details'][:200]}")

    picked = sum(1 for t in rec["trace"] if t["status"] == "complete"
                 and t["step"] and "Tip Pick" in t["step"])
    ejected = sum(1 for t in rec["trace"] if t["status"] == "complete"
                  and t["step"] and "Tip Eject" in t["step"])
    if picked != want["tips"] or ejected != want["tips"]:
        bad.append(f"{picked} tips on and {ejected} off, expected {want['tips']} of each "
                   "(one per source well, plus the mix tip)")

    asp = volumes(rec, "Aspirate", "SourcePlate")
    if len(asp) != len(want["picks"]) or any(abs(a - b) > 0.05
                                             for a, b in zip(asp, want["picks"])):
        bad.append(f"picks {asp}\n       expected {want['picks']}")

    into = volumes(rec, "Dispense", "PoolPlate")
    pooled = [v for v in into if v not in want["mix"]] if want["mix"] else into
    # the mix dispenses land in the pool too; the pooled total is what is left
    total = sum(into) - sum(want["mix"])
    if abs(total - want["total"]) > 0.05:
        bad.append(f"{total:g} uL reached the pool, expected {want['total']:g} uL")
    if len(pooled) != len(want["picks"]):
        bad.append(f"{len(pooled)} dispenses into the pool, expected {len(want['picks'])}")

    mixed = volumes(rec, "Aspirate", "PoolPlate")
    if len(mixed) != MIX_CYCLES or any(abs(v - MIX_UL) > 0.05 for v in mixed):
        bad.append(f"the mix was {mixed}, expected {MIX_CYCLES} x {MIX_UL:g} uL")
    if MIX_UL >= want["total"]:
        bad.append("the mix is not smaller than the pool")
    if any(v > want["tip_max"] + 1e-9 or v < MIN_UL - 1e-9 for v in asp):
        bad.append(f"a pick is outside the tip's {want['tip_max']:g} uL range")
    if want["total"] > VESSEL_UL:
        bad.append("the pool is bigger than the vessel")
    return bad


def main() -> int:
    tip_max = SPLIT_TIP_UL if "--split" in sys.argv else TIP_MAX_UL
    label = "T16_Pooling_split" if "--split" in sys.argv else "T16_Pooling"
    # --overflow shrinks the vessel below the picks, to prove the method
    # refuses the pool instead of spilling it
    vessel = SMALL_VESSEL_UL if "--overflow" in sys.argv else VESSEL_UL
    if "--overflow" in sys.argv:
        label = "T16_Pooling_overflow"

    write_picks()
    broken = check_plan.check_plan(plan(tip_max))
    if broken:
        print("the plan breaks the playbook before a line is written:")
        for line in broken:
            print("  ", line)
        return len(broken)

    path = build(tip_max, vessel).write(hslgen.METHOD_DIR / "T16_Pooling")
    print("wrote", path, f"(tip {tip_max:g} uL)")
    if "--run" not in sys.argv:
        return 0

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.unlink(missing_ok=True)
    rec = venusrun.run(path, label=label)
    print(venusrun.summarise(rec))
    if "--overflow" in sys.argv:
        moved = [t for t in rec["trace"] if t["step"] and (
            "Aspirate" in t["step"] or "Tip Pick" in t["step"])]
        bad = []
        if rec["state"] == "Finished":
            bad.append("the run finished; it should have refused the pool")
        if moved:
            bad.append(f"{len(moved)} pipetting steps ran before the refusal")
        if LOG_FILE.exists():
            bad.append("a pool log was written for a pool that was refused")
        print(f"{'PASS' if not bad else 'FAIL'}: {TOTAL:g} uL into a "
              f"{vessel:g} uL vessel was refused before anything moved "
              f"(run {rec['state']})")
        for line in bad:
            print("     ", line)
        return len(bad)
    want = expected(tip_max) | {"tip_max": tip_max}
    bad = check(rec, want)
    if not LOG_FILE.exists():
        bad.append(f"the method wrote no {LOG_FILE.name}")
    print(f"{'PASS' if not bad else 'FAIL'}: {len(want['picks'])} picks from "
          f"{len(PICKS)} wells into one well, {want['total']:g} uL, on {want['tips']} tips")
    for line in bad:
        print("     ", line)
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
