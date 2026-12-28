"""The fixed list of actions the MM4 helper will perform.

Three of them read, two of them write a file into one folder of the helper's
own. None of them starts anything on an instrument:

* `check_spec` and `health` touch nothing.
* `create_worklist` writes a CSV under the configured output folder, under a
  name the helper derives itself, and never into an MM4 workspace.
* `get_worklist` and `list_worklists` read back what this helper wrote.

MM4's TCP API can start and stop methods. This helper never sends those
commands: the only one it sends is GetApplicationState, which is read only.
Loading a worklist into a method, and pressing Run, stay with the person at
MM4.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import mm4state
from .checks import run_checks, summarize
from .config import Config
from .readiness import readiness
from .worklist import Worklist, WorklistError

#: name -> one-line description, served by `GET /actions`.
ACTIONS: dict[str, str] = {
    "health": "whether MM4 is on this PC, and what MM4 reports about itself if its TCP server is on",
    "check_spec": "what the helper still needs before it can write this worklist",
    "create_worklist": "write a VVP Data In worklist (CSV and the one-line method variable form)",
    "get_worklist": "one worklist this helper wrote: the file, the checks and what went into it",
    "list_worklists": "the worklists this helper has written",
}

WORKLIST_SCHEMA = "lab-automation/mm4-worklist@1"
SAFE_NAME = re.compile(r"[^A-Za-z0-9_-]+")


class ActionError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Helper:
    """Runs the actions. One instance per helper process."""

    def __init__(self, config: Config | None = None):
        self.config = config or Config.from_env()
        self.config.work_dir.mkdir(parents=True, exist_ok=True)
        self.config.worklist_out.mkdir(parents=True, exist_ok=True)
        self._worklists: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------ MM4
    def _installed(self) -> dict:
        exe, data = self.config.mm4_exe, self.config.mm4_data
        workspaces = []
        if data.is_dir():
            workspaces = sorted(p.name for p in data.iterdir() if p.is_dir())
        return {
            "installed": exe.is_file(),
            "mm4_exe": str(exe),
            "workspaces_dir": str(data) if data.is_dir() else None,
            "workspaces": workspaces,
        }

    # -------------------------------------------------------------- actions
    def health(self) -> dict:
        info = {
            "helper": "mm4-helper",
            "platform": "dd-method-manager",
            "actions": list(ACTIONS),
            "worklist_out": str(self.config.worklist_out),
            "checked_at": _now(),
            **self._installed(),
        }
        if not info["installed"]:
            info["reason"] = (
                f"No MM4 at {self.config.mm4_exe}. Worklists can still be written and checked here; "
                "loading and running them needs a PC with MM4.")
        if self.config.mm4_tcp_host:
            info["mm4"] = mm4state.application_state(self.config.mm4_tcp_host, self.config.mm4_tcp_port)
        else:
            info["mm4"] = {"reachable": False,
                           "reason": "MM4_TCP_HOST is not set, so the helper did not look for MM4's TCP server."}
        return info

    def check_spec(self, spec: dict, limits: dict | None = None) -> dict:
        if not isinstance(spec, dict):
            raise ActionError("spec must be an object")
        if limits is not None and not isinstance(limits, dict):
            raise ActionError("limits must be an object")
        return readiness(spec, limits)

    def create_worklist(self, spec: dict, limits: dict | None = None) -> dict:
        if not isinstance(spec, dict):
            raise ActionError("spec must be an object")
        limits = limits or {}
        if not isinstance(limits, dict):
            raise ActionError("limits must be an object")

        state = readiness(spec, limits)
        if not state["can_write"]:
            raise ActionError(
                "The worklist is missing something the format requires: "
                + "; ".join(m["question"] for m in state["missing"] if m["kind"] == "required"))

        try:
            worklist = Worklist.from_spec(spec)
        except WorklistError as exc:
            raise ActionError(str(exc)) from None

        rendered = worklist.to_csv()
        checks = run_checks(worklist, rendered, limits)

        worklist_id = uuid.uuid4().hex[:12]
        stem = SAFE_NAME.sub("-", worklist.name).strip("-") or "worklist"
        out = self.config.worklist_out
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{stem}-{worklist_id}.csv"
        if path.parent.resolve() != out.resolve():          # belt and braces
            raise ActionError("the worklist would be written outside the output folder", 500)
        path.write_text(rendered, encoding="utf-8", newline="")

        record = {
            "schema": WORKLIST_SCHEMA,
            "worklist_id": worklist_id,
            "name": worklist.name,
            "kind": worklist.kind,
            "code": worklist.a1,
            "plate": worklist.plate,
            "path": str(path),
            "created_at": _now(),
            "channels_instructed": len(worklist.channels),
            "csv": rendered,
            "method_variable": worklist.to_method_variable(),
            "how_to_load": (
                "In MM4, open the VVP step, go to Data In, and either pick this CSV file "
                "or paste the one-line form into the step's method variable. Then run the method "
                "yourself; this helper does not start anything."),
            **summarize(checks),
        }
        self._worklists[worklist_id] = {**record, "spec": spec, "limits": limits}
        self._write_index()
        return record

    def get_worklist(self, worklist_id: str) -> dict:
        entry = self._worklists.get(str(worklist_id))
        if not entry:
            raise ActionError("Unknown worklist id. This helper writes the ids it knows.", 404)
        return entry

    def list_worklists(self) -> dict:
        return {"worklists": [
            {k: entry[k] for k in ("worklist_id", "name", "kind", "code", "created_at",
                                   "channels_instructed", "problems", "gaps")}
            for entry in sorted(self._worklists.values(), key=lambda e: e["created_at"], reverse=True)
        ]}

    def _write_index(self) -> None:
        skip = {"spec", "limits", "csv", "method_variable", "checks"}
        self.config.worklists_index.write_text(
            json.dumps([{k: v for k, v in e.items() if k not in skip} for e in self._worklists.values()],
                       indent=2), encoding="utf-8")

    # ------------------------------------------------------------- dispatch
    def handlers(self) -> dict[str, Callable[..., dict]]:
        return {
            "health": self.health,
            "check_spec": self.check_spec,
            "create_worklist": self.create_worklist,
            "get_worklist": self.get_worklist,
            "list_worklists": self.list_worklists,
        }


__all__ = ["ACTIONS", "ActionError", "Helper", "WORKLIST_SCHEMA", "asdict"]
