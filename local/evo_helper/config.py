"""Where the EVO helper may read and write.

It reads EVOware's worktables, labware and liquid classes. It writes in two
places only: worklists under WORKLIST_OUT, and native scripts in one subfolder
of EVOware's scripts folder, because EVOware's API saves nowhere else.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INSTALL = Path(r"C:\Program Files (x86)\Tecan\EVOware")
DEFAULT_DATABASE = Path(r"C:\ProgramData\Tecan\EVOware\database")
DEFAULT_WORK_DIR = REPO_ROOT / ".local-helper"

#: The only subfolder of EVOware's scripts folder this helper writes into.
SCRIPT_SUBFOLDER = "EvoAgent"


@dataclass(frozen=True)
class Config:
    install: Path = DEFAULT_INSTALL
    database: Path = DEFAULT_DATABASE
    work_dir: Path = DEFAULT_WORK_DIR
    worklist_out: Path = DEFAULT_WORK_DIR / "evo-worklists"
    sim_user: str = "agent"          # an EVOware user with no password, for simulation only

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ.get
        work = Path(env("EVO_HELPER_WORK_DIR", str(DEFAULT_WORK_DIR)))
        return cls(
            install=Path(env("EVOWARE_DIR", str(DEFAULT_INSTALL))),
            database=Path(env("EVOWARE_DATABASE", str(DEFAULT_DATABASE))),
            work_dir=work,
            worklist_out=Path(env("EVO_WORKLIST_OUT", str(work / "evo-worklists"))),
            sim_user=env("EVO_SIM_USER", "agent"),
        )

    @property
    def exe(self) -> Path:
        return self.install / "Evoware.exe"

    @property
    def api_dll(self) -> Path:
        return self.install / "API" / "Interop.Evoapi.dll"

    @property
    def scripts(self) -> Path:
        return self.database / "scripts"

    @property
    def output(self) -> Path:
        """Where EVOware's Export Data step writes its reports."""
        return self.database.parent / "output"

    @property
    def index(self) -> Path:
        return self.work_dir / "evo-outputs.json"
