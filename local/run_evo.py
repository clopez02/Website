"""Write one EVOware output from a file, and print the checks. Runs nothing in EVOware.

    python run_evo.py worklist examples\\evo-stamp-plate.json
    python run_evo.py run-worklist examples\\evo-stamp-plate.json    (and a script that runs it)
    python run_evo.py script   examples\\evo-stamp-plate.json
    python run_evo.py method   examples\\evo-workcell.json
    python run_evo.py csv      examples\\evo-normalize-csv.json
    python run_evo.py pool     examples\\evo-pool.json --simulate      (and run it, while evo_runner.ps1 is open)
    python run_evo.py runner-setup NewScript1.esc                    (once, before evo_runner.ps1)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from evo_helper.actions import ActionError, Helper
from evo_helper.plan import worktable_path
from evo_helper.runner import make_warm_up
from evo_helper.worktable import EvoError


def load(path: Path) -> dict:
    """A spec, with "columns" shorthand expanded so a plate is not 96 lines of JSON."""
    spec = json.loads(path.read_text(encoding="utf-8"))
    if "parts" in spec:
        for part in spec["parts"]:
            if "csv" in part:
                part["csv"] = str((path.parent / part["csv"]).resolve())
        return spec
    if "format" in spec or "picks" in spec or ("racks" in spec and "tubes_csv" not in spec):
        return spec
    for key in ("csv", "concentrations", "tubes_csv", "moves_csv"):    # relative to the request's own folder
        if key in spec:
            spec[key] = str((path.parent / spec[key]).resolve())
            return spec
    spec["transfers"] = [
        {**{k: v for k, v in row.items() if k != "columns"},
         **({"source_well": f"{r}{c}"} if not row.get("source_well") and not row.get("trough") else {}),
         "dest_well": f"{r}{c}"}
        for row in spec["transfers"] for c in range(1, row["columns"] + 1) for r in "ABCDEFGH"
    ] if all("columns" in row for row in spec["transfers"]) else spec["transfers"]
    return spec


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=["worklist", "run-worklist", "script", "csv", "method", "tubes", "mca", "pool", "pool-worklist", "simulate", "runner-setup"])
    parser.add_argument("spec", type=Path)
    parser.add_argument("--simulate", action="store_true")
    args = parser.parse_args()
    if args.kind == "runner-setup":
        helper = Helper()
        print(make_warm_up(helper.config, worktable_path(str(args.spec), helper.config)))
        return 0
    helper, spec = Helper(), load(args.spec)
    if args.simulate:
        actions = {"script": "create_script", "run-worklist": "create_worklist_script", "tubes": "create_tube_worklist",
                   "pool": "create_pool_script", "pool-worklist": "create_pool_worklist"}
        try:
            done = helper.simulate({"action": actions.get(args.kind, args.kind), "spec": spec})
        except (ActionError, EvoError) as exc:
            print(f"error: {exc}")
            return 1
        for t in done["run"]["transfers"]:
            print(f"tip {t['tip']}: {t['source']} {t['source_well']} to {t['dest']} {t['dest_well']}, {t['volume_ul']:g} uL")
        wrong = done["run"]["differences"] + done["run"]["report_differences"]
        print(done["simulated_script"], done["run"]["log"], f"{done['run']['tips']} tips, {done['run']['mixes']} mixes, "
              f"reports {'checked' if done['run']['reports_checked'] else 'not exported'}", "MATCH" if not wrong else "DIFFERENT", *wrong, sep="\n")
        return 1 if wrong else 0
    for q in helper.check_spec(spec)["missing"] if "transfers" in spec else []:
        print(f"need {q['field']}: {q['question']} {', '.join(q['suggestions'])}")
    try:
        done = {"worklist": helper.create_worklist, "script": helper.create_script,
                "csv": helper.create_csv_script, "method": helper.create_method_script,
                "tubes": helper.create_tube_worklist, "mca": helper.create_mca_dilution, "pool": helper.create_pool_script,
                "pool-worklist": helper.create_pool_worklist, "simulate": helper.simulate_method, "run-worklist": helper.create_worklist_script}[args.kind](spec)
    except (ActionError, EvoError) as exc:
        print(f"error: {exc}")
        return 1
    print(done["path"], *done["lines"][:30], sep="\n")
    if len(done["lines"]) > 30:
        print(f"... {len(done['lines'])} lines in all")
    print(f"\nchecks ({done['checked_by']}):")
    for c in done["checks"]:
        print(f"  {c['status']:8}{c['name']}: {c['detail']}")
    print(f"\nnext: {done['next']}")
    return 1 if done["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
