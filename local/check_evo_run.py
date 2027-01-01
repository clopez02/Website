"""Hold an EVOware run log against the request it came from.

    python check_evo_run.py examples\\evo-one-well.json EVO_20261228_151826.LOG
    python check_evo_run.py examples\\evo-normalize-csv.json <log> 8        (8 samples typed in)
    python check_evo_run.py examples\\evo-mca-384-dilution.json <log> <reports folder>
"""
import sys
from pathlib import Path

from evo_helper.actions import Helper
from evo_helper.runlog import compare, read_run
from evo_helper.plan import groups
from run_evo import load

helper = Helper()
config = helper.config
log = Path(sys.argv[2])
log = log if log.is_file() else config.database.parent / "AuditTrail" / "log" / log
spec = load(Path(sys.argv[1]))
if "format" in spec:                  # the MCA96
    from evo_helper import mca
    from evo_helper.config import SCRIPT_SUBFOLDER
    moves, problems = mca.check_log(spec, log, mca.kinds_from(config), config.scripts / SCRIPT_SUBFOLDER)
    if len(sys.argv) > 3:             # the folder with EVOware's reports of that run
        from evo_helper.report import read_export
        used = {t.dest for t in mca.wanted(spec)["transfers"]}
        reports = [read_export(Path(sys.argv[3]) / f"{x}.CSV") for x in sorted(used)]
        problems += mca.check_reports(spec, reports)
        print(f"{sum(m['volume_ul'] > 0 for r in reports for m in r['moves'])} dispenses in {len(reports)} reports")
    print(f"{log.name}: {moves} moves, {'MATCH' if not problems else f'{len(problems)} differences'}", *problems[:10], sep="\n")
    raise SystemExit(bool(problems))
spec = helper.tube_spec(spec) if "racks" in spec else spec
mixes, extra = [], []
if "picks" in spec:
    from evo_helper import pool
    _, plan, done = helper.pool_plan(spec)
    mixes = pool.mixes(plan, done)
    tips = len(spec["picks"]) + len(mixes)
    extra = pool.one_source_each(pool.log_moves(log.read_text(encoding="cp1252"), plan))
    if len(sys.argv) > 3:             # the folder with EVOware's reports of that run
        from evo_helper.report import compare_exports, read_export
        extra += compare_exports(plan, [read_export(Path(sys.argv[3]) / f"{x}.CSV") for x in sorted({t.dest for t in plan.transfers})])
elif "parts" in spec:
    parts, plan = helper.method_plan(spec)
    tips, mixes = sum(p.tips for p in parts), [m for p in parts for m in p.mixes]
elif "csv" in spec:
    plan, *_, samples = helper.csv_plan({**spec, **({"samples": int(sys.argv[3])} if len(sys.argv) > 3 else {})})
    tips = -(-samples // plan.channels) * plan.channels
else:
    plan = helper.worklist_plan(helper.expand(spec)[0])
    tips = len(groups(plan.transfers))
run = read_run(log, plan)
problems = compare(plan, run, tips, mixes) + extra + ([] if run["finished"] else ["the log has no end of script"])
print(f"{run['script']}: {len(run['transfers'])} transfers, {len(run['tips'])} tips, "
      f"{'MATCH' if not problems else f'{len(problems)} differences'}", *problems[:10], sep="\n")
raise SystemExit(bool(problems))
