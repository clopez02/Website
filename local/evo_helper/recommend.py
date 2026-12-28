""""Let us decide": which output fits, and why.

On EVOware the native script and the API route are the same .esc file. What
differs is who starts it, so the choice is about people and data, not format.
"""
from __future__ import annotations

FACTS = {
    "volumes_change_each_run": "Do the wells or volumes change from run to run, or come from a file?",
    "people_edit_it": "Will a scientist or operator open and change it in EVOware?",
    "started_by_software": "Will other software start it, such as a scheduler or the website?",
}


def recommend(facts: dict) -> dict:
    unknown = [{"field": k, "question": q} for k, q in FACTS.items() if not isinstance(facts.get(k), bool)]
    data, people, software = (facts.get(k) is True for k in FACTS)
    reasons = []
    if data:
        reasons.append("The wells or volumes change, so they belong in a file and the script stays the same.")
    if people:
        reasons.append("People will change it, so it has to read as steps in the Script Editor.")
    if software:
        reasons.append("Other software starts it, so it runs through EVOware's API. "
                       "The file is still a normal script that opens in the Script Editor.")
    if data and people:
        output = "native"
        reasons.append("A native script can read a CSV itself, so it can do both.")
    elif data:
        output = "worklist"
    elif software and not people:
        output = "api"
    else:
        output = "native"
        if not people:
            reasons.append("Nothing calls for a file or for other software, "
                           "and a native script is the easiest to hand over.")
    also = "worklist" if data and people else "api" if software and output != "api" else None
    return {"output": output, "together_with": also, "reasons": reasons,
            "questions": unknown, "certain": not unknown}
