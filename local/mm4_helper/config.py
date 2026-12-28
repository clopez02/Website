"""Where the MM4 helper may read and write, and how it looks for MM4.

Every path here is a deliberate boundary. The helper writes worklists only
under WORKLIST_OUT and its own bookkeeping only under WORK_DIR. It reads MM4's
installation paths to answer "is MM4 here", and nothing else.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Where MM4 installs itself on a Lynx PC.
DEFAULT_MM4_EXE = Path(r"C:\Program Files (x86)\Dynamic Devices\MethodManager4\MethodManager.DX.exe")

#: MM4's workspaces. PyLynx uses the same variable name (MM4_DATA_PATH) for it.
DEFAULT_MM4_DATA = Path(r"C:\MethodManager4\Workspaces")

#: Generated worklists. A folder of the helper's own: MM4's Data In tab is
#: pointed at it by hand, so nothing is written into a workspace.
DEFAULT_WORKLIST_OUT = REPO_ROOT / ".local-helper" / "mm4-worklists"

#: Bookkeeping and saved checks, git-ignored.
DEFAULT_WORK_DIR = REPO_ROOT / ".local-helper"


@dataclass(frozen=True)
class Config:
    mm4_exe: Path = DEFAULT_MM4_EXE
    mm4_data: Path = DEFAULT_MM4_DATA
    worklist_out: Path = DEFAULT_WORKLIST_OUT
    work_dir: Path = DEFAULT_WORK_DIR

    #: Host and port of MM4's TCP server, when one is switched on. The helper
    #: only ever sends GetApplicationState (command 5), which takes no password
    #: and changes nothing. Off unless MM4_TCP_HOST is set.
    mm4_tcp_host: str | None = None
    mm4_tcp_port: int = 47000

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ.get
        host = env("MM4_TCP_HOST") or None
        return cls(
            mm4_exe=Path(env("MM4_EXE", str(DEFAULT_MM4_EXE))),
            mm4_data=Path(env("MM4_DATA_PATH", str(DEFAULT_MM4_DATA))),
            worklist_out=Path(env("MM4_WORKLIST_OUT", str(DEFAULT_WORKLIST_OUT))),
            work_dir=Path(env("MM4_HELPER_WORK_DIR", str(DEFAULT_WORK_DIR))),
            mm4_tcp_host=host,
            mm4_tcp_port=int(env("MM4_TCP_PORT", "47000")),
        )

    @property
    def worklists_index(self) -> Path:
        return self.work_dir / "mm4-worklists.json"
