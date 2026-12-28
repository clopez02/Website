"""Create a VENUS method from a workflow spec, simulate it, and keep the run.

    python run_spec.py path\\to\\workflow-spec.json
    python run_spec.py spec.json --publish      # also copy it into public/runs

`--publish` writes the recording the public site replays. Only runs that
actually happened on this PC are published; the script has no way to invent one.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from venus_helper.actions import ActionError, Helper      # noqa: E402
from venus_helper.publish import publish                   # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="workflow spec JSON from the site")
    parser.add_argument("--publish", action="store_true", help="copy the run into public/runs")
    parser.add_argument("--timeout", type=float, default=1800.0)
    args = parser.parse_args(argv)

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    helper = Helper()

    state = helper.health()
    if not state.get("available"):
        print(f"VENUS unavailable: {state.get('reason')}")
        return 2
    print(f"VENUS {state['venus_version']}, simulation={state['simulation']}")

    try:
        method = helper.create_method(spec)
        print(f"method {method['name']} ({method['instrument_steps']} instrument steps)"
              f"\n  {method['path']}")
        for gap in method["gaps"]:
            print(f"  gap: {gap}")
        for note in method["notes"]:
            print(f"  note: {note}")

        print("running in simulation...")
        run = helper.run_simulation(method["method_id"], timeout_s=args.timeout)
    except ActionError as exc:
        print(f"helper refused: {exc}")
        return 1

    print(f"run {run['run']['run_guid']}: {run['run']['state']}, "
          f"{run['failed_movements']} failed movements, {len(run['trace'])} trace lines")
    for check in run["movement_checks"]:
        if not check["ok"]:
            print(f"  seq {check['seq']} {check['op']}: {check['problem']}")

    if args.publish:
        path = publish(run)
        print(f"published {path}")
    else:
        print(f"recording id {run['id']} (publish with: python run_spec.py ... --publish)")
    return 0 if run["run"]["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
