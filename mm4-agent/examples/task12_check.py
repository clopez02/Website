"""Check a driver run against what the protocols say should have happened.

Nothing here reads the log by eye. The expectations all come from
``protocol.walk``, which is also what the generator builds the method
from, so the only way for them to agree wrongly is for the protocols
themselves to be wrong -- and those are Cyrus's, written out in the C#
library.

    python examples/task12_check.py --deck=deck-big.txt

What it compares, in order of how much it would hurt to get wrong:

* the run succeeded, by the summary line and no failed step;
* every ``(source, destination)`` visit, **in order** -- one per pass,
  so a split that dropped a tipful shows up as a short sequence rather
  than as a volume that is merely wrong;
* the volume of every aspirate, against the split;
* how many times tips were loaded, which is the reuse.

Exits 0 when all of it holds and 1 naming the first thing that did not.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import protocol as P        # noqa: E402
import runlog               # noqa: E402

SCRIPTS = Path(r"C:\MethodManager4\Workspaces\LO5042\Scripts")
METHOD = "AGENT Task11 Driver.met"


def check(deck_file: str = "deck-big.txt", method: str = METHOD,
          log: str | None = None) -> list[str]:
    library = P.read_csharp(str(SCRIPTS / "AGENT_Protocol.cs"))
    batch = P.read_deck(str(Path(__file__).parent / deck_file), library)

    # MM4 opens a new log per session, so the newest file is empty until
    # something has run in the session now open. --log names an older
    # one, which is how a run can be re-checked after MM4 restarts.
    with open(log or runlog.newest_log(), encoding="utf-8",
               errors="replace") as handle:
        run = runlog.whole_run(handle.read(), method)
    problems = []

    if not run.succeeded:
        problems.append(
            f"the run did not succeed: {run.completed_methods} of "
            f"{run.total_methods} completed, "
            f"{len(run.failed_steps)} failed step(s)"
            + (f", first {run.failed_steps[0].command} at "
               f"[{run.failed_steps[0].index}]" if run.failed_steps else ""))

    # Only the parent's own pipetting. A vacuum submethod does none, so
    # anything here belongs to the driver.
    wanted = P.expected_transfers(batch)
    got = [(plate, action) for action, plate, _, _ in run.visits()]
    pairs = []
    for i in range(0, len(got) - 1, 2):
        (src, a), (dst, b) = got[i], got[i + 1]
        if (a, b) != ("Aspirate", "Dispense"):
            problems.append(
                f"visit {i}: {a} then {b}, not an aspirate followed by a "
                f"dispense -- the pass loop is interleaving them")
            break
        pairs.append((src, dst))

    if pairs != wanted:
        problems.append(
            f"{len(pairs)} transfer(s), expected {len(wanted)}"
            + _first_difference(pairs, wanted))

    volumes = [sorted(set(channels.values()))
               for action, channels in run.pipetting() if action == "Aspirate"]
    flat = [v[0] if len(v) == 1 else v for v in volumes]
    expected_volumes = P.expected_pass_volumes(batch)
    if flat != expected_volumes:
        problems.append(
            f"{len(flat)} aspirate volume(s), expected "
            f"{len(expected_volumes)}" + _first_difference(
                flat, expected_volumes))

    loads = sum(1 for e in run.started_steps if e.command == "Load Tips(VVP96)")
    expected_loads = P.expected_tip_loads(batch)
    if loads != expected_loads:
        problems.append(
            f"{loads} tip load(s), expected {expected_loads}. Fewer means "
            f"a reagent change reused tips it should not have; more means "
            f"the passes are throwing tips away between them")

    ejects = sum(1 for e in run.started_steps
                 if e.command == "Eject Tips(VVP96)")
    if ejects != loads:
        problems.append(
            f"{loads} load(s) against {ejects} eject(s): the head does not "
            f"end empty, so the instrument is not left initialised")

    return problems


def _first_difference(got, wanted) -> str:
    for i, (a, b) in enumerate(zip(got, wanted)):
        if a != b:
            return f"; first difference at {i}: got {a!r}, wanted {b!r}"
    return ""


if __name__ == "__main__":
    deck = next((a.split("=", 1)[1] for a in sys.argv[1:]
                 if a.startswith("--deck=")), "deck-big.txt")
    log = next((a.split("=", 1)[1] for a in sys.argv[1:]
                if a.startswith("--log=")), None)
    # --method is for check 5: MM4 will not Save As over the method it
    # has open, so its own copy has to be written under another name.
    method = next((a.split("=", 1)[1] for a in sys.argv[1:]
                   if a.startswith("--method=")), METHOD)
    found = check(deck, method=method, log=log)
    for line in found:
        print(line)
    print("ok" if not found else f"{len(found)} problem(s)")
    raise SystemExit(1 if found else 0)
