"""Move one-off method copies out of the way.

Training leaves a trail. Every probe that asks MM4 a single question,
and every method built under a new name to dodge the stale tab (MM4
runs the copy in its open editor tab, so a second run of a name needs
a new name), lands in `Methods/` next to the real ones. By the end of
task 13 there were 74 methods and 140 submethods there, of which 22
and 36 were worth keeping.

Cyrus, 2026-12-31: *"if we have a checkpoints folder with major
changes, its ok to have copies as we can see differences we can learn
but if its minor changes id rather not have a method every time as its
too hard for a human to keep track of for review"*.

So: a copy is fine, a copy in the way is not. This moves them into
`Methods/Checkpoints/<date>-training-variants/`, which is where copies
already live, and never deletes.

    python tools/tidy_workspace.py            # say what would move
    python tools/tidy_workspace.py --move     # move it

A method is a one-off if its name is a kept name plus a tag -- `AGENT
Task11 Driver r13b`, `AGENT Standard_Vac0 p2a` -- or if it is a probe.
Anything else is left alone, including every `AGENT Task<n> ...`: one
method per training task is the record of that task.
"""
from __future__ import annotations

import re
import shutil
import sys
from datetime import date
from pathlib import Path

METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")

#: A kept name followed by a space and a tag. The tag is what the
#: generator appends; the bare name is the method itself.
TAGGED = re.compile(
    r"^AGENT (?:Task11 Driver|Task11 Slots|Standard_Vac\d|Pulse_Vac\d|"
    r"pulse1min_Vac\d|Read\d|Tips Clean|Tips Waste) .+$")
#: Probes answer one question and are written up in lessons/PLAYBOOK.
PROBE = re.compile(r"^AGENT Probe ")

README = """# Training variants, archived {when}

Moved here, not deleted. Every file is a one-off copy of a method that
already exists in `Methods/` under its proper name -- made either to
ask MM4 a single question (`AGENT Probe *`) or to dodge the stale-tab
problem, where MM4 runs the copy in its open editor tab rather than
the file on disk, so a second run of a name needed a new name.

Nothing here is a method anyone should run. What each one established
is written up in `mm4-agent/lessons/` and `mm4-agent/PLAYBOOK.md`,
which is the form worth reading.

Kept because a copy is occasionally worth diffing. Safe to delete.
"""


def is_stray(stem: str) -> bool:
    return bool(PROBE.match(stem) or TAGGED.match(stem))


def strays(methods: Path = METHODS) -> list[Path]:
    found = []
    for folder in (methods, methods / "Submethods"):
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if (f.is_file() and f.suffix.lower() in (".met", ".stamp")
                    and is_stray(f.stem)):
                found.append(f)
    return found


def tidy(methods: Path = METHODS, *, move: bool = False,
         when: str | None = None) -> list[Path]:
    found = strays(methods)
    if not move or not found:
        return found
    archive = (methods / "Checkpoints"
               / f"{when or date.today().isoformat()}-training-variants")
    for f in found:
        sub = "Submethods" if f.parent.name == "Submethods" else ""
        dest = archive / sub / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(dest))
    (archive / "README.md").write_text(
        README.format(when=when or date.today().isoformat()), encoding="utf-8")
    return found


if __name__ == "__main__":
    doing = "--move" in sys.argv
    found = tidy(move=doing)
    for f in found:
        print(("moved " if doing else "would move "), f.name)
    print(f"{len(found)} file(s)", "moved" if doing else "-- pass --move")
