"""Copy a recorded run into public/runs, so the public site can replay it.

A published recording is a real run that happened on this PC: the same JSON the
helper wrote, minus local absolute paths, plus an entry in public/runs/index.json.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .config import REPLAY_DIR

MAX_TRACE_LINES = 4000

#: The recording format every platform helper writes. Version 2 names the
#: platform in one block, so EVO and Method Manager runs read the same way.
SCHEMA = "lab-automation/method-run@2"

#: The folder part of any Windows path in the recording (trace lines carry
#: them) is replaced, so publishing a run does not publish this PC's layout.
#: Only the folders go: the file name is part of what the run shows.
_WINDOWS_DIRS = re.compile(r"[A-Za-z]:\\(?:[^\\\r\n\";]*\\)+")


def _shorten_paths(text: str) -> str:
    return _WINDOWS_DIRS.sub("…\\\\", text)


def sanitize(recording: dict) -> dict:
    """Drop this PC's file paths; keep everything the replay screens show."""
    out: dict[str, Any] = json.loads(json.dumps(recording))
    out["platform"] = platform_of(out)          # version-1 recordings are upgraded here
    out.pop("venus_version", None)
    out["schema"] = SCHEMA
    method = out.get("method") or {}
    if "path" in method:
        method["file"] = Path(method.pop("path")).name
    for line in out.get("trace") or []:
        for key in ("details", "step"):
            if isinstance(line.get(key), str):
                line[key] = _shorten_paths(line[key])
    for check in out.get("movement_checks") or []:
        if isinstance(check.get("actual"), str):
            check["actual"] = _shorten_paths(check["actual"])
    trace = out.get("trace") or []
    if len(trace) > MAX_TRACE_LINES:
        out["trace"] = trace[:MAX_TRACE_LINES]
        out["trace_truncated"] = len(trace)
    return out


def platform_of(recording: dict) -> dict:
    """The platform block, filled in from a version-1 recording if need be."""
    named = recording.get("platform")
    if isinstance(named, dict):
        return named
    spec_platform = (recording.get("spec") or {}).get("platform") or {}
    return {
        "id": spec_platform.get("id") or "hamilton-venus6",
        "name": spec_platform.get("name") or "Hamilton VENUS 6",
        "software_version": recording.get("venus_version"),
    }


def summary(recording: dict) -> dict:
    run, method, spec = recording.get("run") or {}, recording.get("method") or {}, recording.get("spec") or {}
    platform = platform_of(recording)
    prompt = ((spec.get("request") or {}).get("prompt") or "").strip()
    return {
        "id": recording.get("id"),
        "title": spec.get("title") or method.get("name"),
        "prompt": prompt[:220] + ("…" if len(prompt) > 220 else ""),
        "platform": platform.get("name"),
        "recorded_at": recording.get("recorded_at"),
        "software_version": platform.get("software_version"),
        "simulation": recording.get("simulation", True),
        "state": run.get("state"),
        "ok": run.get("ok"),
        "instrument_steps": method.get("instrument_steps"),
        "trace_lines": len(recording.get("trace") or []),
        "failed_movements": recording.get("failed_movements"),
    }


def publish(recording: dict, replay_dir: Path = REPLAY_DIR) -> Path:
    run_id = str(recording.get("id") or "")
    if not run_id.isalnum():
        raise ValueError("recording has no usable id")
    replay_dir.mkdir(parents=True, exist_ok=True)
    path = replay_dir / f"{run_id}.json"
    path.write_text(json.dumps(sanitize(recording), indent=2), encoding="utf-8")
    reindex(replay_dir)
    return path


def reindex(replay_dir: Path = REPLAY_DIR) -> Path:
    """Rebuild public/runs/index.json from the published recordings."""
    entries = []
    for file in sorted(replay_dir.glob("*.json")):
        if file.name == "index.json":
            continue
        try:
            entries.append(summary(json.loads(file.read_text(encoding="utf-8"))))
        except (OSError, json.JSONDecodeError):
            continue
    entries.sort(key=lambda e: e.get("recorded_at") or "", reverse=True)
    index = replay_dir / "index.json"
    index.write_text(json.dumps({"runs": entries}, indent=2), encoding="utf-8")
    return index
