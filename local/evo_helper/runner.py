"""Hands scripts to evo_runner.ps1, which keeps EVOware open on EVOsim and runs them in turn.

A run without a person must not open a message box. Three things did:

* The Sunrise reader, when it is switched on, claims grid 1. With a carrier there, EVOware opens a box
  at every start. In the copy that runs, grid 1 is empty. Tip racks that stood there take the place of a
  carrier of the same kind that the script does not use. Nothing else moves.
* EVOware counts tips across runs, and asks for new ones when the racks are used up. The copy
  starts by telling it that the racks are full, which is true of a simulated deck only.
* A question at the start, or a User Prompt, waits for an answer. Such a script is refused.

Every other step, and the place of everything else, is the same as in the script for the lab.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from pathlib import Path

from .bridge import save_script
from .config import SCRIPT_SUBFOLDER, Config
from .plan import Plan
from .worktable import EvoError, checksum_ok, read_steps, read_worktable

WARM_UP = "runner-warm-up.esc"
READER_GRID = 1                  # where EVOware puts the Sunrise, whatever the worktable says
HEARTBEAT_S = 30


def jobs(config: Config) -> Path:
    return config.work_dir / "evo-jobs"


def status(config: Config) -> dict:
    """What the runner last said, or that it is not open."""
    try:
        found = json.loads((jobs(config) / "status.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        found = {"state": "closed", "note": ""}
    waits = found["state"] in ("starting", "sign-in", "initialize")      # these wait for a person, without a heartbeat
    if not waits and found["state"] != "closed" and time.time() - found.get("seen", 0) > HEARTBEAT_S:
        found = {"state": "closed", "note": "The runner has stopped answering."}
    return {k: found.get(k, "") for k in ("state", "job", "note")}


def clear_grid(text: str, used: set[str], tips: set[str], grid: int = READER_GRID) -> str:
    """A worktable script's text with nothing on `grid`. `used` and `tips` are the labels and tip types the script needs."""
    lines = text.split("\r\n")
    at = lines.index("--{ CFG }--") + 2
    ids = lines[at].split(";")                       # "14", then the carrier on each grid, or -1
    where, rows = at + 1, []
    for _ in range(len(lines[at].rstrip(";").split(";")) - 1):
        size = 1 if lines[where].split(";")[1] == "0" else 2
        rows.append(lines[where:where + size])
        where += size

    def needed(n: int) -> tuple[bool, bool]:
        """Whether the script uses a tip rack on that grid, and whether it uses anything else there."""
        if len(rows[n]) == 1:
            return False, False
        kinds, labels = rows[n][0].split(";")[2:], rows[n][1].split(";")[1:]
        return bool(tips & set(kinds)), bool((used - {""}) & {x for k, x in zip(kinds, labels) if k and k not in tips})

    if ids[grid + 1] == "-1":
        return text
    racks, other = needed(grid)
    if other:
        raise EvoError(f"The script uses labware on grid {grid}, which the Sunrise reader claims, so it cannot run without a person.")
    if racks:
        free = [n for n in range(len(rows)) if n != grid and ids[n + 1] == ids[grid + 1] and needed(n) == (False, False)]
        if not free:
            raise EvoError(f"The script's tips are on grid {grid}, which the Sunrise reader claims, and no other carrier of that kind is free.")
        rows[free[0]] = rows[grid]
    ids[grid + 1], rows[grid] = "-1", ["998;0;"]
    return "\r\n".join([*lines[:at], ";".join(ids), *(x for r in rows for x in r), *lines[where:]])


def quiet_deck(config: Config, worktable: Path, used: set[str] = frozenset(), tips: set[str] = frozenset()) -> Path:
    """The worktable with grid 1 empty, signed by EVOware's API. Made again when what goes into it changes."""
    folder = config.scripts / SCRIPT_SUBFOLDER
    data = clear_grid(worktable.read_bytes().decode("latin-1"), set(used), set(tips)).encode("latin-1")
    deck = folder / f"runner-deck-{hashlib.sha256(data).hexdigest()[:10]}.esc"
    if deck.is_file() and checksum_ok(deck.read_bytes()):
        return deck
    folder.mkdir(exist_ok=True)
    source = folder / "runner-deck-unsigned.esc"
    source.write_bytes(data)
    try:
        wanted = read_worktable(source)
        save_script(config, f"{SCRIPT_SUBFOLDER}\\{source.name}", [], f"{SCRIPT_SUBFOLDER}\\{deck.name}")
    except EvoError:
        deck.unlink(missing_ok=True)
        raise
    finally:
        source.unlink()
    if read_worktable(deck) != wanted:
        deck.unlink()
        raise EvoError("EVOware did not accept the deck for the runner as it was laid out.")
    return deck


def questions(steps: list[str]) -> list[str]:
    """Steps that would wait for a person."""
    asked = [x for x in steps if re.match(r'Variable\([^,]+,(?:"[^"]*"|[^,]*),1,', x)]
    return asked + [x for x in steps if x.startswith("UserPrompt(")]


def full_racks(steps: list[str], placed: list) -> list[str]:
    """Each tip type the script picks up starts at the first tip of its first rack."""
    out = []
    for tip in dict.fromkeys(re.findall(r'GetDITI2\([^,]+,"([^"]+)"', "\n".join(steps))):
        first = min((p for p in placed if p.type == tip), key=lambda p: (p.grid, p.site))
        out.append(f'Set_DITI_Counter2("{tip}","{first.grid}","{first.site + 1}","1",0);')
    return out


def make_twin(config: Config, script: Path, plan: Plan) -> Path:
    """The copy that runs: the same steps, with nothing that waits for a person."""
    steps = read_steps(script)
    if questions(steps):
        raise EvoError("This script asks a question when it runs. Write it with its answers in it to run it without a person.")
    if any(x.startswith("Subroutine(") for x in steps):
        raise EvoError("Scripts with subroutines cannot run without a person yet.")
    used = {plan.waste, *(x for t in plan.transfers for x in (t.source, t.dest))}
    tips = {p.tip_type for p in plan.tools.values()}
    deck = quiet_deck(config, plan.worktable, used, tips)
    placed, before = read_worktable(deck), read_worktable(plan.worktable)
    if [p for p in placed if p.label in used] != [p for p in before if p.label in used]:
        raise EvoError("The deck for the runner moved labware that the script uses.")
    twin = script.with_name(f"{script.stem}-sim.esc")
    wanted = ['Comment("Simulation only. Grid 1 is empty and the tip racks are full");', *full_racks(steps, placed), *steps]
    save_script(config, f"{SCRIPT_SUBFOLDER}\\{deck.name}", wanted, f"{SCRIPT_SUBFOLDER}\\{twin.name}")
    if not checksum_ok(twin.read_bytes()) or read_steps(twin) != wanted or read_worktable(twin) != placed:
        twin.unlink()
        raise EvoError("The copy for the simulator is not the same as the script.")
    return twin


def make_warm_up(config: Config, worktable: Path) -> Path:
    deck = quiet_deck(config, worktable)
    save_script(config, f"{SCRIPT_SUBFOLDER}\\{deck.name}", ['Comment("The runner is ready");'], f"{SCRIPT_SUBFOLDER}\\{WARM_UP}")
    return config.scripts / SCRIPT_SUBFOLDER / WARM_UP


def run(config: Config, script: Path, limit_s: float = 3600, wait=time.sleep) -> dict:
    """Gives the script to the runner and waits for it to end."""
    now = status(config)
    if now["state"] not in ("ready", "busy"):
        raise EvoError(f"The EVOsim runner is not ready ({now['state']}). {now['note'] or 'Start local/evo_runner.ps1 on the PC.'}")
    job, folder = uuid.uuid4().hex[:8], jobs(config)
    content = {"id": job, "script": script.name, "sha256": hashlib.sha256(script.read_bytes()).hexdigest().upper()}
    waiting, result = folder / f"job-{job}.json", folder / f"result-{job}.json"
    part = folder / f"{job}.part"
    part.write_text(json.dumps(content), encoding="utf-8")
    part.replace(waiting)
    until = time.time() + limit_s
    while time.time() < until:
        if result.is_file():
            done = json.loads(result.read_text(encoding="utf-8-sig"))
            result.unlink()
            if done["ended"] != "done":
                raise EvoError(f"The simulation ended with: {done['ended']}. {done['note']}".strip())
            return done
        now = status(config)
        if now["state"] in ("stuck", "closed"):
            waiting.unlink(missing_ok=True)
            raise EvoError(f"The simulation did not finish. {now['note'] or 'The runner was closed.'}")
        wait(1)
    waiting.unlink(missing_ok=True)
    raise EvoError("The simulation took too long.")
