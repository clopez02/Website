"""One read plate in the reader while the head prepares the next (Cyrus).

Two small scripts, called after each read plate is ready:

    out   wait for the read in progress, bring that plate back to its own place
    in    take the plate that is ready to the reader, and start its read

The wait counts from the start of the read, so the time spent pipetting comes off it.

The reader is a stand-in. EVOware's Sunrise and Magellan drivers are not switched on here,
their measuring software is not on this PC, and the RoMa has no taught path to the Sunrise.
So the plate goes to a carrier at the end of the deck, a timer is the read, and
mock_read.vbs makes the values up. The Sunrise reads 96 well plates only.
"""
from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path

from .dilution import stop_if
from .method import set_var
from .worktable import EvoError

MOCK_VBS = Path(__file__).with_name("mock_read.vbs")
FILES = ("MCA-reader-in.esc", "MCA-reader-out.esc")
GRID, SITE, CARRIER, PLATE = 64, 0, "MP 3Pos Flat", "96 Well Microplate"
#: EVOware refuses a move from a site it does not know a plate on, so the stand-in has one drawn on it
LAYOUT = {GRID: (96, [(PLATE, "Reader leave empty"), ("", ""), ("", "")])}
LOW, DEFAULT, HIGH = 60, 120, 300        # seconds. Cyrus: 1 to 5 minutes, by format and flashes
ABS = (0.1, 2.5)


def seconds(spec: dict) -> float:
    """0 when nothing is read."""
    given = spec.get("read_seconds")
    if given in (None, "", 0, False):
        return 0
    try:
        t = float(DEFAULT if given is True else given)
    except (TypeError, ValueError):
        raise EvoError("read_seconds must be a number of seconds.") from None
    if not LOW <= t <= HIGH:
        raise EvoError(f"A read takes {LOW} to {HIGH} seconds.")
    if int(spec.get("format", 384)) != 96:
        raise EvoError("The Sunrise reads 96 well plates only. Use format 96.")
    if spec.get("roma") is not True:
        raise EvoError("Only a RoMa can take a plate to the reader, and this deck has none.")
    return t


def _carry(source: str, source_site: str, dest: str, dest_site: str) -> str:
    return (f'Transfer_Rack("{source}","{dest}",1,0,0,0,0,"","{PLATE}","Narrow","","","{CARRIER}","","{CARRIER}",'
            f'"{source_site}","(Not defined)","{dest_site}");')


def in_steps() -> list[str]:
    return ['Comment("Take read plate nextPlate to the reader, and start its read");',
            'IfThen("nextPlate",2,"3");', set_var("inGrid", 46), set_var("inSite", "nextPlate-3"), "Else();",
            set_var("inGrid", 40), set_var("inSite", "nextPlate"), "EndIf();",
            _carry("inGrid", "inSite", str(GRID), str(SITE + 1)),
            'Comment("MOCK READ. A timer stands in for the reader. With a real one, its Measure step goes here");', 'StartTimer("1");',
            set_var("inPlate", "nextPlate"), set_var("inSample", "nextSample")]


def out_steps(folder: Path) -> list[str]:
    return ['Comment("If a plate is being read, wait for it and bring it back to its own place");', 'IfThen("inPlate",2,"0");',
            'WaitTimer("1","readSec");', _carry(str(GRID), str(SITE + 1), "inGrid", "inSite"),
            f'Execute_VBscript("{folder / MOCK_VBS.name}",0);',
            'IfThen("readOk",0,"1");', "Else();", 'Comment("The simulated readings were not saved");', "EndIf();",
            set_var("inPlate", 0), "Else();", "EndIf();"]


def settings_steps(output: Path) -> list[str]:
    return [f'Variable(readFolder,"{output}",0,"",0,1.000000,10.000000,1,2,0,0);',
            *(set_var(x, 0) for x in ("inPlate", "inSample", "inGrid", "inSite", "readOk")),
            *stop_if("readSec", "<", str(LOW), "the read time is too short")]


def swap(folder: Path, plate: int, sample: int) -> list[str]:
    a, b = (f'Subroutine("{folder / x}",0);' for x in FILES)
    return [f'Comment("Read Plate 96 {plate} is ready: swap it with the one in the reader");',
            set_var("nextPlate", plate), set_var("nextSample", sample), b, a]


def stand_in(values: dict) -> None:
    values["readOk"] = 1


def subs(folder: Path) -> dict[str, list[str]]:
    return {str(folder / FILES[0]): in_steps(), str(folder / FILES[1]): out_steps(folder)}


# ------------------------------------------------------------------ checking
_CARRY = re.compile(r"Transfer Labware '[^']+' from Grid (\d+), Site (\d+) \([^)]*\) to Grid (\d+), Site (\d+)")


def visits(path: Path) -> list[dict]:
    """Every stay in the reader, from EVOware's log: when the read began, when the plate left, and the head's steps in between."""
    out, now, clock = [], None, None
    for line in path.read_text(encoding="cp1252", errors="replace").splitlines():
        if m := re.match(r". (\d\d:\d\d:\d\d) ", line):
            clock = datetime.strptime(m[1], "%H:%M:%S")
        if m := _CARRY.search(line):
            a, b, c, d = map(int, m.groups())
            if c == GRID:
                now = {"from": (a, b), "began": None, "head": 0}
            elif a == GRID and now:
                now.update(to=(c, d), seconds=((clock - now.pop("began")).total_seconds() % 86400) if now["began"] else None)
                out.append(now)
                now = None
        elif now and re.search(r"Timer 1 started", line):
            now["began"] = clock
        elif now and now["began"] and re.search(r"MCA96: (Aspirate|Dispense|Mix) [\d.]", line):
            now["head"] += 1
    if now:
        out.append(now)
    return out


def check_visits(found: list[dict], homes: list[tuple[int, int]], read_sec: float) -> list[str]:
    """`homes`: grid and site, from 1, of each read plate in the order they are ready."""
    out = [] if [v["from"] for v in found] == homes else [f"plates went to the reader from {[v['from'] for v in found]}, not {homes}"]
    for n, v in enumerate(found, 1):
        if v.get("to") != v["from"]:
            out.append(f"read {n}: the plate from {v['from']} came back to {v.get('to')}")
        elif v["seconds"] is None or v["seconds"] < read_sec - 1:        # the log's clock shows whole seconds
            out.append(f"read {n}: {v['seconds']} s, not {read_sec:g}")
        if n < len(found) and not v["head"]:
            out.append(f"read {n}: nothing was pipetted while it was read")
    return out


def check_readings(files: list[Path], reads: dict[str, list[str]]) -> list[str]:
    """One file for each read plate, 96 values in range, and replicates that agree."""
    out, seen = [], {}
    for path in files:
        with path.open(encoding="ascii", newline="") as f:
            rows = list(csv.DictReader(f))
        plates = {(r["sample_plate"], r["read_plate"]) for r in rows}
        if len(plates) != 1 or len({r["well"] for r in rows}) != 96:
            out.append(f"{path.name}: not one value for each of 96 wells")
            continue
        s, r = plates.pop()
        if (s, r) in seen:
            out.append(f"{path.name}: read plate {r} has two files")
        seen[s, r] = {x["well"]: float(x["simulated_abs"]) for x in rows}
        if not all(ABS[0] <= v <= ABS[1] for v in seen[s, r].values()):
            out.append(f"{path.name}: a value is outside {ABS[0]} to {ABS[1]}")
    want = {(a.split()[-1], b.split()[-1]) for a, bs in reads.items() for b in bs}
    if set(seen) != want:
        out.append(f"files for (sample plate, read plate) {sorted(seen)}, not {sorted(want)}")
    for a in {s for s, _ in seen}:
        same = [v for (s, _), v in seen.items() if s == a]
        if any(max(x[w] for x in same) > 1.03 * min(x[w] for x in same) for w in same[0]):
            out.append(f"sample plate {a}: replicates do not agree")
    return out
