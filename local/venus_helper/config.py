"""Where the helper may read and write, and how it reaches VENUS.

Everything here is a deliberate boundary. The helper writes generated methods
and run recordings only under WORK_DIR, and reads vendor files only from the
VENUS installation paths it is told about.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Hamilton's Python bridge on this PC (method generation + WebAPI client).
#: Not part of this repository; it lives next to the VENUS installation.
DEFAULT_PYBRIDGE = Path(r"C:\Program Files (x86)\Hamilton\PyBridge")

#: VENUS needs generated methods inside its own Methods tree to resolve the
#: deck layout and libraries, so generated files go in one folder there.
DEFAULT_METHOD_OUT = Path(r"C:\Program Files (x86)\Hamilton\Methods\PyBridge\site")

#: Recordings and bookkeeping live in the repository, git-ignored.
DEFAULT_WORK_DIR = REPO_ROOT / ".local-helper"

#: Where a kept recording is published for the replay site.
REPLAY_DIR = REPO_ROOT / "public" / "runs"


@dataclass(frozen=True)
class Config:
    pybridge_dir: Path = DEFAULT_PYBRIDGE
    method_out: Path = DEFAULT_METHOD_OUT
    work_dir: Path = DEFAULT_WORK_DIR
    venus_api: str = "http://localhost:42400/api/vector/v3"
    #: Simulation only. The helper refuses to start a run when VENUS is
    #: configured to drive a real instrument.
    require_simulation: bool = True

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ.get
        return cls(
            pybridge_dir=Path(env("VENUS_PYBRIDGE_DIR", str(DEFAULT_PYBRIDGE))),
            method_out=Path(env("VENUS_METHOD_OUT", str(DEFAULT_METHOD_OUT))),
            work_dir=Path(env("VENUS_HELPER_WORK_DIR", str(DEFAULT_WORK_DIR))),
            venus_api=env("VENUS_API_BASE", "http://localhost:42400/api/vector/v3"),
            require_simulation=env("VENUS_ALLOW_INSTRUMENT", "") != "i-have-cleared-the-deck",
        )

    @property
    def runs_dir(self) -> Path:
        return self.work_dir / "runs"

    @property
    def methods_index(self) -> Path:
        return self.work_dir / "methods.json"
