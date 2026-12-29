"""Hold an EVOware run log against the request it came from.

    python check_evo_run.py examples\\evo-one-well.json EVO_20261228_151826.LOG
    python check_evo_run.py examples\\evo-normalize-csv.json <log> 8        (8 samples typed in)
"""
import sys
from pathlib import Path

from evo_helper.actions import Helper
from evo_helper.concentrations import expand
from evo_helper.plan import make_plan
from evo_helper.runlog import compare, read_run
from run_evo import load

helper = Helper()
config = helper.config
log = Path(sys.argv[2])
log = log if log.is_file() else config.database.parent / "AuditTrail" / "log" / log
spec = load(Path(sys.argv[1]))
spec = helper.tube_spec(spec) if "racks" in spec else spec
mixes = []
if "parts" in spec:
    parts, plan = helper.method_plan(spec)
    tips, mixes = sum(p.tips for p in parts), [m for p in parts for m in p.mixes]
elif "csv" in spec:
    plan, *_, samples = helper.csv_plan({**spec, **({"samples": int(sys.argv[3])} if len(sys.argv) > 3 else {})})
    tips = -(-samples // plan.channels) * plan.channels
else:
    plan, tips = make_plan(expand(spec)[0], config), None
run = read_run(log, plan)
problems = compare(plan, run, tips, mixes) + ([] if run["finished"] else ["the log has no end of script"])
print(f"{run['script']}: {len(run['transfers'])} transfers, {len(run['tips'])} tips, "
      f"{'MATCH' if not problems else f'{len(problems)} differences'}", *problems[:10], sep="\n")
raise SystemExit(bool(problems))
