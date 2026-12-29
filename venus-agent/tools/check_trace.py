"""Reconcile a simulation trace against what the method said it would do.

The method writes `AGENT|MOVE|...` before each step and `AGENT|DONE|seq=n` after
it. Between those two lines the instrument reports what it actually did, one line
per step, with a `> channel N: <labware>, <position>[, <volume> uL]` clause per
channel. This compares the two, channel by channel, and fails on any mismatch.

    python check_trace.py T02_OneChannel

Nothing here looks at a trace and decides it "looks right": every expected row
has to be matched by a channel clause, and every channel clause by an expected
row. A method that moves a channel the expectations do not mention fails too.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = ROOT / "expected"
RUNS = ROOT / "runs"

#: "> channel 3: PlateRear, C1, 50.0 uL"  /  "> channel 1: Tips1000_1, 1".
#: Single steps separate the clauses with ", ", the Ex steps with a space alone.
CLAUSE = re.compile(r">\s*channel\s*(?P<ch>\d+):\s*(?P<labware>[^,>]+?),\s*(?P<pos>[^,>]*?)"
                    r"(?:,\s*(?P<vol>[\d.]+)\s*uL)?\s*(?=$|,?\s*>)")
RECORD = re.compile(r"^AGENT\|(?P<kind>[A-Z]+)\|(?P<rest>.*)$")


def record(details: str) -> dict | None:
    m = RECORD.match(details.strip())
    if not m:
        return None
    out = {"_kind": m["kind"]}
    for part in m["rest"].split("|"):
        k, sep, v = part.partition("=")
        if sep:
            out[k] = v
    return out


def windows(trace: list[dict]) -> list[tuple[int, bool, list[dict]]]:
    """Every pass through a step, in the order it happened: (seq, finished, lines).

    A step inside a loop appears once per pass with the same seq, so these are kept
    as a list rather than keyed by seq.
    """
    out: list[tuple[int, bool, list[dict]]] = []
    cur: list[dict] | None = None
    for line in trace:
        rec = record(line["details"]) if line["source"] == "USER" else None
        if rec and rec["_kind"] == "MOVE":
            cur = []
            out.append((int(rec["seq"]), False, cur))
        elif rec and rec["_kind"] == "DONE":
            if out and cur is not None:
                out[-1] = (out[-1][0], True, cur)
            cur = None
        elif cur is not None and line["source"] not in ("USER", "SYSTEM", ""):
            cur.append(line)
    return out


def clauses(lines: list[dict]) -> list[dict]:
    found = []
    for line in lines:
        if "complete" not in line["status"]:
            continue
        for m in CLAUSE.finditer(line["details"]):
            found.append({"channel": int(m["ch"]), "labware": m["labware"].strip(),
                          "position": m["pos"].strip(),
                          "volume_ul": float(m["vol"]) if m["vol"] else None,
                          "step": line["step"]})
    return found


def check(name: str) -> tuple[bool, list[str]]:
    expected = json.loads((EXPECTED / f"{name}.json").read_text(encoding="utf-8"))
    run = json.loads((RUNS / f"{name}.json").read_text(encoding="utf-8"))
    problems: list[str] = []

    if not run.get("ok"):
        problems.append(f"run state was {run.get('state')!r}, not Finished")
    for line in run["trace"]:
        if "error" in line["status"]:
            problems.append(f"error line: {line['details'][:200]}")

    # No tip may be picked up twice in a run: a used tip is contamination, and a
    # sequence that does not advance is the easy way to get one.
    used: dict[tuple[str, str], int] = {}
    for line in run["trace"]:
        if "Tip Pick Up" in line["step"] and "complete" in line["status"]:
            for m in CLAUSE.finditer(line["details"]):
                key = (m["labware"].strip(), m["pos"].strip())
                used[key] = used.get(key, 0) + 1
    for (rack, pos), n in sorted(used.items()):
        if n > 1:
            problems.append(f"tip {rack} {pos} was picked up {n} times")

    seen = windows(run["trace"])
    if len(seen) != len(expected["steps"]):
        problems.append(f"the method took {len(seen)} steps, {len(expected['steps'])} were expected")

    for step, (seq, finished, lines) in zip(expected["steps"], seen):
        n = step["seq"]
        if seq != n:
            problems.append(f"expected step {n} ({step['op']}) here, the method ran step {seq}")
            continue
        if not finished:
            problems.append(f"step {n} ({step['op']}) never finished")
            continue
        want = step.get("per_channel")
        if not want:
            continue
        by_channel = {c["channel"]: c for c in clauses(lines)}
        where0 = f"step {n} ({step['op']})"
        if any(k in step for k in ("col", "i", "n")):
            where0 += " pass " + ", ".join(f"{k}={step[k]}" for k in ("col", "i", "n") if k in step)
        for row in want:
            actual = by_channel.pop(row["channel"], None)
            where = f"{where0} channel {row['channel']}"
            if actual is None:
                problems.append(f"{where}: the instrument reported no movement")
                continue
            if actual["labware"] != row["labware"]:
                problems.append(f"{where}: labware {actual['labware']!r}, expected {row['labware']!r}")
            if str(actual["position"]) != str(row["position"]):
                problems.append(f"{where}: position {actual['position']!r}, expected {row['position']!r}")
            if row.get("volume_ul") not in (None, "", "per_channel"):
                want_v = float(row["volume_ul"])
                if actual["volume_ul"] is None or abs(actual["volume_ul"] - want_v) > 0.005:
                    problems.append(f"{where}: volume {actual['volume_ul']}, expected {want_v}")
        for ch, extra in by_channel.items():
            problems.append(f"{where0} channel {ch}: moved to {extra['labware']} "
                            f"{extra['position']}, which was not expected")
    return not problems, problems


def main(names: list[str]) -> int:
    bad = 0
    for name in names:
        ok, problems = check(name)
        print(f"{name}: {'PASS' if ok else 'FAIL'}")
        for p in problems[:25]:
            print(f"  - {p}")
        bad += 0 if ok else 1
    return bad


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
