"""Task 0 - find out which channels can reach which wells, by trying it in simulation.

Cyrus's point: tips 7-8 may not reach A1 of a plate at the rear of a carrier, and
tips 1-2 may not reach H1 of a plate at the front. Rather than guess, this walks
one channel at a time to the corner wells of both plates and lets the instrument
say no. Every step is set to CONTINUE on error, so a refused move is recorded
instead of ending the run.

    python t00_reach_map.py

Writes examples/00-practice-deck/reach-map.csv: one row per channel/labware/well,
reach = yes or no, with the instrument's own words when it is no.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hslgen                                        # noqa: E402
import venusrun                                      # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "examples" / "00-practice-deck"
#: Corner wells of a 96 plate, as sequence positions. The sequence runs down each
#: column: A1=1, H1=8, A12=89, H12=96.
WELLS = {"A1": 1, "H1": 8, "A12": 89, "H12": 96}
PLATES = ["PlateRear", "PlateFront"]
CHANNELS = [1, 2, 7, 8]
PROBE_UL = 20.0


def build(out_dir: Path) -> tuple[Path, list[dict]]:
    """One probe per channel per corner well, then a whole column on all 8 channels.

    A channel in pattern mode visits `current position + channel - 1`, so to put
    channel 7 on A1 the sequence would have to sit 6 positions before A1, which does
    not exist. Those probes are left out rather than faked, and the column probes
    below are what shows whether the arm can span a whole column at each plate.
    """
    m = hslgen.Method("T00_ReachMap")
    m.initialize()
    probes = []
    for plate in PLATES:
        for well, pos in WELLS.items():
            for ch in CHANNELS:
                start = pos - (ch - 1)
                if start < 1:
                    probes.append({"seq": None, "channel": ch, "labware": plate,
                                   "well": well, "pattern": hslgen.pattern(ch)})
                    continue
                pat = hslgen.pattern(ch)
                m.trace(f"PROBE|channel={ch}|labware={plate}|well={well}")
                m.tip_pickup("Tips1000_1", pat, on_error=hslgen.CONTINUE)
                asp = m.aspirate(plate, PROBE_UL, pat, position=start,
                                 on_error=hslgen.CONTINUE)
                m.dispense(plate, PROBE_UL, pat, position=start, on_error=hslgen.CONTINUE)
                m.tip_eject(pat, on_error=hslgen.CONTINUE)
                probes.append({"seq": asp, "channel": ch, "labware": plate,
                               "well": well, "pattern": pat})
        for col, first in (("1", 1), ("12", 89)):
            pat = hslgen.first_n(8)
            m.trace(f"PROBE|channel=all 8|labware={plate}|well=column {col}")
            m.tip_pickup("Tips1000_1", pat, on_error=hslgen.CONTINUE)
            asp = m.aspirate(plate, PROBE_UL, pat, position=first, on_error=hslgen.CONTINUE)
            m.dispense(plate, PROBE_UL, pat, position=first, on_error=hslgen.CONTINUE)
            m.tip_eject(pat, on_error=hslgen.CONTINUE)
            probes.append({"seq": asp, "channel": "all 8", "labware": plate,
                           "well": f"column {col} (A-H)", "pattern": pat})
    return m.write(out_dir), probes


def report(run: dict, probes: list[dict]) -> list[dict]:
    """For each probe, did the aspirate step report the move or an error?"""
    by_seq: dict[int, list[dict]] = {}
    cur = None
    for line in run["trace"]:
        rec = (line["source"] == "USER") and hslgen_record(line["details"])
        if rec and rec[0] == "MOVE":
            cur = int(rec[1]["seq"])
            by_seq[cur] = []
        elif rec and rec[0] == "DONE":
            cur = None
        elif cur is not None:
            by_seq[cur].append(line)
    rows = []
    for p in probes:
        if p["seq"] is None:
            rows.append({**p, "reach": "not addressable", "note":
                         "a channel visits position + channel - 1, so this channel "
                         "cannot be put on this well by any sequence position"})
            continue
        lines = by_seq.get(p["seq"], [])
        err = next((l for l in lines if "error" in l["status"]), None)
        wanted = ([p["channel"]] if isinstance(p["channel"], int) else list(range(1, 9)))
        moved = [ch for ch in wanted
                 if any(f"channel {ch}:" in l["details"] and "complete" in l["status"]
                        for l in lines)]
        if err:
            reach, note = "no", re.sub(r"\s+", " ", err["details"])[:220]
        elif len(moved) == len(wanted):
            reach, note = "yes", ""
        elif moved:
            reach, note = "partly", f"only channels {moved} moved"
        else:
            reach, note = "no", "the instrument reported no movement and no error"
        rows.append({**p, "reach": reach, "note": note})
    return rows


def hslgen_record(details: str):
    m = re.match(r"^AGENT\|([A-Z]+)\|(.*)$", details.strip())
    if not m:
        return None
    return m[1], dict(part.split("=", 1) for part in m[2].split("|") if "=" in part)


def main() -> int:
    hsl, probes = build(venusrun.METHOD_DIR)
    run = venusrun.run(hsl, label="T00_ReachMap")
    rows = report(run, probes)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "reach-map.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["labware", "well", "channel", "pattern", "reach", "note", "seq"])
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if r["reach"] != "yes"]
    print(f"{len(rows)} probes, {len(bad)} not a clean reach -> {OUT / 'reach-map.csv'}")
    for r in bad:
        print(f"  {r['labware']} {r['well']} channel {r['channel']}: {r['reach']} {r['note'][:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
