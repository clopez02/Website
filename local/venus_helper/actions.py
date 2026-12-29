"""The fixed list of actions the helper will perform.

Nothing here takes a command, a path or a method name from the caller and
hands it to the vendor software unchecked:

* `create_method` writes only into the configured output folder, under a name
  the helper derives itself.
* `run_simulation` runs only a method this helper created in this session,
  by id, and only while VENUS is in simulation mode.
* Reads (`health`, `list_runs`, `get_run`) touch nothing.

There is no "run this file", no "run this HSL" and no shell action, so a
prompt that asks for one has nothing to call.
"""
from __future__ import annotations

import json
import sys
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import Config
from .methodbuild import SpecError, build, deck_labware
from .publish import SCHEMA

#: name -> one-line description, served by `GET /actions`.
ACTIONS: dict[str, str] = {
    "health": "VENUS version, simulation mode, and whether method creation is available",
    "create_method": "write a VENUS method (.hsl + .stp) from a workflow spec",
    "run_simulation": "run a method this helper created, in VENUS simulation, and return its trace",
    "list_runs": "ids of the runs recorded in this working folder",
    "get_run": "one recorded run: method, steps, run state and trace",
}

#: Version 2 names the platform in one place instead of a `venus_version`
#: field, so a Tecan EVO or Method Manager helper can write the same shape.
RECORDING_SCHEMA = SCHEMA
PLATFORM_ID = "hamilton-venus6"
PLATFORM_NAME = "Hamilton VENUS 6"
DECK_MAP = Path(r"C:\Program Files (x86)\Hamilton\Methods\DNA_Formulation_Workcell\DeckMap.csv")
LAYOUT_NAME = "DNA_Formulation_Workcell"


class ActionError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _platform(spec: dict, software_version: str) -> dict:
    """Who ran it, in the shape every helper writes.

    The spec already names the platform it was planned for; the version comes
    from the software this helper just talked to.
    """
    named = spec.get("platform") if isinstance(spec.get("platform"), dict) else {}
    return {
        "id": named.get("id") or PLATFORM_ID,
        "name": named.get("name") or PLATFORM_NAME,
        "software_version": software_version,
    }


class Helper:
    """Runs the actions. One instance per helper process."""

    def __init__(self, config: Config | None = None):
        self.config = config or Config.from_env()
        self.config.work_dir.mkdir(parents=True, exist_ok=True)
        self.config.runs_dir.mkdir(parents=True, exist_ok=True)
        self._methods: dict[str, dict[str, Any]] = {}
        self._bridge_error: str | None = None
        self._bridge: Any = None

    # ------------------------------------------------------------------ bridge
    def _import_bridge(self):
        """Import Hamilton's PyBridge package, or record why it is unavailable."""
        if self._bridge or self._bridge_error:
            return self._bridge
        pybridge = self.config.pybridge_dir
        if not (pybridge / "venus_bridge").is_dir():
            self._bridge_error = f"No VENUS bridge at {pybridge}. This machine has no VENUS 6 install."
            return None
        if str(pybridge) not in sys.path:
            sys.path.insert(0, str(pybridge))
        try:
            from venus_bridge.client import VenusClient            # noqa: PLC0415
            from venus_bridge.methodgen import StepMethod          # noqa: PLC0415
            from venus_bridge.trace_check import check_moves       # noqa: PLC0415
        except Exception as exc:                                    # pragma: no cover - install-specific
            self._bridge_error = f"VENUS bridge at {pybridge} could not be loaded: {exc}"
            return None
        self._bridge = {"VenusClient": VenusClient, "StepMethod": StepMethod, "check_moves": check_moves}
        return self._bridge

    def _client(self):
        bridge = self._import_bridge()
        if not bridge:
            raise ActionError(self._bridge_error or "VENUS bridge unavailable", 503)
        return bridge["VenusClient"](base_url=self.config.venus_api)

    # ------------------------------------------------------------------ actions
    def health(self) -> dict:
        info: dict[str, Any] = {
            "helper": "venus-helper",
            "actions": list(ACTIONS),
            "layout": LAYOUT_NAME,
            "method_out": str(self.config.method_out),
            "checked_at": _now(),
        }
        bridge = self._import_bridge()
        if not bridge:
            return {**info, "available": False, "reason": self._bridge_error}
        try:
            client = bridge["VenusClient"](base_url=self.config.venus_api)
            simulation = client.simulation()
            return {
                **info,
                "available": True,
                "venus_version": client.version(),
                "simulation": simulation,
                "run_state": client.run_state().name,
                "can_run": simulation or not self.config.require_simulation,
            }
        except Exception as exc:
            return {**info, "available": False,
                    "reason": f"VENUS WebAPI did not answer at {self.config.venus_api}: {exc}"}

    def create_method(self, spec: dict) -> dict:
        if not isinstance(spec, dict):
            raise ActionError("spec must be an object")
        bridge = self._import_bridge()
        if not bridge:
            raise ActionError(self._bridge_error or "VENUS bridge unavailable", 503)
        try:
            method, report = build(spec, bridge["StepMethod"], deck_labware(DECK_MAP))
        except SpecError as exc:
            raise ActionError(str(exc)) from None

        out = self.config.method_out
        out.mkdir(parents=True, exist_ok=True)
        path = method.write(out)
        if Path(path).parent.resolve() != out.resolve():     # belt and braces
            raise ActionError("method was written outside the output folder", 500)

        method_id = uuid.uuid4().hex[:12]
        record = {
            "method_id": method_id,
            "name": report.method_name,
            "path": str(path),
            "created_at": _now(),
            "instrument_steps": len(method.steps),
            "spec_id": spec.get("id"),
            "spec_title": spec.get("title"),
            "steps": report.steps,
            "gaps": report.gaps,
            "notes": report.notes,
        }
        self._methods[method_id] = {**record, "spec": spec}
        self.config.methods_index.write_text(
            json.dumps([{k: v for k, v in m.items() if k != "spec"} for m in self._methods.values()],
                       indent=2), encoding="utf-8")
        return record

    def run_simulation(self, method_id: str, timeout_s: float = 1800.0) -> dict:
        entry = self._methods.get(str(method_id))
        if not entry:
            raise ActionError("Unknown method id. Create the method with this helper first.", 404)
        client = self._client()
        if self.config.require_simulation and not client.simulation():
            raise ActionError(
                "VENUS is configured to drive a real instrument. This helper only runs simulations.", 409)

        result = client.run_method(entry["path"], simulation=True, timeout_s=timeout_s)
        checks = self._import_bridge()["check_moves"](result.trace)
        recording = {
            "schema": RECORDING_SCHEMA,
            "id": uuid.uuid4().hex[:12],
            "recorded_at": _now(),
            "simulation": True,
            "platform": _platform(entry["spec"], client.version()),
            "layout": LAYOUT_NAME,
            "method": {k: entry[k] for k in
                       ("method_id", "name", "path", "instrument_steps", "steps", "gaps", "notes")},
            "spec": entry["spec"],
            "run": {
                "run_guid": result.run_guid,
                "state": result.run_state,
                "ok": result.ok,
                "started": result.start_time,
                "ended": result.end_time,
            },
            "trace": [
                {"t": t.timestamp.isoformat() if t.timestamp else None, "source": t.source,
                 "step": t.step, "status": t.status, "details": t.details}
                for t in result.trace
            ],
            "movement_checks": [asdict(c) for c in checks],
            "failed_movements": sum(0 if c.ok else 1 for c in checks),
        }
        (self.config.runs_dir / f"{recording['id']}.json").write_text(
            json.dumps(recording, indent=2), encoding="utf-8")
        return recording

    def list_runs(self) -> dict:
        runs = []
        for path in sorted(self.config.runs_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            runs.append({"id": data.get("id"), "recorded_at": data.get("recorded_at"),
                         "title": (data.get("spec") or {}).get("title"),
                         "method": (data.get("method") or {}).get("name"),
                         "state": (data.get("run") or {}).get("state")})
        runs.sort(key=lambda r: r.get("recorded_at") or "", reverse=True)
        return {"runs": runs}

    def get_run(self, run_id: str) -> dict:
        name = str(run_id)
        if not name.isalnum():
            raise ActionError("A run id is letters and digits only.")
        path = self.config.runs_dir / f"{name}.json"
        if not path.is_file():
            raise ActionError("No run with that id.", 404)
        return json.loads(path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ dispatch
    def handlers(self) -> dict[str, Callable[..., dict]]:
        return {
            "health": self.health,
            "create_method": self.create_method,
            "run_simulation": self.run_simulation,
            "list_runs": self.list_runs,
            "get_run": self.get_run,
        }
