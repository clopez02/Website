"""The fixed list of things this helper will do. None of them runs a script."""
from __future__ import annotations

import json
import re
from dataclasses import replace
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .bridge import save_script
from .checks import run_checks
from .config import SCRIPT_SUBFOLDER, Config
from .concentrations import expand
from .method import EVEN_VBS, build, one_script, parent, replay, stand_ins
from .csvscript import VBS, limits, play, read_csv, run_vbs, write_csv_steps
from .plan import make_plan, questions, worktable_path
from .recommend import recommend
from .script import loader_steps, read_steps_back, write_steps
from .worklist import read_gwl, write_gwl
from .worktable import EvoError, checksum_ok, read_labware, read_steps, read_worktable

ACTIONS = {
    "health": "whether EVOware is on this PC, and which scripts have a worktable to use",
    "read_worktable": "the labware on one script's worktable",
    "check_spec": "what is still needed before anything can be written",
    "recommend_output": "whether a worklist, a native script or the API fits, and why",
    "create_worklist": "write and check an EVOware worklist (.gwl)",
    "create_worklist_script": "write a worklist, and a small native script that loads and runs it",
    "create_method_script": "write a native script from parts (normalize from a CSV, serial dilution, stamp), "
                            "with every question at the start",
    "create_script": "write and check a native EVOware script (.esc) on a copy of a worktable",
    "create_csv_script": "write and check a native script that reads its volumes from a CSV when it runs",
    "get_output": "one output this helper wrote",
    "list_outputs": "everything this helper has written",
}


class ActionError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Helper:
    def __init__(self, config: Config | None = None):
        self.config = config or Config.from_env()
        self.outputs: dict[str, dict] = {}
        if self.config.index.is_file():
            self.outputs = json.loads(self.config.index.read_text(encoding="utf-8"))

    def health(self) -> dict:
        c = self.config
        return {
            "helper": "evo-helper", "platform": "tecan-evoware", "actions": list(ACTIONS),
            "installed": c.exe.is_file(), "api": c.api_dll.is_file(),
            "worktables": sorted(p.name for p in c.scripts.glob("*.esc")) if c.scripts.is_dir() else [],
            "worklist_out": str(c.worklist_out), "script_out": str(c.scripts / SCRIPT_SUBFOLDER),
            "can_simulate": False,
            "simulation": "Not built. EVOware needs a person to sign in before it will run anything.",
        }

    def read_worktable(self, name: str) -> dict:
        path = worktable_path(name, self.config)
        types = read_labware(self.config.database)
        return {"worktable": path.name, "checksum_ok": checksum_ok(path.read_bytes()),
                "steps": len(read_steps(path)),
                "labware": [{**vars(p), "wells": types[p.type].positions if p.type in types else None}
                            for p in read_worktable(path)]}

    def check_spec(self, spec: dict) -> dict:
        missing = questions(spec, self.config)
        problem = None
        if not missing:
            try:
                make_plan(spec, self.config)
            except EvoError as exc:
                problem = str(exc)
        return {"ready": not missing and not problem, "missing": missing, "problem": problem}

    def recommend_output(self, facts: dict) -> dict:
        return recommend(facts)

    def create_worklist(self, spec: dict) -> dict:
        spec, flagged = expand(spec)
        plan = make_plan(spec, self.config)
        text = write_gwl(plan)
        output_id, stem = self._name(plan.name)
        path = self.config.worklist_out / f"{stem}.gwl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("latin-1"))
        got = read_gwl(path.read_bytes().decode("latin-1"), plan)
        report = run_checks(plan, got, len(got))
        if flagged:
            report["checks"].append({"name": "not_pipetted", "status": "warning",
                                     "detail": f"{len(flagged)} wells left out. " + " ".join(flagged)})
        return self._record(output_id, plan.name, "worklist", path, report, text.splitlines(),
                            f"In the Script Editor, on the worktable {plan.worktable.name}, add a Worklist step, "
                            f"load this file, and set Get DiTi to {plan.tip_type}.")

    def create_worklist_script(self, spec: dict) -> dict:
        done = self.create_worklist(spec)
        if done["problems"]:
            raise ActionError("Not written: the worklist has problems.")
        plan = make_plan(expand(spec)[0], self.config)
        report = {k: done[k] for k in ("problems", "gaps", "checked_by")} | {"checks": list(done["checks"])}
        return self._save(plan, loader_steps(plan, Path(done["path"])), report)

    def create_script(self, spec: dict) -> dict:
        plan = make_plan(spec, self.config)
        steps = write_steps(plan)
        got, tips = read_steps_back(steps, plan)
        report = run_checks(plan, got, tips)
        if report["problems"]:           # nothing goes in EVOware's folder unless it is clean
            raise ActionError("Not written: " + " ".join(
                c["detail"] for c in report["checks"] if c["status"] == "problem"))
        return self._save(plan, steps, report)

    def csv_plan(self, spec: dict) -> tuple:
        """What the CSV asks for right now, as a plan."""
        gaps = [k for k in ("csv", "source", "dest") if not spec.get(k)]
        if gaps:
            raise ActionError(f"Still needed: {', '.join(gaps)}.")
        csv_path, source, dest = Path(spec["csv"]).resolve(), str(spec["source"]), str(spec["dest"])
        # A first plan with one stand-in transfer checks the deck, tip and liquid class.
        probe = make_plan({**spec, "transfers": [
            {"source": source, "source_well": 1, "dest": dest, "dest_well": 1, "volume_ul": 1}]}, self.config)
        samples, rows = read_csv(csv_path, spec.get("samples"), probe.kind(dest))
        plan = make_plan({**spec, "transfers": [{"source": source, "source_well": 1, "dest": dest, **r}
                                                for r in rows]}, self.config)
        return plan, csv_path, source, dest, samples

    def create_csv_script(self, spec: dict) -> dict:
        """`csv`, `source` and `dest` take the place of `transfers`."""
        plan, csv_path, source, dest, samples = self.csv_plan(spec)
        vbs = self.config.scripts / SCRIPT_SUBFOLDER / VBS.name
        steps = write_csv_steps(plan, source, dest, csv_path, vbs, samples)
        got, tips = [], 0
        for turn, volumes in enumerate(run_vbs(csv_path, samples, *limits(plan))):
            moved, used = read_steps_back(play(steps, volumes), plan, {"columns1": turn})
            got, tips = got + moved, tips + used
        report = run_checks(plan, got, tips)
        if report["problems"]:
            raise ActionError("Not written: " + " ".join(
                c["detail"] for c in report["checks"] if c["status"] == "problem"))
        vbs.parent.mkdir(exist_ok=True)
        vbs.write_bytes(VBS.read_bytes())
        return self._save(plan, steps, report)

    def method_plan(self, spec: dict):
        """The parts of a method, and the plan of everything they should move."""
        if not spec.get("parts"):
            raise ActionError("Still needed: parts.")
        first = spec["parts"][0]
        label = first.get("source") or first.get("plate")
        probe = make_plan({**spec, "transfers": [{"source": label, "source_well": 1, "dest": label, "dest_well": 1,
                                                  "volume_ul": 1}]}, self.config)
        if probe.channels != 8:
            raise ActionError("A method script needs 8 channels.")
        parts = build(spec, probe, self.config.scripts / SCRIPT_SUBFOLDER)
        return parts, replace(probe, transfers=[t for p in parts for t in p.transfers])

    def create_method_script(self, spec: dict) -> dict:
        parts, plan = self.method_plan(spec)
        folder = self.config.scripts / SCRIPT_SUBFOLDER
        files = [folder / f"{self._name(p.title)[1]}.esc" for p in parts]
        steps = one_script(parts) if len(parts) == 1 else parent(parts, files)
        flat, stopped = replay(steps, plan, stand_ins(folder, parts, plan), dict(zip(map(str, files), [p.steps for p in parts])))
        report = run_checks(plan, *read_steps_back(flat, plan))
        if report["problems"] or stopped:
            raise ActionError("Not written: " + (" ".join(
                c["detail"] for c in report["checks"] if c["status"] == "problem") or "the script stops itself."))
        folder.mkdir(exist_ok=True)
        for vbs in (VBS, EVEN_VBS):
            (folder / vbs.name).write_bytes(vbs.read_bytes())
        if len(parts) > 1:
            for part, file in zip(parts, files):
                save_script(self.config, plan.worktable.name, [f'Comment("{part.title}");', *part.steps],
                            f"{SCRIPT_SUBFOLDER}\\{file.name}")
                if not file.is_file():
                    raise ActionError(f"{file.name} was not saved.")
        return self._save(plan, steps, report)

    def _save(self, plan, steps: list[str], report: dict) -> dict:
        output_id, stem = self._name(plan.name)
        folder = self.config.scripts / SCRIPT_SUBFOLDER
        folder.mkdir(exist_ok=True)
        path = folder / f"{stem}.esc"
        if path.exists():
            raise ActionError(f"{path.name} already exists.", 409)
        deck = save_script(self.config, plan.worktable.name, steps, f"{SCRIPT_SUBFOLDER}\\{path.name}")
        same_deck = {(p.grid, p.site, p.type, p.label) for p in plan.placed.values()} <= set(deck)
        saved = path.is_file() and checksum_ok(path.read_bytes()) and read_steps(path) == steps
        report["checks"].insert(0, {
            "name": "saved_file", "status": "ok" if saved and same_deck else "problem",
            "detail": "EVOware's API saved every step unchanged, signed the file, and sees the same worktable."
            if saved and same_deck else "The saved file is not what was sent to EVOware's API."})
        report["problems"] += not (saved and same_deck)
        return self._record(output_id, plan.name, "script", path, report, steps,
                            f"Open {SCRIPT_SUBFOLDER}\\{path.name} in the EVOware Script Editor.")

    def get_output(self, output_id: str) -> dict:
        if output_id not in self.outputs:
            raise ActionError("This helper has not written that.", 404)
        return self.outputs[output_id]

    def list_outputs(self) -> dict:
        keep = ("id", "name", "kind", "path", "created_at", "problems", "gaps")
        return {"outputs": [{k: o[k] for k in keep} for o in reversed(self.outputs.values())]}

    @staticmethod
    def _name(name: str) -> tuple[str, str]:
        output_id = uuid.uuid4().hex[:8]
        stem = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:40] or "evo"
        return output_id, f"{stem}-{output_id}"

    def _record(self, output_id, name, kind, path, report, lines, next_step) -> dict:
        record = {"id": output_id, "name": name, "kind": kind, "path": str(path),
                  "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "lines": lines, "next": next_step, "simulated": False, **report}
        self.outputs[output_id] = record
        self.config.work_dir.mkdir(parents=True, exist_ok=True)
        self.config.index.write_text(json.dumps(self.outputs, indent=1), encoding="utf-8")
        return record
