"""Task 15: a run of UV plates, with the arm never waiting on the reader.

Cyrus, 2026-12-31, for every platform: make the UV plates from the dilution
set-ups, carry each one to the reader, prepare the next while that one reads,
bring it back, and go round again. There is no reader on this machine, so the
read is a timer of one to five minutes and the absorbances are made up, from
0.1 to 2.5. Normalization is not part of this task.

The point of the task is the overlap. A method that reads and then prepares
leaves the arm standing for minutes at a time; this one starts the timer and
goes straight on to the next plate, so the only waiting left is whatever is
still on the clock when the pipetting is done. The trace proves it: every
read has pipetting inside it, and the checker fails if it does not.

    python t15_uvreads.py               # write the method, 2 minute read
    python t15_uvreads.py --run         # write it, then run and check it
    python t15_uvreads.py --run --fast  # the same with a 20 second read
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime
from pathlib import Path

import hslnative
import t09_native as t09
import venusrun

FILES = t09.METHOD_DIR / "modules"
PLATES = 3
SAMPLES = 384                 # the head fills the whole plate in one go
TOTAL_UV_UL = 200.0
FACTOR = 40.0
READ_SECONDS = 120            # inside Cyrus's one to five minutes
FAST_SECONDS = 20             # a short read, for a quick check
OD_MIN, OD_MAX, OD_STEP = 0.1, 2.5, 0.1

SOURCES = {n: f"MP0{n}" for n in range(1, PLATES + 1)}
UV = {n: f"UV_OD_0{n}" for n in range(1, PLATES + 1)}
READER = "OD_Active"          # the site the plate is read at


def od_for(plate: int, well: int) -> float:
    """A made-up absorbance, the same every run so a check can rely on it.

    Not a measurement and not pretending to be one: it only has to land in
    the range a plate reader would give back.
    """
    steps = int(round((OD_MAX - OD_MIN) / OD_STEP)) + 1
    return round(OD_MIN + ((plate * 7 + well * 13) % steps) * OD_STEP, 2)


def readings_file(plate: int) -> Path:
    return FILES / f"readings-plate{plate}.csv"


# The run's own clock. Submethod calls and timers leave no trace line, so
# the method writes down when each read began and ended and when each plate
# was filled; that file is what proves the arm worked through the reads.
TIMELINE = FILES / "timeline.csv"


def build(read_seconds: int = READ_SECONDS) -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T15_UVReads", t09.WORKCELL)
    m.libs.append("HSLStrLib.hsl")
    m.decls.append("timer tmrRead;")

    # the read itself: start the clock, and later wait out whatever is left
    m.submethod("StartRead", "variable& seconds",
                ["tmrRead.SetTimer(seconds, hslTrue);"])
    m.submethod("WaitRead", "", ["tmrRead.WaitTimer(0, 0);"])
    # one absorbance, by the same formula as the Python above
    m.submethod("ReadWell", "variable& plate, variable& well, variable& od",
                ["steps = 25;",
                 # both sides are integers, and HSL integer division truncates, so
                 # this is the remainder; there is no modulo operator
                 "od = 0.1 + ((plate * 7 + well * 13) - "
                 "(plate * 7 + well * 13) / steps * steps) * 0.1;"],
                locals_=["steps"])

    # SETTINGS.
    m.variable("plates", f"{PLATES}")
    m.variable("samples", f"{SAMPLES}")
    m.variable("readSeconds", f"{read_seconds}")
    m.variable("volTotalUV", f"{TOTAL_UV_UL}")
    m.variable("dilutionFactor", f"{FACTOR}")
    m.variable("volStroke", f"{t09.STROKE_UL}")
    m.variable("volSample", "volTotalUV / dilutionFactor")
    m.variable("volBuffer", "volTotalUV - volSample")

    # how many strokes of the head each of the two liquids needs
    for name, source in (("Sample", "volSample"), ("Buffer", "volBuffer")):
        m.variable(f"strokes{name}", "1")
        m.variable(f"per{name}", source)
        with m.loop(f"fit{name}", str(t09.MAX_STROKES)):
            with m.if_then(f"per{name} > volStroke"):
                m.variable(f"strokes{name}", f"strokes{name} + 1")
                m.variable(f"per{name}", f"{source} / strokes{name}")

    m.variable("strTimeline", '"' + str(TIMELINE).replace("\\", "\\\\") + '"')
    m.variable("strEvent", '""')
    m.variable("strAt", '""')
    m.file_open("fileLog", "strTimeline",
                [("event", "strEvent", "string"), ("at", "strAt", "string")],
                mode="write")

    def mark(event: str) -> None:
        """One line in the timeline, with the clock as the method sees it."""
        m.variable("strEvent", f'"{event}"')
        m.variable("strAt", 'GetTime("%H:%M:%S")')
        m.file_write("fileLog")

    m.step("Initialize")

    def fill(plate: int) -> None:
        """Buffer then sample into this plate, with the 384 head."""
        # a 384 pick-up empties a whole rack, so each plate takes its own
        rack = f"Tips384_{plate}"
        m.set_position(rack, "1")
        m.step_demo("Head384TipPickUp", {t09.TIPS: f"ML_STAR.{rack}"})
        for name, where in (("Buffer", "Phosphate_Trough"), ("Sample", SOURCES[plate])):
            with m.loop(f"stroke{name}{plate}", f"strokes{name}"):
                m.set_position(where, "1")
                m.set_position(UV[plate], "1")
                m.step_demo("Head384Aspirate", {t09.SOURCE_PLATE: f"ML_STAR.{where}"},
                            volume=f"per{name}")
                m.step_demo("Head384Dispense", {t09.UV_PLATE: f"ML_STAR.{UV[plate]}"},
                            volume=f"per{name}")
        m.step_demo("Head384TipEject")

    def carry(plate: int, to_reader: bool) -> None:
        """The iSWAP, between the plate's own site and the reader.

        The step VENUS wrote carries UV_OD_01 to OD_Active, so both ends have
        to be named, not just the target: a transport whose source is still
        the old plate's site reaches for a plate that is not there.
        Swapping the two means going through a placeholder, because the
        replacements are made one after another.
        """
        if to_reader:
            m.step_demo("iSWAPTransport",
                        {t09.UV_PLATE: f"ML_STAR.{UV[plate]}"},
                        values={"3ParkISwapAfterUse": "1"})
        else:
            m.step_demo("iSWAPTransport",
                        {t09.UV_PLATE: "ML_STAR.PlateComingBack",
                         t09.ACTIVE: f"ML_STAR.{UV[plate]}",
                         "ML_STAR.PlateComingBack": f"ML_STAR.{READER}"},
                        values={"3ParkISwapAfterUse": "1"})

    def record(plate: int) -> None:
        """The reader's file for this plate, written a well at a time."""
        path = '"' + str(readings_file(plate)).replace("\\", "\\\\") + '"'
        m.variable("strOut", path)
        m.variable("strWell", '""')
        m.variable("dblOd", "0.0")
        m.file_open(f"fileOut{plate}", "strOut",
                    [("well", "strWell", "string"), ("od", "dblOd", "float"),
                     ("dilutionFactor", "dilutionFactor", "float")], mode="write")
        m.variable("strLetters", '"ABCDEFGHIJKLMNOP"')
        with m.loop(f"well{plate}", "samples"):
            m.variable("intRow",
                       f"well{plate} - (well{plate} - 1) / 16 * 16")
            m.variable("intCol", f"(well{plate} - 1) / 16 + 1")
            m.variable("strWell", "StrMid(strLetters, intRow - 1, 1) + IStr(intCol)")
            m.call(f"ReadWell(plate{plate}, well{plate}, dblOd);",
                   "the reader's value for this well")
            m.file_write(f"fileOut{plate}")
        m.file_close(f"fileOut{plate}")

    # ---- the pipeline. Prepare one, send it to be read, prepare the next
    # while it reads, then take the reading and bring the plate home.
    for plate in range(1, PLATES + 1):
        m.variable(f"plate{plate}", str(plate))
    mark("fill 1 start")
    fill(1)
    mark("fill 1 end")
    carry(1, to_reader=True)
    m.call("StartRead(readSeconds);", "the reader starts on plate 1")
    mark("read 1 start")

    for plate in range(2, PLATES + 1):
        mark(f"fill {plate} start")
        fill(plate)                       # this is the overlap
        mark(f"fill {plate} end")
        m.call("WaitRead();", f"whatever is left of plate {plate - 1}'s read")
        mark(f"read {plate - 1} end")
        record(plate - 1)
        carry(plate - 1, to_reader=False)
        carry(plate, to_reader=True)
        m.call("StartRead(readSeconds);", f"the reader starts on plate {plate}")
        mark(f"read {plate} start")

    m.call("WaitRead();", f"whatever is left of plate {PLATES}'s read")
    mark(f"read {PLATES} end")
    record(PLATES)
    carry(PLATES, to_reader=False)
    m.file_close("fileLog")

    eject = m.step_demo("Head384TipEject")
    m.on_abort.append(
        f'\tML_STAR._F80572BC_ED64_4dc5_8D51_2BB7EA308DCD("{eject}"); // tips off')
    return m


def timeline() -> dict[str, datetime]:
    """What the method wrote down, as clock times."""
    out = {}
    for row in csv.DictReader(TIMELINE.open(encoding="ascii")):
        out[row["event"].strip('"')] = datetime.strptime(row["at"].strip('"'), "%H:%M:%S")
    return out


def check(rec: dict, seconds: int) -> int:
    """Did every read have pipetting inside it, and are the files right?"""
    bad = []
    if rec["state"] != "Finished":
        bad.append(f"the run ended {rec['state']}")

    places = [(t["details"] or "").strip("> :") for t in rec["trace"]
              if t["status"] == "complete" and t["step"] and "Place Plate" in t["step"]]
    want = []
    for plate in range(1, PLATES + 1):
        want += [READER, UV[plate]]
    if places != want:
        bad.append(f"the iSWAP placed {places}, expected {want}")

    for plate in range(1, PLATES + 1):
        path = readings_file(plate)
        if not path.exists():
            bad.append(f"plate {plate} has no readings file")
            continue
        rows = list(csv.DictReader(path.open(encoding="ascii")))
        if len(rows) != SAMPLES:
            bad.append(f"plate {plate} has {len(rows)} readings, expected {SAMPLES}")
            continue
        off = [r for n, r in enumerate(rows, start=1)
               if abs(float(r["od"]) - od_for(plate, n)) > 0.001]
        if off:
            bad.append(f"plate {plate}: {len(off)} readings are not what the formula says")
        outside = [r for r in rows
                   if not OD_MIN - 1e-9 <= float(r["od"]) <= OD_MAX + 1e-9]
        if outside:
            bad.append(f"plate {plate}: {len(outside)} readings outside {OD_MIN} to {OD_MAX}")

    # the overlap: the next plate must be filled while this one is being read
    overlapped, idle = 0, 0.0
    if not TIMELINE.exists():
        bad.append("the method wrote no timeline")
    else:
        t = timeline()
        for plate in range(1, PLATES + 1):
            began, ended = t.get(f"read {plate} start"), t.get(f"read {plate} end")
            if not began or not ended:
                bad.append(f"plate {plate}'s read is not in the timeline")
                continue
            busy = 0.0
            nxt = t.get(f"fill {plate + 1} start"), t.get(f"fill {plate + 1} end")
            if all(nxt):
                busy = (min(ended, nxt[1]) - max(began, nxt[0])).total_seconds()
            read_for = (ended - began).total_seconds()
            if busy > 0:
                overlapped += 1
            idle += max(0.0, read_for - max(0.0, busy))
            print(f"      read {plate}: {read_for:.0f} s, arm busy for {max(busy, 0):.0f} s")
        if overlapped < PLATES - 1:
            bad.append(f"only {overlapped} of the first {PLATES - 1} reads had the arm working")

    print(f"{'PASS' if not bad else 'FAIL'}: {len(places) // 2} plates read, "
          f"{overlapped} reads with the arm busy, {idle:.0f} s of waiting in all")
    for line in bad:
        print("     ", line)
    return len(bad)


def main() -> int:
    FILES.mkdir(parents=True, exist_ok=True)
    seconds = FAST_SECONDS if "--fast" in sys.argv else READ_SECONDS
    path = build(seconds).write(t09.METHOD_DIR / "T15_UVReads")
    print("wrote", path, f"(read {seconds} s)")
    if "--run" not in sys.argv:
        return 0
    # only now: a run that leaves last run's files behind proves nothing
    for plate in range(1, PLATES + 1):
        readings_file(plate).unlink(missing_ok=True)
    TIMELINE.unlink(missing_ok=True)
    rec = venusrun.run(path,
                       label="T15_UVReads" + ("_fast" if "--fast" in sys.argv else ""),
                       timeout_s=1800)
    print(venusrun.summarise(rec))
    return check(rec, seconds)


if __name__ == "__main__":
    sys.exit(main())
