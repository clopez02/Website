"""Static checks on a built method, before MM4 is asked to run it.

Task 7 lost a run to a mistake that was visible on disk: the parent called
submethods with InheritWorktable True, which means the children use the
PARENT's worktable, and the parent's worktable did not hold a plate a child
named. MM4 only said so at the failing step, several seconds in.

check_inherited_worktable finds that before anything is started.
"""
from __future__ import annotations
import os
import re
from met import Method

# Parameters that name a plate. Aspirate and Dispense use plateName; a
# worklist-driven step may name it by barcode instead.
_PLATE_PARAMS = ("plateName", "plateBarcode")


def plates_named(method: Method) -> set[str]:
    """Every plate name or barcode the method's steps ask for.

    A name that is only a variable reference (#Something#) is skipped: what it
    will hold is not knowable here.
    """
    found = set()
    for step in method.steps:
        for key in _PLATE_PARAMS:
            value = step.parameters.get(key)
            if not value:
                continue
            text = value[1].strip()
            if text and not re.fullmatch(r"#[^#]+#", text):
                found.add(text)
    return found


def plates_placed(method: Method) -> set[str]:
    """Every plate name and barcode the method's own worktable map places."""
    placed = set()
    for element in method.worktable_maps:
        for name in element.iter("Simple"):
            if name.get("name") in ("Name", "BarcodeId"):
                value = (name.get("value") or "").strip()
                if value:
                    placed.add(value)
    return placed


def sub_calls(method: Method) -> list[tuple[str, bool]]:
    """Each Run Sub as (filename, inherits_the_parent_worktable).

    A call whose filename comes from a variable is skipped, since the child
    cannot be identified without running.
    """
    calls = []
    for step in method.steps:
        if step.command_name != "Run Sub":
            continue
        filename = step.parameters.get("Filename", ("", ""))[1].strip()
        if not filename:
            continue
        inherit = step.parameters.get("InheritWorktable", ("", "False"))[1] == "True"
        calls.append((filename, inherit))
    return calls


def check_inherited_worktable(parent_path: str) -> list[str]:
    """One line per plate a child needs that the parent does not place.

    Empty means the parent's worktable covers every child that inherits it.
    """
    parent = Method.read(parent_path)
    methods_dir = os.path.dirname(parent_path)

    placed = plates_placed(parent)

    problems = []
    for filename, inherit in sub_calls(parent):
        if not inherit:
            continue  # the child uses its own worktable, so this check does not apply
        child_path = os.path.join(methods_dir, filename)
        if not os.path.exists(child_path):
            problems.append(f"{filename}: no such method under {methods_dir}")
            continue
        for plate in sorted(plates_named(Method.read(child_path)) - placed):
            problems.append(
                f"{filename} uses plate '{plate}', which the parent's worktable "
                f"does not place. With InheritWorktable True the child uses the "
                f"parent's worktable, so MM4 will fail with \"Can not locate a "
                f"top-most plate with either the name or bar code '{plate}'\"."
            )
    return problems


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: methodcheck.py <parent method.met>")
    found = check_inherited_worktable(sys.argv[1])
    for line in found:
        print(line)
    print("ok" if not found else f"{len(found)} problem(s)")
    raise SystemExit(1 if found else 0)
