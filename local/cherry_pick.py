"""A cherry pick from a workflow spec: write the EVOware script, or read its run back.

    python cherry_pick.py build ..\\evo-agent\\handoffs\\02-cherry-pick
    python cherry_pick.py check ..\\evo-agent\\handoffs\\02-cherry-pick EVO_20270101_120000.LOG [reports folder]
"""
import json
import sys
from pathlib import Path

from evo_helper import cherry
from evo_helper.actions import Helper
from evo_helper.report import compare_exports, read_export

helper, folder = Helper(), Path(sys.argv[2])
spec, setup = (json.loads((folder / f).read_text(encoding="utf-8")) for f in ("workflow-spec.json", "setup.json"))
plan = cherry.plan_of(spec, setup, helper.config)
if sys.argv[1] == "build":
    lines = cherry.steps(plan)
    report = cherry.check(plan, lines)
    counts = dict(report.pop("steps"))
    done = helper._save(plan, lines, report)
    print(done["path"], *done["contents"], counts, *(f"{c['status']:8}{c['name']}: {c['detail']}" for c in done["checks"]), sep="\n")
    raise SystemExit(bool(done["problems"]))
log = Path(sys.argv[3])
run = cherry.from_log(log if log.is_file() else helper.config.database.parent / "AuditTrail" / "log" / log, plan)
print(f"{run['script']}\n| Source well | Tip | Aspirated | Destination well | Dispensed |\n| --- | --- | --- | --- | --- |")
for r in run["rows"]:
    print(f"| {r['source']} | {r['tip']} | {r['aspirated_ul']:g} uL | {r['dest']} | {r['dispensed_ul']:g} uL |")
problems = run["differences"]
if len(sys.argv) > 4:
    problems += compare_exports(plan, [read_export(Path(sys.argv[4]) / f"{x}.CSV") for x in {t.dest for t in plan.transfers}])
print(run["count"], "MATCH" if not problems else f"{len(problems)} differences", *problems, sep="\n")
raise SystemExit(bool(problems))
