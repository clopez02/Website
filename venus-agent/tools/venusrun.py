"""Run a generated method in VENUS simulation and keep its trace.

Simulation only: the run is refused if VENUS is configured for a real
instrument. Nothing here can write a trace for a run that did not happen.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

HAM = Path(r"C:\Program Files (x86)\Hamilton")
sys.path.insert(0, str(HAM / "PyBridge"))
from venus_bridge.client import VenusClient, VenusError  # noqa: E402

RUNS = Path(__file__).resolve().parent.parent / "runs"
METHOD_DIR = HAM / "Methods" / "VenusAgent"


def client() -> VenusClient:
    c = VenusClient()
    if not c.simulation():
        raise SystemExit("VENUS is not in simulation mode. Refusing to run.")
    return c


def run(method: Path, inputs: dict | None = None, timeout_s: float = 900.0,
        label: str | None = None) -> dict:
    method = Path(method)
    c = client()
    result = c.run_method(str(method), inputs=inputs or {}, simulation=True, timeout_s=timeout_s)
    record = {
        "method": str(method),
        "label": label or method.stem,
        "ran_at": datetime.now().isoformat(timespec="seconds"),
        "venus_version": c.version(),
        "inputs": inputs or {},
        "run_guid": result.run_guid,
        "state": result.run_state,
        "ok": result.ok,
        "trace": [{"t": t.timestamp.isoformat() if t.timestamp else None, "source": t.source,
                   "step": t.step, "status": t.status, "details": t.details}
                  for t in result.trace],
    }
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f"{record['label']}.json"
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def summarise(record: dict) -> str:
    errs = [t for t in record["trace"] if "error" in t["status"]]
    return (f"{record['label']}: {record['state']}, {len(record['trace'])} trace lines, "
            f"{len(errs)} error lines" + (f"\n  first error: {errs[0]['details'][:300]}" if errs else ""))


if __name__ == "__main__":
    rec = run(Path(sys.argv[1]), json.loads(sys.argv[2]) if len(sys.argv) > 2 else None)
    print(summarise(rec))
    raise SystemExit(0 if rec["ok"] else 1)
