"""Write one MM4 worklist from a file, and print the checks. No MM4 needed.

    python run_worklist.py examples\\mm4-worklist-normalization.json

The file holds the worklist spec under "spec" and what the helper needs for
its checks under "limits", which is the same body the helper's
POST /actions/create_worklist takes.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mm4_helper.actions import ActionError, Helper      # noqa: E402

MARK = {"ok": "ok  ", "problem": "FAIL", "gap": "gap "}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", type=Path, help="a worklist spec, as in examples/")
    parser.add_argument("--variable", action="store_true",
                        help="also print the one-line method variable form")
    args = parser.parse_args()

    body = json.loads(args.spec.read_text(encoding="utf-8"))
    spec, limits = body.get("spec", body), body.get("limits") or {}
    helper = Helper()

    state = helper.check_spec(spec, limits)
    for item in state["missing"]:
        print(f"need ({item['kind']}) {item['field']}: {item['question']}")
    if not state["can_write"]:
        return 1

    try:
        record = helper.create_worklist(spec, limits)
    except ActionError as exc:
        print(f"error: {exc}")
        return 1

    print(f"\n{record['name']}  [{record['code']}]  {record['channels_instructed']} channel(s)")
    print(record["path"])
    print()
    print(record["csv"].replace("\r\n", "\n").rstrip())
    if args.variable:
        print(f"\nmethod variable:\n{record['method_variable']}")

    print(f"\nchecks ({record['checked_by']}):")
    for check in record["checks"]:
        print(f"  {MARK[check['status']]} {check['name']}: {check['detail']}")
    for note in state["notes"]:
        print(f"  note  {note}")
    return 1 if record["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
