"""Reading MM4's state, and nothing more.

MM4's TCP server speaks one JSON object each way per connection
("MethodManager 4 Raw TCP/IP Socket Communication API", December 2022). Of its
sixteen commands this module sends exactly one: GetApplicationState, number 5.
It takes no password, changes nothing, and answers with the workspace name, the
worktables and a bit field saying whether MM4 is in Test mode.

StartMethod, StopMethod, SetVariable, InitializeHardware, ConnectHardware and
ClearErrors are deliberately not here. Starting a method moves a real
instrument, and nothing in this repository is allowed to do that.
"""
from __future__ import annotations

import json
import socket

GET_APPLICATION_STATE = 5

#: MM4RemoteApplicationState, as the vendor document defines it.
FLAGS = [
    (0x0001, "workspace loaded"),
    (0x0002, "Test mode, not execute mode"),
    (0x0004, "method running"),
    (0x0008, "method paused"),
    (0x0010, "method paused on an error"),
    (0x0020, "waiting for someone at MM4"),
    (0x0040, "E-stop engaged"),
    (0x0080, "devices ready"),
    (0x0100, "initializing"),
]
SIMULATION_MODE = 0x0002

#: MM4RemoteError values this command can answer with.
ERRORS = {0: "OK", 1: "no workspace loaded", 2: "application blocked", 19: "application error"}


def describe(state: int) -> list[str]:
    return [text for flag, text in FLAGS if state & flag]


def application_state(host: str, port: int = 47000, timeout: float = 3.0) -> dict:
    """Ask MM4 what it is doing. Read only."""
    request = json.dumps({"Command": GET_APPLICATION_STATE}).encode("ascii")
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(request)
            chunks = b""
            while len(chunks) < 65536:
                part = sock.recv(8192)
                if not part:
                    break
                chunks += part
                try:
                    reply = json.loads(chunks.decode("ascii", "replace").strip())
                    break
                except json.JSONDecodeError:
                    continue
            else:
                return {"reachable": False, "reason": "MM4 sent more than this helper will read."}
    except OSError as exc:
        return {"reachable": False, "reason": f"No MM4 TCP server answered at {host}:{port} ({exc})."}

    if not isinstance(reply, dict):
        return {"reachable": False, "reason": "MM4 answered with something that is not a JSON object."}

    state = int(reply.get("ApplicationState") or 0)
    error = reply.get("Error")
    error = int(error) if isinstance(error, (int, float)) else None
    return {
        "reachable": True,
        "workspace": reply.get("Item") or None,
        "worktables": [w.strip() for w in str(reply.get("Result") or "").split(",") if w.strip()],
        "application_state": state,
        "state_flags": describe(state),
        "test_mode": bool(state & SIMULATION_MODE),
        "error": ERRORS.get(error, error),
    }
