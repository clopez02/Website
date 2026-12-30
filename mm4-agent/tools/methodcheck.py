"""Static checks on a built method, before MM4 is asked to run it.

Both checks here came from a run that was lost to something already visible
on disk. MM4 reports neither in the workspace log, so from outside they look
exactly like a method that did not run.
"""
from __future__ import annotations
import json
import os
import re
from met import Method

# Real steps name their plate "plate", or take it from "plateVariable". A
# hand-written step used "plateName", which no real step uses, and MM4
# refused to load the method.
_PLATE_PARAMS = ("plate", "plateName", "plateBarcode")
_METHODS_DIR = r"C:\MethodManager4\Workspaces\LO5042\Methods"

_CATALOGUE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "reference", "command-parameters.json")


def known_parameters(path: str = _CATALOGUE) -> dict:
    """What each command's parameters look like in the methods people wrote.

    Per command: how many examples the workspace holds, which names appear on
    every one, and which on only some. Harvested, so it describes what MM4
    accepts in practice rather than what any document claims.
    """
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def check_pipetting_steps(method_path: str) -> list[str]:
    """Check each pipetting step is shaped the way MM4 needs.

    **MM4 refuses to LOAD a method whose pipetting step is the wrong shape**,
    and says so only in its Output pane -- "Failed to load Method '...'" --
    never in the workspace log and never through the remote API.

    A hand-written Aspirate with six plausible-looking parameters
    (``plateName``, ``liquidClassName``, ``airGapVolume`` and so on) was
    refused that way. The two things it lacked are what this checks:

    * the plate, named by ``plate`` or ``plateVariable``;
    * the per-well blocks, which carry each channel's volume and whether it
      is enabled. **Not 96 of them**: a native step that moves one column has
      8 and runs perfectly. Only having none is wrong.

    Deliberately narrow. MM4 **tolerates** a parameter the command does not
    use -- every pipetting step built here carries ``columnOffset``, which
    belongs to Load Tips, and all of them load and run -- so an unknown name
    is not by itself a problem and flagging one would be a false alarm.

    The lesson behind it: do not hand-write a pipetting step. Copy one that
    has run, and change only what you mean to change.
    """
    problems = []
    for index, step in enumerate(Method.read(method_path).steps):
        if not re.match(r"(Aspirate|Dispense)\(", step.command_name):
            continue
        named = (step.parameters.get("plate", ("", ""))[1].strip()
                 or step.parameters.get("plateVariable", ("", ""))[1].strip())
        if not named:
            problems.append(
                f"step [{index}] {step.command_name}: no 'plate' or "
                f"'plateVariable'. MM4 will refuse to load the method, and "
                f"will say so only in its Output pane.")
        wells = {name.split(".", 1)[0] for name in step.parameters
                 if "." in name and len(name.split(".", 1)[0]) == 3}
        # A VI held in a variable is the other way to carry the per-well
        # data, and the one every method built here uses:
        # inputDataType 2 with inputDataName ",,;Name". There are no
        # per-well parameters at all then, and there should not be --
        # this check used to report two problems on every driver that
        # has ever run, which made its exit code useless and trained
        # the reader to ignore its output.
        from_variable = (step.parameters.get("inputDataType", ("", ""))[1].strip() == "2"
                         and step.parameters.get("inputDataName", ("", ""))[1].strip())
        if not wells and not from_variable:
            problems.append(
                f"step [{index}] {step.command_name}: no per-well blocks. "
                f"MM4 will refuse to load the method, and will say so only in "
                f"its Output pane.")
    return problems


def plates_named(method: Method) -> set[str]:
    """Every plate name or barcode the method's steps ask for.

    A name that is only a variable reference (#Something#) is skipped: what
    it will hold is not knowable here.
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
        for simple in element.iter("Simple"):
            if simple.get("name") in ("Name", "BarcodeId"):
                value = (simple.get("value") or "").strip()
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

    With ``InheritWorktable`` True the child uses the **parent's** worktable,
    so the parent has to place everything any child names. Empty means it
    does.
    """
    parent = Method.read(parent_path)
    methods_dir = os.path.dirname(parent_path)
    placed = plates_placed(parent)

    problems = []
    for filename, inherit in sub_calls(parent):
        if not inherit:
            continue  # the child brings its own deck, so this does not apply
        child_path = os.path.join(methods_dir, filename)
        if not os.path.exists(child_path):
            problems.append(f"{filename}: no such method under {methods_dir}")
            continue
        for plate in sorted(plates_named(Method.read(child_path)) - placed):
            problems.append(
                f"{filename} uses plate '{plate}', which the parent's worktable "
                f"does not place. With InheritWorktable True the child uses the "
                f"parent's worktable, so MM4 will fail with \"Can not locate a "
                f"top-most plate with either the name or bar code '{plate}'\".")
    return problems


def check(method_path: str) -> list[str]:
    """Every check, for one method."""
    problems = (check_pipetting_steps(method_path)
                + check_inherited_worktable(method_path))
    try:
        from tipfix import check_tips
        from endstate import check_end_state
        method = Method.read(method_path)
        problems += check_tips(method)
        problems += check_end_state(method)
        # Structure last: these two are the cheapest and the ones whose
        # absence cost a run each on 2026-12-30.
        problems += unbalanced(method)
        problems += missing_submethods(method)
    except Exception as exc:         # a broken tip check must not hide the rest
        problems.append(f"could not check tips: {exc}")
    return problems


def missing_submethods(method, methods_dir=None) -> list[str]:
    """Every submethod a `Run Sub` names by filename must exist.

    This is the check that was not here on 2026-12-30, when a generated
    vacuum submethod called `AGENT Vac Wait.met` -- a file nothing had
    ever written. The method loaded, started, ran its first two steps and
    failed at the third, which looked like a concurrency fault and was
    not. A one-line existence test would have found it before the run.

    Only a literal `Filename` can be checked. A `FilenameVariable` is
    built at run time and is not knowable from the file, which is the
    price of the dynamic call and worth paying.
    """
    if methods_dir is None:
        methods_dir = _METHODS_DIR
    problems = []
    for i, step in enumerate(method.steps):
        if step.command_name != "Run Sub":
            continue
        name = step.param("Filename")
        if not name:
            continue
        path = name if os.path.isabs(name) else os.path.join(methods_dir, name)
        if not os.path.exists(path):
            problems.append(f"step {i}: Run Sub names {name!r}, "
                            f"which does not exist")
    return problems


_OPEN_IF = ("If",)
_CLOSE_IF = ("End If",)
_MIDDLE_IF = ("Else", "Else If")
_OPEN_LOOP = ("Begin Loop",)
_CLOSE_LOOP = ("Loop Until",)


def unbalanced(method) -> list[str]:
    """Every `If` needs an `End If`; every `Begin Loop` needs a `Loop Until`.

    Cyrus, 2026-12-30: *"when you see a loop until or missing end if type
    errors, usually means a loop wasn't closed or an end if is missing,
    but a missing loop until could just mean a missing end if -- doesn't
    exactly differentiate 100% of the time"*.

    That is the important part, and it is why this check reports the
    **opener** rather than trusting where MM4 points. MM4 blames the step
    it choked on, which is downstream of the one that is actually wrong:
    an unclosed `If` swallows the `Loop Until` that follows it, and the
    error arrives naming the loop. Chasing the loop is chasing a symptom.

    So the two structures are counted separately and each unclosed opener
    is named by its own index, with the warning that one kind of fault
    shows up as the other.
    """
    problems = []
    for opens, closes, middles, what, closer in (
            (_OPEN_IF, _CLOSE_IF, _MIDDLE_IF, "If", "End If"),
            (_OPEN_LOOP, _CLOSE_LOOP, (), "Begin Loop", "Loop Until")):
        stack = []
        for i, step in enumerate(method.steps):
            name = step.command_name
            if name in opens:
                stack.append(i)
            elif name in closes:
                if not stack:
                    problems.append(
                        f"step {i}: {closer} with no {what} open")
                else:
                    stack.pop()
            elif name in middles and not stack:
                problems.append(f"step {i}: {name} outside any {what}")
        for i in stack:
            problems.append(
                f"step {i}: {what} is never closed by a {closer}"
                + ("; MM4 may report this as an error on a later "
                   "Loop Until instead" if what == "If" else ""))
    return problems


# Last in the file on purpose. It used to sit in the middle, and the
# SystemExit it raises meant everything defined below it was never
# executed when this module was run as a script -- so `unbalanced` and
# `missing_submethods` did not exist, `check` raised NameError, and the
# CLI printed "could not check tips: name 'unbalanced' is not defined"
# while reporting the run as 3 problems rather than as two checks that
# never happened. Imported, the same code worked, which is why the
# tests did not see it.
if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("usage: methodcheck.py <method.met>")
    found = check(sys.argv[1])
    for line in found:
        print(line)
    print("ok" if not found else f"{len(found)} problem(s)")
    raise SystemExit(1 if found else 0)
