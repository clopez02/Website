"""What the helper needs to know before it writes a worklist.

The agent asks this first. Anything missing comes back as a question with
suggestions, rather than being filled in with a number nobody chose: a volume
or a tip size invented here would look exactly like one that was measured.

"required" stops a worklist being written at all. "for_checks" lets one be
written, but leaves a check reported as a gap instead of a pass.
"""
from __future__ import annotations

from .worklist import CODES, ROW_LETTERS, Worklist, WorklistError

#: MM4 build that added a destination plate name to Multi-Dispense worklists.
MULTI_PLATE_SINCE = "1.4.7545"


def readiness(spec: dict, limits: dict | None = None) -> dict:
    """Can a worklist be written from this spec, and what is still unknown?"""
    limits = limits or {}
    missing: list[dict] = []
    notes: list[str] = []

    kind = str((spec or {}).get("kind") or "").strip().lower()
    if kind not in CODES:
        missing.append(_q(
            "kind", "required",
            "Which VVP command will read this worklist?",
            "The file's code in cell A1 differs per command, and MM4 rejects a file whose code "
            "does not match the step.",
            sorted(CODES)))

    head = (spec or {}).get("head") or {}
    if not head.get("columns") or not head.get("rows"):
        missing.append(_q(
            "head", "required",
            "How many channels does the pipette head have, as columns by rows?",
            "MM4 checks the head size in cell A1 against the hardware at run time and errors if it differs.",
            ["12 by 8 (VVP96)", "24 by 16 (384)", "1 by 8"]))

    try:
        worklist = Worklist.from_spec(spec)
    except WorklistError as exc:
        if not missing:
            missing.append(_q("channels", "required", "What volume does each channel handle?", str(exc), []))
        return _result(missing, notes, None)

    if not limits.get("tip_capacity_ul"):
        missing.append(_q(
            "tip_capacity_ul", "for_checks",
            "Which tip is on the head, or how many microlitres does it hold?",
            "Without it the helper cannot tell you whether a channel is asked for more than a tip holds.",
            ["50 uL", "300 uL", "950 uL (LXB-96-950F)", "1250 uL (DDX-96-1250F)"]))

    plates = limits.get("plates") or {}
    for name in sorted(_plates_used(worklist)):
        plate = plates.get(name)
        if not plate:
            missing.append(_q(
                f"plates.{name}", "for_checks",
                f"What labware is {name}, in rows, columns and well volume?",
                "It is what tells the helper whether a destination well exists and whether it can hold "
                "what the worklist puts in it.",
                ["96 well, 8 by 12, 300 uL", "384 well, 16 by 24, 90 uL", "96 deep well, 8 by 12, 2000 uL"]))
        elif not plate.get("well_volume_ul"):
            missing.append(_q(
                f"plates.{name}.well_volume_ul", "for_checks",
                f"How much does one well of {name} hold?",
                "Without it the helper cannot tell you whether a well is overfilled.",
                ["300 uL", "90 uL", "2000 uL"]))

    if worklist.kind == "multi_dispense":
        named = {d.plate for c in worklist.channels for d in c.dispenses if d.plate}
        if len(named) > 1:
            notes.append(
                f"This worklist dispenses to {len(named)} plates in one command, which MM4 reads only from "
                f"build {MULTI_PLATE_SINCE}. Check the MM4 version on the instrument PC.")
        if not named and not worklist.plate:
            missing.append(_q(
                "plate", "for_checks",
                "Which worktable plate is the Multi-Dispense aimed at?",
                "Destinations without a plate name go to the plate set on the step, and the helper needs "
                "to know which that is before it can check the wells.",
                []))
        notes.append(
            "Multi-Dispense is performed above the plate rather than in the wells, so it needs a higher "
            "pressure profile than an ordinary dispense. The vendor's guidance is above 100 mBar.")

    notes.append(
        "The worklist is loaded by hand: open the VVP step in MM4, go to Data In, and pick the CSV file, "
        "or paste the one-line form into the method variable named there.")

    return _result(missing, notes, worklist)


def _plates_used(worklist: Worklist) -> set[str]:
    names = {worklist.plate} if worklist.plate else set()
    for channel in worklist.channels:
        names |= {d.plate for d in channel.dispenses if d.plate}
    return {n for n in names if n}


def _q(field: str, kind: str, question: str, why: str, suggestions: list[str]) -> dict:
    return {"field": field, "kind": kind, "question": question, "why": why, "suggestions": suggestions}


def _result(missing: list[dict], notes: list[str], worklist: Worklist | None) -> dict:
    required = [m for m in missing if m["kind"] == "required"]
    summary = None
    if worklist:
        working = [c for c in worklist.channels
                   if (c.dispenses if worklist.kind == "multi_dispense" else c.volume_ul > 0)]
        summary = {
            "kind": worklist.kind,
            "code": worklist.a1,
            "channels_instructed": len(working),
            "channels_on_head": worklist.head.channels,
            "rows": ROW_LETTERS[: worklist.head.rows],
        }
    return {
        # Nothing left to ask, versus: enough to write the file, with some of
        # the checks reported as gaps.
        "ready": not missing,
        "can_write": not required,
        "missing": missing,
        "notes": notes,
        "worklist": summary,
    }
