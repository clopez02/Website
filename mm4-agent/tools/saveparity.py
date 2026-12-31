"""Did MM4's own save change anything that matters?

Check 5 of every task is "open it in MM4, save it there, run it again",
because MM4 rewrites a method on save and end users will edit these.
The expensive half is the save: **the remote API has no open or save
command** (see `lessons/14`), so only a person at the GUI can make MM4
rewrite a method.

This makes the other half unattended. Given our generated method and
MM4's saved copy, it sorts every difference into three kinds and fails
on only one of them:

* **dropped default** -- we wrote a parameter whose value is False, 0
  or empty and MM4 left it out. MM4 does this to every method it
  touches and it changes nothing; `met.py` writes those parameters
  because the workspace's own methods carry them.
* **added default** -- MM4 wrote a parameter we did not. Reported, not
  failed: we cannot know MM4's defaults, and it adds the same handful
  (`tipLoadForceString`, the mix params, `remainingTransfersSuffix`)
  to every pipetting step.
* **a real change** -- a parameter both files carry with different
  values, a different step, a different order, a different count, or
  a property or worktable map that moved. That is the thing check 5
  exists to catch, and it is the only thing that fails here.

    python tools/saveparity.py "ours.met" "mm4-saved.met"

So a method shape needs one trip to the GUI, and every rebuild after
it can be judged from the pair of files alone.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from met import Method  # noqa: E402

#: What counts as "we wrote a default". Not a list of parameter names:
#: a name list goes stale the moment a command gains a parameter, and
#: the thing that makes a dropped parameter harmless is its VALUE.
EMPTY = ("", "0", "0.0", "False", "false")


def classify(ours: Method, theirs: Method) -> tuple[list[str], list[str]]:
    """``(real changes, notes)`` between our method and MM4's save."""
    real: list[str] = []
    notes: list[str] = []

    if len(ours.steps) != len(theirs.steps):
        real.append(f"{len(ours.steps)} steps against "
                    f"{len(theirs.steps)} -- MM4 added or dropped one")
        return real, notes

    for i, (a, b) in enumerate(zip(ours.steps, theirs.steps)):
        if a.command_name != b.command_name:
            real.append(f"step {i}: {a.command_name} became "
                        f"{b.command_name}")
            continue
        if a.command_id != b.command_id:
            real.append(f"step {i} ({a.command_name}): the command id "
                        f"changed")
        for name in sorted(set(a.parameters) | set(b.parameters)):
            if name == "VID":
                continue
            left, right = a.parameters.get(name), b.parameters.get(name)
            where = f"step {i} ({a.command_name}) {name}"
            if left is not None and right is not None:
                if left[1] != right[1]:
                    real.append(f"{where}: {left[1]!r} became {right[1]!r}")
                elif left[0] != right[0]:
                    real.append(f"{where}: declared {left[0]} and now "
                                f"{right[0]}")
            elif right is None:
                if left[1] in EMPTY:
                    notes.append(f"{where}: MM4 dropped our {left[1]!r}")
                else:
                    real.append(f"{where}: MM4 dropped {left[1]!r}, which "
                                f"is not a default")
            else:
                notes.append(f"{where}: MM4 added {right[1]!r}")

    for name in sorted(set(ours.properties) | set(theirs.properties)):
        left = ours.properties.get(name)
        right = theirs.properties.get(name)
        if left is None or right is None or left == right:
            continue
        real.append(f"property {name}: {left!r} became {right!r}")

    return real, notes


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: saveparity.py <ours.met> <mm4-saved.met>")
        return 2
    real, notes = classify(Method.read(argv[0]), Method.read(argv[1]))
    for line in notes:
        print("note:", line)
    for line in real:
        print("CHANGED:", line)
    print(f"{len(notes)} harmless, "
          + ("nothing that matters" if not real
             else f"{len(real)} that matter"))
    return 1 if real else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
