"""Runs script_api.ps1 and cleans up after it."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from .config import Config
from .worktable import EvoError

POWERSHELL_32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "SysWOW64/WindowsPowerShell/v1.0/powershell.exe"
TIMEOUT_S = 40


def _api_processes() -> set[str]:
    listing = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Evoapi.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
    return {row.split('","')[1] for row in listing.splitlines() if row.lower().startswith('"evoapi.exe')}


def save_script(config: Config, worktable: str, steps: list[str], output: str) -> list[tuple]:
    """Saves the script; returns the labware EVOware says is on its worktable."""
    if not config.api_dll.is_file():
        raise EvoError("EVOware's API is not on this PC, so a native script cannot be saved.")
    before = _api_processes()
    config.work_dir.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(suffix=".steps", dir=config.work_dir)
    try:
        with os.fdopen(handle, "wb") as f:
            f.write("\n".join(steps).encode("latin-1"))
        done = subprocess.run(
            [str(POWERSHELL_32), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(Path(__file__).with_name("script_api.ps1")), str(config.api_dll), worktable, name, output],
            capture_output=True, text=True, encoding="oem", errors="replace", timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        for pid in _api_processes() - before:                # only the one we started
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
        raise EvoError("EVOware's API did not answer, usually because it is showing a message.") from None
    finally:
        os.unlink(name)
    if done.returncode or "SAVED" not in done.stdout:
        raise EvoError("EVOware's API could not save the script: " + " ".join(done.stderr.split())[:300])
    rows = (r.split("\t") for r in done.stdout.splitlines() if r.startswith("LAB\t"))
    return [(int(r[1]), int(r[2]) - 1, r[3], r[4]) for r in rows]       # sites from 0
