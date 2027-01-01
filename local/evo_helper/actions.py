"""The fixed list of things this helper will do. Only `simulate_method` runs anything, on EVOsim."""
from __future__ import annotations

import json
import os
import re
import subprocess
import uuid
from base64 import b64encode
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from . import intake, mca, pool, reader, runner
from .bridge import save_script
from .checks import run_checks
from .config import SCRIPT_SUBFOLDER, Config
from .concentrations import expand
from .method import EVEN_VBS, build, one_script, parent, replay, stand_ins
from .dilution import BASE_DF, TOTAL_UL
from .factor import FACTOR_VBS, SAMPLE_TIP
from .csvscript import VBS, limits, play, read_csv, run_vbs, write_csv_steps
from .moves import read_moves
from .plan import add_tool, groups, make_plan, questions, worktable_path
from .recommend import recommend
from .report import compare_exports, export_step, in_words, printout, read_export
from .runlog import START, compare, read_run
from .split import SPLIT_VBS, split_plan
from .script import loader_steps, read_steps_back, write_steps
from .tubes import transfers as tube_transfers
from .worklist import read_gwl, write_gwl
from .worktable import EvoError, checksum_ok, read_labware, read_steps, read_worktable, well_name

ACTIONS = {
    "health": "whether EVOware is on this PC, and which scripts have a worktable to use",
    "read_worktable": "the labware on one script's worktable",
    "check_spec": "what is still needed before anything can be written",
    "screen_dilution": "what a dilution request still has to say (head, RoMa, plates, wells, reads, factor), or the finished request",
    "recommend_output": "whether a worklist, a native script or the API fits, and why",
    "create_worklist": "write and check an EVOware worklist (.gwl), from transfers or from a file of moves",
    "create_worklist_script": "write a worklist, and a small native script that loads and runs it",
    "create_method_script": "write a native script from parts (normalize from a CSV, volumes over one transfer from a CSV, serial dilution, "
                            "dilute samples by a factor, stamp), with every question in one menu at the start",
    "create_tube_worklist": "write a worklist that moves tubes to a plate, from a file or one to one",
    "create_pool_script": "write a native script that combines picks from several wells in one well, and mixes it",
    "create_pool_worklist": "write the same picks as a worklist, without the mix, and a script that runs it",
    "create_mca_dilution": "write a script that dilutes whole plates with the MCA96, into 96 or 384 well plates, "
                           "with the two nested tip scripts it calls",
    "simulate_method": "write a method script, run it on EVOsim, and return the script, a print of it and the results",
    "simulate": "write one of the scripts that asks nothing, run it on EVOsim through the runner, and compare EVOware's log with the request",
    "runner_status": "whether the EVOsim runner is ready, busy, or waiting for a person",
    "create_script": "write and check a native EVOware script (.esc) on a copy of a worktable",
    "create_csv_script": "write and check a native script that reads its volumes from a CSV when it runs",
    "get_output": "one output this helper wrote",
    "list_outputs": "everything this helper has written",
}

#: What `simulate` can write and run. Each asks nothing when it runs.
SIMULATED = ("create_script", "create_worklist_script", "create_tube_worklist", "create_pool_script", "create_pool_worklist")

#: Starts a script through EVOware's API, and refuses unless EVOware is connected to EVOsim.
STARTER = Path(__file__).resolve().parents[1] / "start_evo_script.ps1"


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
            "can_simulate": c.api_dll.is_file(),
            "simulation": "EVOsim must be open and EVOware closed. A person presses OK in two EVOware boxes at the start.",
        }

    def read_worktable(self, name: str) -> dict:
        path = worktable_path(name, self.config)
        types = read_labware(self.config.database)
        return {"worktable": path.name, "checksum_ok": checksum_ok(path.read_bytes()),
                "steps": len(read_steps(path)),
                "labware": [{**vars(p), "wells": types[p.type].positions if p.type in types else None}
                            for p in read_worktable(path)]}

    def check_spec(self, spec: dict) -> dict:
        if "format" in spec:                 # the MCA96
            missing, problem = mca.missing(spec), None
            if not missing:
                try:
                    mca.wanted(spec)
                except EvoError as exc:
                    problem = str(exc)
            return {"ready": not missing and not problem, "missing": missing, "problem": problem}
        missing = questions(spec, self.config)
        problem = None
        if not missing:
            try:
                make_plan(spec, self.config)
            except EvoError as exc:
                problem = str(exc)
        return {"ready": not missing and not problem, "missing": missing, "problem": problem}

    def screen_dilution(self, answers: dict) -> dict:
        """The answers from the prompt. Also tries the finished request, so a refusal comes before anything is written."""
        template = self.template("dilution")
        for k in ("total_ul", "base_df"):
            template.pop(k)
        done = intake.screen(answers, template)
        if done["ready"]:
            if done["action"] == "create_mca_dilution":
                mca.wanted(done["spec"])
                done["read_plates"] = mca.reads_map(done["spec"])
            else:
                parts, _ = self.method_plan(done["spec"])
                done["read_plates"] = parts[0].reads
        return done

    def recommend_output(self, facts: dict) -> dict:
        return recommend(facts)

    def create_worklist(self, spec: dict) -> dict:
        spec, flagged = self.expand(spec)
        plan = self.worklist_plan(spec)
        text = write_gwl(plan)
        output_id, stem = self._name(plan.name)
        path = self.config.worklist_out / f"{stem}.gwl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("latin-1"))
        got = read_gwl(path.read_bytes().decode("latin-1"), plan)
        report = run_checks(plan, got, len(groups(got)))
        if flagged:
            report["checks"].append({"name": "not_pipetted", "status": "warning",
                                     "detail": f"{len(flagged)} wells left out. " + " ".join(flagged)})
        return self._record(output_id, plan.name, "worklist", path, report, text.splitlines(),
                            f"In the Script Editor, on the worktable {plan.worktable.name}, add a Worklist step, "
                            f"load this file, and set Get DiTi to {plan.tip_type}.")

    def expand(self, spec: dict) -> tuple[dict, list[str]]:
        """A request with its transfers worked out from a file, when it names one."""
        if not spec.get("moves_csv"):
            return expand(spec)
        path = worktable_path(spec.get("worktable"), self.config)
        waste = {"source": spec.get("waste"), "source_well": 1, "dest": spec.get("waste"), "dest_well": 1, "volume_ul": 1}
        moves, left_out = read_moves(spec["moves_csv"], make_plan({**spec, "worktable": path.name, "transfers": [waste]}, self.config))
        return {**spec, "transfers": moves}, left_out

    def worklist_plan(self, spec: dict):
        """With `well_max_ul`, what the destination wells hold, volumes over one transfer are split."""
        plan = make_plan(spec, self.config)
        return split_plan(plan, float(spec["well_max_ul"]), spec.get("max_transfer_ul")) if spec.get("well_max_ul") else plan

    def create_worklist_script(self, spec: dict) -> dict:
        done = self.create_worklist(spec)
        if done["problems"]:
            raise ActionError("Not written: the worklist has problems.")
        plan = self.worklist_plan(self.expand(spec)[0])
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
        label = first.get("source") or first.get("plate") or first.get("diluent")
        probe = make_plan({**spec, "transfers": [{"source": label, "source_well": 1, "dest": label, "dest_well": 1,
                                                  "volume_ul": 1}]}, self.config)
        if probe.channels != 8:
            raise ActionError("A method script needs 8 channels.")
        if any(p.get("do") == "dilute_samples" for p in spec["parts"]):
            small = {**SAMPLE_TIP, **(spec.get("sample_tips") or {})}
            probe = add_tool(probe, small["type"], small["liquid_class"], self.config)
        parts = build(spec, probe, self.config.scripts / SCRIPT_SUBFOLDER)
        return parts, replace(probe, transfers=[t for p in parts for t in p.transfers])

    def create_method_script(self, spec: dict) -> dict:
        parts, plan = self.method_plan(spec)
        folder = self.config.scripts / SCRIPT_SUBFOLDER
        files = [folder / f"{self._name(p.title)[1]}.esc" for p in parts]
        steps = one_script(parts) if len(parts) == 1 else parent(parts, files)
        steps += [export_step(steps if len(parts) == 1 else [s for p in parts for s in p.steps], plan)]
        flat, stopped = replay(steps, plan, stand_ins(folder, parts, plan), dict(zip(map(str, files), [p.steps for p in parts])))
        fetched = Counter(s.split('"')[1] for s in flat if s.startswith("GetDITI2(") for _ in range(int(re.match(r"GetDITI2\((\d+)", s)[1]).bit_count()))
        report = run_checks(plan, *read_steps_back(flat, plan), fetched)
        if report["problems"] or stopped:
            raise ActionError("Not written: " + (" ".join(
                c["detail"] for c in report["checks"] if c["status"] == "problem") or "the script stops itself."))
        report["read_plates"] = {k: v for p in parts for k, v in p.reads.items()}
        folder.mkdir(exist_ok=True)
        for vbs in (VBS, EVEN_VBS, FACTOR_VBS, SPLIT_VBS):
            (folder / vbs.name).write_bytes(vbs.read_bytes())
        if len(parts) > 1:
            for part, file in zip(parts, files):
                save_script(self.config, plan.worktable.name, [f'Comment("{part.title}");', *part.steps],
                            f"{SCRIPT_SUBFOLDER}\\{file.name}")
                if not file.is_file():
                    raise ActionError(f"{file.name} was not saved.")
        return self._save(plan, steps, report)

    def create_tube_worklist(self, spec: dict) -> dict:
        """`racks` and `dest` take the place of `transfers`, with `tubes_csv`, or `samples` and `volume_ul`."""
        return self.create_worklist_script(self.tube_spec(spec))

    def tube_spec(self, spec: dict) -> dict:
        gaps = [k for k in ("racks", "dest") if not spec.get(k)]
        if gaps:
            raise ActionError(f"Still needed: {', '.join(gaps)}.")
        labels = [*spec["racks"], spec["dest"]]
        probe = make_plan({**spec, "transfers": [{"source": x, "source_well": 1, "dest": x, "dest_well": 1, "volume_ul": 1}
                                                for x in labels]}, self.config)
        return {**spec, "transfers": tube_transfers(spec, probe)}

    def pool_plan(self, spec: dict):
        """The steps that fill a pool, and the plan of every transfer they make."""
        plan = make_plan(pool.plan_spec(spec), self.config)
        steps, done = pool.steps(spec, plan)
        to = plan.transfers[0]
        top, tip = pool.height(self.config.database, plan.kind(to.dest).name, done["pool"])
        if tip - top < pool.CLEARANCE_MM:
            raise EvoError(f"The pool would stand {top:.1f} mm high, and the tips dispense at {tip:.1f} mm. "
                           f"They need {pool.CLEARANCE_MM:g} mm of air between them to stay clean.")
        done["checks"] = [
            {"name": "pool_volume", "status": "ok", "detail": f"The pool is {done['pool']:g} uL, and its well holds {done['well_max']:g} uL."},
            {"name": "above_liquid", "status": "ok", "detail": f"The full pool stands {top:.1f} mm high and the tips dispense at {tip:.1f} mm, "
                                                               "from the heights in EVOware's labware list. Worked out, not measured."},
            {"name": "source_volumes", "status": "ok" if spec.get("source_ul") is not None else "gap",
             "detail": f"Every pick is within the {spec['source_ul']} uL in its source well." if spec.get("source_ul") is not None
             else "Not checked: what the source wells hold was not given."}]
        return steps, replace(plan, transfers=pool.parts(plan, done)), done

    def _pool_report(self, report: dict, done: dict) -> dict:
        report["checks"] = [c for c in report["checks"] if c["name"] != "well_volumes"] + done["checks"]
        report["gaps"] = sum(c["status"] == "gap" for c in report["checks"])
        return report

    def create_pool_script(self, spec: dict) -> dict:
        """`picks`, `dest`, `dest_well` and `well_max_ul` take the place of `transfers`."""
        steps, plan, done = self.pool_plan(spec)
        steps = [f'Comment("{re.sub(r"[^A-Za-z0-9 ._-]", " ", plan.name)[:60]}");', *steps]
        steps += [export_step(steps, plan)]
        flat, stopped = replay(steps, plan, {}, {})
        report = self._pool_report(run_checks(plan, *read_steps_back(flat, plan)), done)
        shared = pool.one_source_each(pool.step_moves(flat, plan))
        report["checks"].append({"name": "one_source_per_tip", "status": "problem" if shared else "ok",
                                 "detail": shared[0] if shared else "No tip goes into two wells."})
        report["problems"] += bool(shared)
        if report["problems"] or stopped:
            raise ActionError("Not written: " + (" ".join(
                c["detail"] for c in report["checks"] if c["status"] == "problem") or "the script stops itself."))
        return self._save(plan, steps, report)

    def create_pool_worklist(self, spec: dict) -> dict:
        """A worklist cannot hold a Mix step, so the request has to say that the pool is not mixed."""
        if spec.get("mix", True) is not False:
            raise ActionError("A worklist does not mix the pool. Ask for the native script, or set mix to false.")
        _, plan, done = self.pool_plan(spec)
        rows = [{"source": t.source, "source_well": t.source_pos, "dest": t.dest, "dest_well": t.dest_pos, "volume_ul": t.volume_ul}
                for t in plan.transfers]
        out = self.create_worklist_script({k: v for k, v in spec.items() if k not in ("picks", "well_max_ul")} | {"transfers": rows})
        return self._pool_report(out, done)

    def create_mca_dilution(self, spec: dict) -> dict:
        """`roma` (yes or no, from the user), `factor`, `plates`, `format` (96 or 384) and `first_tips`. The deck is this helper's own."""
        if mca.missing(spec):
            raise ActionError("Still needed: roma. " + " ".join(mca.missing(spec)[0][k] for k in ("question", "why")))
        tips, kinds = mca.tips_for(spec), mca.kinds_from(self.config)
        folder, (_, tips_on, tips_off) = self.config.scripts / SCRIPT_SUBFOLDER, tips.files
        steps, want = mca.dilution_steps(spec, kinds, folder, self.config.output), mca.wanted(spec)
        left = tips.count + 1 - int(spec.get("first_tips", 1))
        if spec.get("unattended") and len(want["tips"]) > left:
            raise ActionError(f"This run needs {len(want['tips'])} sets of 96 tips, and {left} are left on the deck. Without a person there, nobody can load more.")
        problems = mca.differences(want, mca.follow(mca.play(steps, folder, tips), kinds, tips))
        if problems:
            raise ActionError("Not written: " + " ".join(problems))
        deck = mca.make_deck(self.config, tips, bool(want["read"]))
        name = str(spec.get("name") or f"MCA96 dilution into {spec.get('format', 384)}")
        output_id, stem = self._name(name)
        path = folder / f"{stem}.esc"
        shared = [(tips_on, mca.tips_on_steps(tips)), (tips_off, mca.tips_off_steps(tips))]
        if want["read"]:
            (folder / reader.MOCK_VBS.name).write_bytes(reader.MOCK_VBS.read_bytes())
            shared += zip(reader.FILES, (reader.in_steps(), reader.out_steps(folder)))
        for file, lines in (*shared, (path.name, steps)):
            if (folder / file).is_file():
                if read_steps(folder / file) != lines:
                    raise ActionError(f"{file} is already there and has been changed, so it was left alone.", 409)
                continue
            save_script(self.config, f"{SCRIPT_SUBFOLDER}\\{deck.name}", lines, f"{SCRIPT_SUBFOLDER}\\{file}")
            if not checksum_ok((folder / file).read_bytes()) or read_steps(folder / file) != lines:
                raise ActionError(f"EVOware did not save {file} as it was written.", 502)
        words = mca.contents(steps, kinds)
        text = [name, "=" * len(name), "", f"Script:  {path}", f"Tips:    {tips.name}, {tips.count} {'layers in two stacks' if tips.kind == 'nested' else 'boxes'}", "", "Steps",
                *(f"{n:4}  {x}" for n, x in enumerate(words, 1))]
        for title, lines in shared:
            text += ["", title, *(f"{n:4}  {x}" for n, x in enumerate(mca.contents(lines, kinds), 1))]
        print_file = self.config.worklist_out / f"{stem}.txt"
        print_file.parent.mkdir(parents=True, exist_ok=True)
        print_file.write_text("\n".join([*text, ""]), encoding="utf-8")
        report = {"problems": 0, "gaps": 0, "checked_by": "helper", "print": str(print_file), "contents": words, "volumes": want["volumes"], "tip_supply": tips.kind, "tip_sets": len(want["tips"]), "read_plates": mca.reads_map(spec),
                  "files": [str(folder / x) for x in (path.name, *(f for f, _ in shared))],
                  "checks": [{"name": "transfers", "status": "ok",
                              "detail": f"{len(want['transfers'])} transfers and {len(want['tips'])} sets of 96 {tips.kind} tips, as asked."}]}
        return self._record(output_id, name, "script", path, report, steps,
                            f"Open {SCRIPT_SUBFOLDER}\\{path.name} in the EVOware Script Editor.")

    def runner_status(self, _: dict | None = None) -> dict:
        return runner.status(self.config)

    def expected(self, spec: dict) -> tuple:
        """What a run of this request should do: the plan, its tips, its mixes, and a further check of the log."""
        more = lambda log: []
        if "picks" in spec:
            _, plan, done = self.pool_plan(spec)
            mixes = pool.mixes(plan, done)
            more = lambda log: pool.one_source_each(pool.log_moves(log.read_text(encoding="cp1252"), plan))
            return plan, len(spec["picks"]) + len(mixes), mixes, more
        plan = self.worklist_plan(self.expand(self.tube_spec(spec) if "racks" in spec else spec)[0])
        return plan, len(groups(plan.transfers)), [], more

    def simulate(self, request: dict) -> dict:
        """`action` is one that writes a script, and `spec` is what it takes."""
        action, spec = request.get("action"), request.get("spec")
        if action not in SIMULATED or not isinstance(spec, dict):
            raise ActionError(f"Send an action ({', '.join(SIMULATED)}) and its spec.")
        state = runner.status(self.config)
        if state["state"] not in ("ready", "busy"):         # before anything is written
            raise ActionError(f"The EVOsim runner is not ready ({state['state']}). {state['note'] or 'Start local/evo_runner.ps1 on the PC.'}", 503)
        script = getattr(self, action)(spec)
        if script["problems"]:
            raise ActionError("Not run: the script has problems.")
        plan, tips, mixes, more = self.expected(spec)
        twin, began = runner.make_twin(self.config, Path(script["path"]), plan), datetime.now().timestamp()
        runner.run(self.config, twin)
        log = self._log(twin.stem, began)
        got = read_run(log, plan)
        differences = compare(plan, got, tips, mixes) + more(log) + ([] if got["finished"] else ["the log has no end of script"])
        reports, seen = [], any(x.startswith("Export(") for x in script["lines"])
        if seen:
            reports = [read_export(f) for x in sorted({t.dest for t in plan.transfers}) for f in [self.config.output / f"{x}.CSV"]
                       if f.is_file() and f.stat().st_mtime >= began]
        rows = [{"tip": channel, "source": t.source, "source_well": well_name(t.source_pos, plan.kind(t.source)) if t.source_pos else "",
                 "dest": t.dest, "dest_well": well_name(t.dest_pos, plan.kind(t.dest)), "volume_ul": t.volume_ul} for t, channel in zip(got["transfers"], got["channels"])]
        script.update(simulated=True, simulated_script=str(twin), run={
            "log": str(log), "transfers": rows, "tips": len(got["tips"]), "mixes": len(got["mixes"]), "differences": differences,
            "reports_checked": bool(reports), "report_differences": compare_exports(plan, reports) if reports else []})
        self._keep()
        return script

    def simulate_method(self, spec: dict) -> dict:
        """The script for the lab, and the results of a twin with the same values that asks nothing."""
        script = self.create_method_script(spec)
        twin_spec = {**spec, "name": f"{spec.get('name') or 'evo'} sim", "unattended": True}
        twin = self.create_method_script(twin_spec)
        moves = lambda lines: [x for x in lines if not x.startswith(("Variable(", "Subroutine("))]
        if moves(script["lines"]) != moves(twin["lines"]):
            raise ActionError("The simulated script is not the same as the one for the lab.")
        parts, plan = self.method_plan(twin_spec)
        began = datetime.now().timestamp()
        done = subprocess.run(
            [str(Path(os.environ["WINDIR"]) / "SysWOW64/WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile",
             "-ExecutionPolicy", "Bypass", "-File", str(STARTER), "-Script", f"{SCRIPT_SUBFOLDER}\\{Path(twin['path']).name}",
             "-User", self.config.sim_user, "-NoPassword"], capture_output=True, text=True, timeout=2400, stdin=subprocess.DEVNULL)
        if done.returncode:
            raise ActionError(f"The simulation did not finish. {(done.stderr or done.stdout).strip()[:300]}", 502)
        run = self._results(parts, plan, Path(twin["path"]).stem, began)
        script.update(simulated=True, run=run, simulated_script=twin["path"])
        self._keep()
        # Sent back, not kept in the index: the script itself, and its print.
        return {**script, "file": b64encode(Path(script["path"]).read_bytes()).decode("ascii"),
                "print_text": Path(script["print"]).read_text(encoding="utf-8")}

    def template(self, name: str) -> dict:
        """A request to start from, so the page does not have to know the deck."""
        if name != "dilution":
            raise ActionError("There is no such template.", 404)
        path = STARTER.parent / "examples" / "evo-dilution-factor.json"
        return {**json.loads(path.read_text(encoding="utf-8")), "total_ul": TOTAL_UL[96], "base_df": BASE_DF}

    def _log(self, script_name: str, began: float) -> Path:
        logs = self.config.database.parent / "AuditTrail" / "log"
        fresh = [p for p in logs.glob("EVO_*.LOG") if p.stat().st_mtime >= began]
        log = next((p for p in fresh if script_name in " ".join(START.findall(p.read_text(encoding="cp1252")))), None)
        if not log:
            raise ActionError("EVOware wrote no log for this run.", 502)
        return log

    def _results(self, parts, plan, script_name: str, began: float) -> dict:
        log = self._log(script_name, began)
        got = read_run(log, plan)
        problems = compare(plan, got, sum(p.tips for p in parts), [m for p in parts for m in p.mixes])
        problems += [] if got["finished"] else ["the log has no end of script"]
        used = {x for t in plan.transfers for x in (t.source, t.dest)}
        files = [f for x in sorted(used) for f in self.config.output.glob("*.*")
                 if f.stem == x and f.is_file() and f.stat().st_mtime >= began]
        reports = [read_export(f) for f in files]
        return {"log": str(log), "transfers": len(got["transfers"]), "tips": len(got["tips"]), "mixes": len(got["mixes"]),
                "differences": problems, "report_differences": compare_exports(plan, reports), "reports": reports}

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
        print_file = self.config.worklist_out / f"{stem}.txt"
        print_file.parent.mkdir(parents=True, exist_ok=True)
        print_file.write_text(printout(plan.name, path, plan, steps), encoding="utf-8")
        report = {**report, "print": str(print_file), "contents": in_words(steps, plan)}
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
        self._keep()
        return record

    def _keep(self) -> None:
        self.config.work_dir.mkdir(parents=True, exist_ok=True)
        self.config.index.write_text(json.dumps(self.outputs, indent=1), encoding="utf-8")
