"""Did the plate reading run do what the plan said -- and did it overlap?

Task 13's point is a pipeline, so the interesting claim is a *temporal*
one that no earlier check in this repository makes: the prep of the next
plate happened **while** the current plate was being read. A run that
read each plate and then prepped the next would satisfy every ordering
check and would be exactly the thing the task exists to avoid.

Usage::

    python examples/task13_check.py --deck=deck-big.txt
    python examples/task13_check.py --deck=deck-big.txt --log=...  --method=...

Exit code 0 means every claim held.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import protocol as P      # noqa: E402
import runlog             # noqa: E402

SCRIPT = Path(r"C:\MethodManager4\Workspaces\LO5042\Scripts\AGENT_Protocol.cs")
DRIVER = "AGENT Task11 Driver.met"

#: ``Gripper source plate XY coordinates: -443.4 mm, 1.3 mm.``
_XY = re.compile(r"Gripper (source|destination) plate XY coordinates: "
                 r"(-?[\d.]+) mm, (-?[\d.]+) mm")


def gripper_moves(run) -> list[tuple[tuple[float, float],
                                     tuple[float, float]]]:
    """Every completed move, as ``(source xy, destination xy)``.

    The coordinates, not the location names: MM4's gripper lines carry
    millimetres and never say ``Loc_49``. That is a feature here --
    coordinates come from the worktable rather than from the comment the
    method wrote about itself, so a plate going back to the wrong slot
    shows up even if every comment claims otherwise.
    """
    moves, source = [], None
    for line in run.lines:
        hit = _XY.search(line)
        if not hit:
            continue
        where = (float(hit.group(2)), float(hit.group(3)))
        if hit.group(1) == "source":
            source = where
        elif source is not None:
            moves.append((source, where))
            source = None
    return moves


def reads(run) -> list[tuple[int, list[float]]]:
    """``(slot, 96 values)`` for each read the script reported."""
    out = []
    for line in run.lines:
        hit = re.search(r"AGENT_Protocol read slot=(\d+).*GENERATED abs=(\S+)",
                        line)
        if hit:
            out.append((int(hit.group(1)),
                        [float(v) for v in hit.group(2).split("+")]))
    return out


def check(deck: str, log_text: str, method: str) -> list[str]:
    library = P.read_csharp(str(SCRIPT))
    here = Path(__file__).parent
    batch = P.read_deck(str(here / deck), library)
    queue = [s for s, protocol in enumerate(batch) if protocol is not None]

    run = runlog.whole_run(log_text, method)
    bad: list[str] = []

    if not run.succeeded:
        bad.append(f"the run did not succeed: {run.failure or 'no summary'}; "
                   f"{len(run.failed_steps)} failed step(s)")

    # 1. Every live slot was read, in slot order, once.
    got = [slot for slot, _ in reads(run)]
    if got != queue:
        bad.append(f"read slots {got}, expected {queue}")

    # 2. The values are the ones Python predicts from the same seed. This
    #    is what makes "generated" checkable rather than decorative: two
    #    implementations of one generator, compared through a run.
    for slot, values in reads(run):
        wanted = P.absorbances(slot)
        if values != wanted:
            first = next(i for i, (a, b) in enumerate(zip(values, wanted))
                         if a != b)
            bad.append(f"slot {slot} well {first + 1}: read {values[first]}, "
                       f"expected {wanted[first]}")
            break
        if not all(P.ABS_MIN <= v <= P.ABS_MAX for v in values):
            bad.append(f"slot {slot} reported a value outside "
                       f"{P.ABS_MIN}-{P.ABS_MAX} abs")

    # 3. One plate in the reader at a time: between any two plates going
    #    in, a read has to have finished.
    order = [line for _, line in
             runlog.timeline(run, r"-> reader |AGENT_Protocol read slot=")]
    pending = 0
    for line in order:
        pending += 1 if "-> reader" in line else -1
        if pending > 1:
            bad.append("two plates were in the reader at once")
            break

    # 4. The deck ends as it started, proved by coordinates rather than
    #    by the method's own commentary. Every location that gave a plate
    #    up got one back: as a multiset, the sources equal the
    #    destinations. A plate left in the reader, or put back on the
    #    wrong slot, unbalances it.
    from collections import Counter
    moves = gripper_moves(run)
    sources = Counter(source for source, _ in moves)
    dests = Counter(dest for _, dest in moves)
    if sources != dests:
        stranded = [xy for xy in (dests - sources)]
        emptied = [xy for xy in (sources - dests)]
        bad.append(f"the deck did not end as it started: {len(emptied)} "
                   f"location(s) left empty {emptied}, {len(stranded)} "
                   f"holding something extra {stranded}")

    #    And there was exactly one reader: the plates that went in all
    #    went to the same coordinate, once per read.
    if moves:
        into_reader = Counter(dest for _, dest in moves).most_common(1)
        if into_reader and into_reader[0][1] < len(queue):
            bad.append(f"no single destination received {len(queue)} "
                       f"plates, so there was no one reader")

    # 5. THE CLAIM. Each prep fell inside the read it was supposed to
    #    overlap: after the read's sub started, before that read reported.
    starts = runlog.timeline(run, r"-> reader ")
    done = runlog.timeline(run, r"AGENT_Protocol read slot=")
    preps = runlog.timeline(run, r"AGENT prep ")
    if len(preps) != max(len(queue) - 1, 0):
        bad.append(f"{len(preps)} prep(s), expected {max(len(queue) - 1, 0)}")
    for i, (when, line) in enumerate(preps):
        if i >= len(starts) or i >= len(done):
            break
        if not starts[i][0] <= when <= done[i][0]:
            bad.append(f"prep {i + 1} did not happen during read {i + 1}: "
                       f"{when:%H:%M:%S.%f} is outside "
                       f"{starts[i][0]:%H:%M:%S.%f}-{done[i][0]:%H:%M:%S.%f}")

    # 6. Nothing is left in the reader, and the tips went back.
    if run.comments() and "back on the deck" not in run.comments()[-1]:
        bad.append(f"the run did not finish tidy: {run.comments()[-1]!r}")

    return bad


def main(argv: list[str]) -> int:
    deck, log_file, method = "deck-big.txt", None, DRIVER
    for arg in argv:
        if arg.startswith("--deck="):
            deck = arg.split("=", 1)[1]
        elif arg.startswith("--log="):
            log_file = arg.split("=", 1)[1]
        elif arg.startswith("--method="):
            method = arg.split("=", 1)[1]
    path = log_file or runlog.newest_log()
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    bad = check(deck, text, method)
    for line in bad:
        print(" ", line)
    print("ok" if not bad else f"{len(bad)} problem(s)")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
