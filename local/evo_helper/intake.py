"""What a dilution request has to say before a script is written.

The same answers a scientist gives in the start-up menu: how many plates, read plates and
wells, and the dilution factor. Before those, the instrument: 8 channels or the MCA96, and
with the MCA96, whether a RoMa can throw the wafers away (Cyrus). A person can change them
when the script starts. Started through the API, they are written into the script.

Nothing is filled in for the user, except what `assumed` says.
"""
from __future__ import annotations

from . import mca
from .dilution import BASE_DF, MAX_READS, TOTAL_UL
from .worktable import EvoError

HEADS = {"8 channels": "8", "span-8": "8", "span 8": "8", "liha": "8", "96 channels": "96", "mca96": "96", "mca 96": "96", "mca": "96"}


def _q(field: str, question: str, why: str, *suggestions) -> dict:
    return {"field": field, "question": question, "why": why, "suggestions": [str(x) for x in suggestions]}


def _whole(name: str, value, low: int, high: int) -> int:
    try:
        n = float(value)
    except (TypeError, ValueError):
        n = 0.5
    if isinstance(value, bool) or n != n or n != int(n if abs(n) < 1e9 else 0) or not low <= n <= high:
        raise EvoError(f"{name} must be a whole number, {low} to {high}.")
    return int(n)


def screen(answers: dict, template: dict) -> dict:
    """`missing` questions, or the finished `spec` and the `action` that writes it.

    `template` is the 8 channel request to fill in, with the worktable's own labels."""
    answers = {**answers, "roma": {"yes": True, "no": False}.get(str(answers.get("roma")).strip().lower(), answers.get("roma"))}

    def blank(k):
        return answers.get(k) in (None, "", [])

    head = None if blank("head") else str(answers["head"]).strip().lower()
    head = HEADS.get(head, head)
    if head not in (None, "8", "96"):
        raise EvoError("head must be 8 (channels) or 96 (MCA96).")
    form = 96 if blank("format") else _whole("format", answers["format"], 96, 384)
    if form not in TOTAL_UL or (form == 384 and head == "8"):
        raise EvoError("Read plates have 96 wells, or 384 with the MCA96.")
    missing = []
    if head is None:
        missing.append(_q("head", "Does this EVO pipette with 8 channels or with the MCA96?", "They are different methods on different decks.", 8, 96))
    if head == "96":
        missing += mca.missing(answers)
    if blank("plates"):
        missing.append(_q("plates", "How many sample plates?", "It sets how many times the steps repeat."))
    if head == "8" and blank("samples"):
        missing.append(_q("samples", "How many wells on each sample plate?", "8 channels do only the columns that hold samples. The MCA96 always does the whole plate.", 96))
    if blank("reads"):
        missing.append(_q("reads", "How many read plates for each sample plate?", "With 2 or 3, each sample is read in duplicate or triplicate, and the wells are averaged.", *range(1, MAX_READS + 1)))
    if blank("dilution_factor"):
        missing.append(_q("dilution_factor", "What dilution factor?", "Every volume follows from it."))
    if missing:
        return {"ready": False, "missing": missing}

    if head == "8" and not blank("read_seconds"):
        raise EvoError("Reading plates is only in the MCA96 method so far.")
    reads, unattended = _whole("reads", answers["reads"], 1, MAX_READS), answers.get("start") == "api"
    if answers.get("start") not in (None, "", "native", "api"):
        raise EvoError("start must be native (a person starts it, and gets the menu) or api.")
    try:
        factor = float(answers["dilution_factor"])
    except (TypeError, ValueError):
        raise EvoError("dilution_factor must be a number.") from None
    limits = {"default": factor, "low": min(10, factor), "high": max(1600, factor)}
    total = float(TOTAL_UL[form] if blank("total_ul") else answers["total_ul"])
    assumed = [x for x, on in ((f"{form} well read plates", blank("format")), (f"{total:g} uL in each read well", blank("total_ul")),
                               (f"baseDF {BASE_DF}, when it takes two steps", blank("base_df"))) if on]
    base = float(BASE_DF if blank("base_df") else answers["base_df"])
    if head == "96":
        plates = _whole("plates", answers["plates"], 1, mca.PLATES)
        spec = {"name": answers.get("name") or f"MCA96 dilution into {form}", "format": form, "factor": limits, "plates": plates, "reads": reads,
                "roma": answers["roma"], "total_ul": total, "base_df": base}
        if not blank("read_seconds"):
            spec["read_seconds"] = answers["read_seconds"]
        action = "create_mca_dilution"
        assumed.append("this helper's own MCA96 deck")
    else:
        part = template["parts"][0]
        plates = _whole("plates", answers["plates"], 1, len(part["plates"]))
        counts = answers["samples"] if isinstance(answers["samples"], list) else [answers["samples"]] * plates
        if len(counts) != plates:
            raise EvoError(f"samples needs one number for each of the {plates} plates.")
        counts = [_whole("samples", n, 1, 96) for n in counts] + [0] * (len(part["plates"]) - plates)
        spec = {**template, "name": answers.get("name") or template["name"], "parts": [{
            **part, "factor": limits, "reads": reads, "final_ul": total, "base_df": base,
            "plates": [{**x, "samples": n} for x, n in zip(part["plates"], counts)]}]}
        action = "create_method_script"
        assumed.append(f"the worktable of {template['worktable']}")
    return {"ready": True, "missing": [], "spec": {**spec, **({"unattended": True} if unattended else {})}, "action": action, "assumed": assumed}
