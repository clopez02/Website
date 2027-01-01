"""Tests for the EVO helper.

    python -m unittest discover -s local/tests

Most use a small made-up worktable and need no EVOware. The Live tests read this
PC's EVOware, and save one script through its API and delete it again. Nothing
is ever run.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from dataclasses import replace
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evo_helper import actions, bridge, intake, mca, pool, reader                                    # noqa: E402
from evo_helper.actions import ACTIONS, ActionError, Helper                   # noqa: E402
from evo_helper.checks import run_checks                                      # noqa: E402
from evo_helper.csvscript import CSCRIPT, play, read_csv, run_vbs, write_csv_steps    # noqa: E402
from evo_helper.concentrations import volumes as from_concentrations    # noqa: E402
from evo_helper.dilution import math_steps, settings, volumes   # noqa: E402
from evo_helper.runlog import _finished, compare, read_run    # noqa: E402
from evo_helper.config import Config                                          # noqa: E402
from evo_helper.plan import Transfer, groups, make_plan                                         # noqa: E402
from evo_helper.method import EVEN_VBS, Question, build, one_script, parent, replay, set_var, stand_ins    # noqa: E402
from evo_helper.recommend import FACTS, recommend                             # noqa: E402
from evo_helper.script import loader_steps, read_selection, read_steps_back, selection, write_steps    # noqa: E402
from evo_helper.server import HelperHandler                                   # noqa: E402
from evo_helper.split import SPLIT_VBS, parts_of, stand_in as split_stand_in    # noqa: E402
from evo_helper.worklist import read_gwl, write_gwl                           # noqa: E402
from evo_helper.worktable import (EvoError, LabwareType, checksum, checksum_ok, read_labware, read_tip_loads,  # noqa: E402
                                  read_steps, read_worktable, well_index)
from run_evo import load                                                      # noqa: E402

PLATE = LabwareType("Plate", 12, 8, False, None)


def labware(name, wells, access=1, flags=256, capacity=-1):
    return f"15;{name};0;{wells};0/0/0/0/0;0/0/0/0;33;{access};1;0/10/10;100;{flags};{capacity};0;"


def fake_database(root: Path) -> Config:
    (root / "scripts").mkdir(parents=True)
    rows = ["999;1;", labware("Plate", "12/8/8"), labware("Trough", "1/1/1", access=8),
            labware("Tips 200", "12/8/8", flags=8388608, capacity="9;210"),
            labware("DiTi Waste", "1/1/1", access=8, flags=128)]
    (root / "Carrier.cfg").write_bytes("\r\n".join(rows).encode("latin-1"))
    (root / "DefaultLCs.XML").write_text(
        '<LiquidClass name="Water"><SubClass tipType="DiTi" all="False" min="3" max="200.01" />', encoding="utf-8")
    body = "\r\n".join([
        "x", "--{ CFG }--", "999;1;32;", "14;-1;5;5;5;",
        "998;0;", "998;2;Tips 200;Tips 200;", "998;T1;T2;",
        "998;3;Plate;;Plate;", "998;Source;;Dest;", "998;2;Trough;DiTi Waste;", "998;Buffer;Waste;",
        "--{ RPG }--", ""]).encode("latin-1")
    (root / "scripts" / "deck.esc").write_bytes(checksum(body).encode() + b"\r\n" + body)
    return Config(install=root / "none", database=root, work_dir=root / "work", worklist_out=root / "work" / "out")


def spec(transfers, **over):
    return {"name": "t", "worktable": "deck.esc", "liquid_class": "Water", "waste": "Waste",
            "tips": {"type": "Tips 200", "channels": 8}, "transfers": transfers, **over}


def stamp(columns=12, volume=50.0, source="Source"):
    return [{"source": source, "dest": "Dest", "dest_well": f"{r}{c}", "volume_ul": volume,
             **({} if source == "Buffer" else {"source_well": f"{r}{c}"})}
            for c in range(1, columns + 1) for r in "ABCDEFGH"]


class Offline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = fake_database(Path(tmp.name) / "db")
        self.helper = Helper(self.config)

    def plan(self, *a, **k):
        return make_plan(spec(*a, **k), self.config)


class Formats(Offline):
    def test_well_selection_matches_the_examples_in_the_help(self):
        for well, text in (("A1", "0C0810000000000000"), ("E1", "0C08@0000000000000"),
                           ("G1", "0C08p0000000000000"), ("H1", "0C0801000000000000")):
            self.assertEqual(selection(PLATE, [well_index(well, PLATE)]), text)
        self.assertEqual(selection(PLATE, [1, 5]), "0C08A0000000000000")

    def test_every_well_selection_reads_back(self):
        for wells in ([1], [96], list(range(1, 97)), list(range(41, 49))):
            self.assertEqual(read_selection(selection(PLATE, wells), PLATE), wells)

    def test_worktable_skips_empty_sites_and_counts_from_zero(self):
        found = {p.label: (p.type, p.grid, p.site) for p in read_worktable(self.config.scripts / "deck.esc")}
        self.assertEqual(found["Dest"], ("Plate", 2, 2))
        self.assertEqual(found["Waste"], ("DiTi Waste", 3, 1))
        self.assertEqual(len(found), 6)

    def test_checksum_notices_a_changed_byte(self):
        data = (self.config.scripts / "deck.esc").read_bytes()
        self.assertTrue(checksum_ok(data))
        self.assertFalse(checksum_ok(data.replace(b"Source", b"Sourse")))

    def test_worklist_records(self):
        lines = write_gwl(self.plan(stamp(2)[:9])).split("\r\n")
        self.assertEqual(lines[:3], ["A;Source;;Plate;1;;50;Water;;1", "D;Dest;;Plate;1;;50;Water;;1", "W;"])
        self.assertEqual(lines[24], "A;Source;;Plate;9;;50;Water;;1")        # ninth transfer: A2, tip 1 again


class Scripts(Offline):
    def test_a_plate_is_one_loop(self):
        plan = self.plan(stamp())
        steps = write_steps(plan)
        self.assertEqual([s.split("(")[0] for s in steps],
                         ["Comment", "Comment", "BeginLoop", "GetDITI2", "Aspirate", "Dispense", "DropDITI", "EndLoop"])
        self.assertIn('BeginLoop("12","columns1");', steps)
        got, tips = read_steps_back(steps, plan)
        self.assertEqual(sorted(got, key=str), sorted(plan.transfers, key=str))
        self.assertEqual(tips, 96)

    def test_a_trough_source_stays_put_in_the_loop(self):
        plan = self.plan(stamp(source="Buffer"))
        steps = write_steps(plan)
        self.assertTrue(steps[4].endswith(",0,0);"))                          # aspirate: no loop option
        self.assertTrue(steps[5].endswith(',1,"columns1",0,1,0);'))
        self.assertEqual(read_steps_back(steps, plan)[0], plan.transfers)

    def test_uneven_wells_are_split_into_passes(self):
        rows = [r for r in stamp(1) if r["dest_well"] != "D1"]
        plan = self.plan(rows)
        steps = write_steps(plan)
        self.assertEqual(sum(s.startswith("Aspirate") for s in steps), 2)
        self.assertEqual(read_steps_back(steps, plan)[0], plan.transfers)

    def test_fewer_channels(self):
        plan = self.plan(stamp(3), tips={"type": "Tips 200", "channels": 4})
        got, _ = read_steps_back(write_steps(plan), plan)
        self.assertEqual(sorted(got, key=str), sorted(plan.transfers, key=str))

    def test_one_wrong_volume_fails_the_checks(self):
        plan = self.plan(stamp())
        steps = [s.replace('"50"', '"49"', 1) if s.startswith("Dispense") else s for s in write_steps(plan)]
        got, tips = read_steps_back(steps, plan)
        self.assertEqual(run_checks(plan, got, tips)["problems"], 1)
        text = write_gwl(plan).replace("D;Dest;;Plate;1;;50", "D;Dest;;Plate;1;;49", 1)
        self.assertEqual(run_checks(plan, read_gwl(text, plan), 96)["problems"], 1)

    def test_impossible_steps_are_refused(self):
        plan = self.plan(stamp(1))
        steps = write_steps(plan)
        for broken in ([s for s in steps if not s.startswith("DropDITI")],
                       [s for s in steps if not s.startswith("GetDITI2")],
                       [s.replace('"50"', '"51"') if s.startswith("Dispense") else s for s in steps]):
            with self.assertRaises(EvoError):
                read_steps_back(broken, plan)


class Requests(Offline):
    def test_missing_answers_become_questions(self):
        asked = self.helper.check_spec({"worktable": "deck.esc"})
        self.assertEqual([q["field"] for q in asked["missing"]],
                         ["tips.type", "tips.channels", "liquid_class", "waste", "transfers"])
        self.assertEqual(asked["missing"][0]["suggestions"], ["Tips 200"])
        self.assertEqual(asked["missing"][3]["suggestions"], ["Waste"])

    def test_bad_requests_are_refused(self):
        row = stamp(1)[0]
        for over in ({"worktable": "..\\..\\x.esc"}, {"liquid_class": "Wine"}, {"waste": "Dest"},
                     {"tips": {"type": "Plate", "channels": 8}}, {"tips": {"type": "Tips 200", "channels": 9}},
                     {"transfers": [{**row, "source": "Nowhere"}]}, {"transfers": [{**row, "dest_well": "I1"}]},
                     {"transfers": [{**row, "volume_ul": -1}]}, {"transfers": [{**row, "source_well": ""}]}):
            with self.subTest(over), self.assertRaises(EvoError):
                make_plan({**spec([row]), **over}, self.config)

    def test_volumes_past_the_tip_and_liquid_class_are_problems(self):
        done = self.helper.create_worklist(spec([{**stamp(1)[0], "volume_ul": 250}]))
        bad = {c["name"] for c in done["checks"] if c["status"] == "problem"}
        self.assertEqual(bad, {"tip_capacity", "liquid_class"})

    def test_a_script_with_problems_is_never_saved(self):
        with self.assertRaises(ActionError):
            self.helper.create_script(spec([{**stamp(1)[0], "volume_ul": 250}]))
        self.assertFalse((self.config.scripts / "EvoAgent").exists())

    def test_a_worktable_running_out_of_tips_is_a_problem(self):
        done = self.helper.create_worklist(spec(stamp() * 3))
        self.assertIn("tips_on_deck", {c["name"] for c in done["checks"] if c["status"] == "problem"})

    def test_outputs_survive_a_restart(self):
        done = self.helper.create_worklist(spec(stamp(1)))
        self.assertEqual(Helper(self.config).get_output(done["id"])["path"], done["path"])
        self.assertFalse(done["simulated"])

    def test_recommendation(self):
        def pick(*yes):
            r = recommend({k: k in yes for k in FACTS})
            return r["output"], r["together_with"]
        self.assertEqual(pick(), ("native", None))
        self.assertEqual(pick("volumes_change_each_run"), ("worklist", None))
        self.assertEqual(pick("volumes_change_each_run", "people_edit_it"), ("native", "worklist"))
        self.assertEqual(pick("started_by_software"), ("api", None))
        self.assertEqual(pick("started_by_software", "people_edit_it"), ("native", "api"))
        self.assertEqual(len(recommend({})["questions"]), 3)


class WorklistLoader(Offline):
    def test_two_steps_and_plain_paths_only(self):
        plan = make_plan(spec(stamp(1)), self.config)
        steps = loader_steps(plan, Path("C:/lists/a.gwl"))
        self.assertEqual([s.split("(")[0] for s in steps], ["Comment", "Worklist", "Worklist"])
        self.assertIn("a.gwl,255,\"Water\",0,0);GetDITI2(255,\"Tips 200\"", steps[1])
        self.assertTrue(steps[2].startswith('Worklist(1,,0,"",0,0);GetDITI2('))
        with self.assertRaisesRegex(EvoError, "plainer"):
            loader_steps(plan, Path("C:/lists/a,b.gwl"))

    def test_api_run_counts_as_finished_only_when_idle_after(self):
        end, idle, error = "[DEBUG] CScript::Execute finished @ Line", 'Pipe 2 Answer  "0;IDLE"', 'Pipe 2 Answer  "0;ERROR"'
        self.assertTrue(_finished([idle, end, idle]))
        for bad in ([idle], [idle, end], [error, end], [error, end, idle]):
            self.assertFalse(_finished(bad), bad)

    def test_log_checks_order_and_mixing(self):
        plan = make_plan(spec(stamp(1)), self.config)
        a, b = Transfer("Buffer", 0, "Source", 1, 10), Transfer("Source", 1, "Dest", 1, 10)
        plan = replace(plan, transfers=[a, b])
        run = {"transfers": [a, b], "tips": [1, 2], "wrong_tips": 0, "mixes": [("Dest", 1, 5.0, 3)]}
        self.assertEqual(compare(plan, run, mixes=[("Dest", 1, 5.0, 3)]), [])
        self.assertIn("mix differs", compare(plan, run)[0])
        self.assertIn("order", compare(plan, {**run, "transfers": [b, a], "mixes": []})[0])


class Methods(Offline):
    DILUTE = {"do": "dilute", "plate": "Source", "diluent": "Buffer", "columns": 4, "transfer_ul": 50, "diluent_ul": 100}
    STAMP = {"do": "stamp", "source": "Source", "dests": ["Dest"], "volume_ul": 40, "samples": 11}

    def ready(self, *parts, **answers):
        plan = make_plan(spec(stamp(1)), self.config)
        folder = Path("C:/EvoAgent")
        made = build({"parts": list(parts)}, plan, folder)
        files = [folder / f"{n}.esc" for n in range(len(made))]
        steps = one_script(made) if len(made) == 1 else parent(made, files)
        flat, stopped = replay(steps, plan, stand_ins(folder, made, plan),
                               {str(f): p.steps for f, p in zip(files, made)}, answers)
        return plan, made, (*read_steps_back(flat, plan), stopped)

    def key(self, transfers):
        return sorted((t.source, t.source_pos, t.dest, t.dest_pos, t.volume_ul) for t in transfers)

    def test_each_part_moves_what_it_says(self):
        csv = Path(self.config.database) / "v.csv"
        csv.write_text("well,volume_ul\nA1,50\nB1,0\nC1,20.5\n")
        for part in (self.DILUTE, self.STAMP, {"do": "normalize", "csv": str(csv), "source": "Buffer", "dest": "Dest"}):
            _, made, (got, tips, stopped) = self.ready(part)
            self.assertEqual(self.key(got), self.key(t for t in made[0].transfers if t.volume_ul), part["do"])
            self.assertEqual((tips, stopped), (made[0].tips, False))

    def test_parent_runs_the_parts_in_order(self):
        _, made, (got, _, stopped) = self.ready(self.DILUTE, {**self.STAMP, "columns_from_dilution": True})
        self.assertFalse(stopped)
        self.assertEqual(len(got), 24 + 24 + 32)
        self.assertEqual({t.dest for t in got[:48]}, {"Source"})
        self.assertEqual({t.dest for t in got[48:]}, {"Dest"})

    def test_answers_change_the_run_and_bad_ones_stop_it(self):
        _, _, (got, _, _) = self.ready(self.STAMP, nSamples=3, volUl=20)
        self.assertEqual([(t.dest_pos, t.volume_ul) for t in got], [(1, 20), (2, 20), (3, 20)])
        self.assertEqual(self.ready(self.STAMP, nSamples=97)[2], ([], 0, True))

    def test_unattended_asks_nothing(self):
        plan = make_plan(spec(stamp(1)), self.config)
        for unattended, asked in ((False, 3), (True, 0)):
            made = build({"parts": [self.STAMP], "unattended": unattended}, plan, Path("C:/x"))
            steps = one_script(made)
            self.assertEqual(sum(',1,"' in s for s in steps if s.startswith("Variable(")), asked)
        self.assertIn('Variable(nSamples,"11",0', "".join(steps))
        with self.assertRaisesRegex(EvoError, "outside"):
            build({"parts": [{**self.STAMP, "samples": 97}], "unattended": True}, plan, Path("C:/x"))

    def test_refused_file_stops_the_parent(self):
        csv = Path(self.config.database) / "v.csv"
        csv.write_text("well,volume_ul\nA1,50\n")
        plan = make_plan(spec(stamp(1)), self.config)
        folder = Path("C:/EvoAgent")
        made = build({"parts": [{"do": "normalize", "csv": str(csv), "source": "Buffer", "dest": "Source"}, self.STAMP]}, plan, folder)
        csv.write_text("well,volume_ul\nA1,5000\n")
        files = [folder / "a.esc", folder / "b.esc"]
        got = replay(parent(made, files), plan, stand_ins(folder, made, plan), {str(f): p.steps for f, p in zip(files, made)})
        self.assertEqual(got, ([], True))

    def test_gaps_are_named(self):
        for part, words in (({"do": "mix"}, "dilute_samples or stamp"), ({"do": "dilute", "plate": "Source"}, "diluent"),
                            ({**self.DILUTE, "transfer_ul": 900}, "outside"), ({**self.STAMP, "dests": ["Nope"]}, "Nope")):
            with self.assertRaisesRegex(EvoError, words):
                self.ready(part)

    @unittest.skipUnless(CSCRIPT.is_file(), "needs Windows Script Host")
    def test_even_volumes_script_agrees_with_the_stand_in(self):
        even = stand_ins(Path("x"), [], None)[str(Path("x") / EVEN_VBS.name)]
        for total, column in ((1, 0), (96, 0), (20, 3), (8, 1), (9, 2)):
            values = {"nSamples": total, "column": column, "volUl": 12.5, "nCols": 1, "csvOk": 0}
            want = dict(values)
            even(want)
            self.assertEqual(run_even(values), want)


def run_even(values):
    """even_volumes.vbs with a stand-in for EVOware's own object."""
    import subprocess
    shim = "\n".join(["Class E", "Private d", "Sub Class_Initialize: Set d = CreateObject(\"Scripting.Dictionary\"): End Sub",
                      "Function GetDoubleVariable(n): GetDoubleVariable = d(n): End Function",
                      "Sub SetDoubleVariable(n, v): d(n) = v: End Sub",
                      "Sub Show: Dim k: For Each k In d.Keys: WScript.Echo k & \"=\" & d(k): Next: End Sub", "End Class",
                      "Dim Evoware: Set Evoware = New E",
                      *(f'Evoware.SetDoubleVariable "{k}", {v}' for k, v in values.items())])
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.vbs"
        path.write_text(EVEN_VBS.read_text().replace("Option Explicit", shim) + "\nEvoware.Show\n")
        done = subprocess.run([str(CSCRIPT), "//nologo", str(path)], capture_output=True, text=True, timeout=20)
    return {k: float(v) for k, v in (x.split("=") for x in done.stdout.split())}


class Tubes(Offline):
    def moves(self, csv_text=None, **extra):
        from evo_helper.tubes import transfers
        plan = make_plan(spec(stamp(1)), self.config)
        plan.types["Rack"] = LabwareType("Rack", 1, 16, False, None)
        plan.placed.update({x: replace(plan.placed["Source"], label=x, type="Rack") for x in ("R1", "R2")})
        request = {"racks": ["R1", "R2"], "dest": "Dest", **extra}
        if csv_text is not None:
            request["tubes_csv"] = str(self.config.database / "tubes.csv")
            Path(request["tubes_csv"]).write_text(csv_text)
        return [(t["source"], t["source_well"], t["dest_well"], float(t["volume_ul"])) for t in transfers(request, plan)]

    def test_one_to_one_without_a_file(self):
        got = self.moves(samples=17, volume_ul=50)
        self.assertEqual((got[0], got[1], got[16]), (("R1", 1, 1, 50), ("R1", 2, 2, 50), ("R2", 1, 17, 50)))
        for bad in ({"samples": 33, "volume_ul": 50}, {"samples": 0, "volume_ul": 50}, {"samples": 5}):
            with self.assertRaises(EvoError, msg=bad):
                self.moves(**bad)

    def test_file(self):
        head = "tube,well,volume_ul\n"
        self.assertEqual(self.moves(head + "17,H12,20\n1,A1,5.5\n"), [("R2", 1, 96, 20), ("R1", 1, 1, 5.5)])
        for bad in ("", head, "well,tube\n", head + "33,A1,5\n", head + "0,A1,5\n", head + "1,A13,5\n", head + "1,A1,0\n",
                    head + "1,A1\n", head + "1,A1,nan\n", head + "1,A1,5\n2,A1,5\n"):
            with self.assertRaises(EvoError, msg=bad):
                self.moves(bad)


class Reports(Offline):
    HEAD = ('"Position","TubeID","ScanError","SRCRack","SRCPos","SRCTubeID","Volume","Error","SRCRackID","GridPos",'
            '"SiteOnGrid","TipNumber","DetectVol","Time"\n,"Version 2","1","Plate",12,8,14.00,0,"Dest",1,1,"x",,"12/28/2026"\n')

    def test_reports_are_held_against_the_plan(self):
        from evo_helper.report import compare_exports, export_step, read_export
        plan = replace(make_plan(spec(stamp(1)), self.config), transfers=[Transfer("Source", 1, "Dest", 3, 50)])
        path = self.config.database / "Dest.CSV"
        path.write_text(self.HEAD + '3,"",0,"Plate",1,"",50.00,0,"Source",1,1,1,66,"16:45:53"\n')
        self.assertEqual(compare_exports(plan, [read_export(path)]), [])
        for stamp_bytes in (b"^mN\x8d", b'p"P,'):                     # both can happen: EVOware's stamp is any four bytes
            path.write_bytes(path.read_bytes().replace(b'"x"', b'"' + stamp_bytes + b'"'))
            self.assertEqual(compare_exports(plan, [read_export(path)]), [])
            path.write_bytes(path.read_bytes().replace(b'"' + stamp_bytes + b'"', b'"x"'))
        self.assertEqual(len(compare_exports(plan, [])), 1)
        self.assertRegex(export_step(write_steps(plan), plan), r"^Export\(0,32,1,0,2,\d+,\d+,\d+,\d+,1\);$")
        path.write_text("nothing")
        with self.assertRaises(EvoError):
            read_export(path)


def run_volume_script(script, script_values):
    import subprocess
    text = {k: v for k, v in script_values.items() if isinstance(v, str)}
    lines = [f'  d("{k}") = {v}' if k not in text else f'  d("{k}") = "{v}"' for k, v in script_values.items()]
    shim = "\n".join(["Option Explicit", "Class Host", "Public d", "Sub Class_Initialize", '  Set d = CreateObject("Scripting.Dictionary")',
                      *lines, "End Sub", "Function GetDoubleVariable(n)", "  GetDoubleVariable = CDbl(d(n))", "End Function",
                      "Sub SetDoubleVariable(n, v)", "  d(n) = v", "End Sub", "Function GetStringVariable(n)", "  GetStringVariable = CStr(d(n))", "End Function", "Sub Show", "  Dim k", "  For Each k In d.Keys",
                      '    WScript.Echo k & "=" & d(k)', "  Next", "End Sub", "End Class", "Dim Evoware", "Set Evoware = New Host"])
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "t.vbs"
        path.write_text(script.read_text().replace("Option Explicit", shim, 1) + "\nEvoware.Show\n")
        done = subprocess.run([str(CSCRIPT), "//nologo", str(path)], capture_output=True, text=True, timeout=20)
    return {k: float(v) for k, v in (x.split("=") for x in done.stdout.splitlines()) if k not in text}


@unittest.skipUnless(CSCRIPT.is_file(), "needs Windows Script Host")
class FactorVolumes(unittest.TestCase):
    def test_vbscript_agrees_with_the_stand_in(self):
        from evo_helper.factor import FACTOR_VBS, stand_in
        base = dict(nSteps=1, volSampleR=2, smallTipMax=50, smallTips=96, bigTips=288, plateCount=2, samplesP1=20, samplesP2=0,
                    column=-1, nSamples=20, volSampleNow=78.437, volBufferNow=99, volMix=50)
        for change in ({}, {"nSteps": 2}, {"nSteps": 2, "volSampleR": 78.4}, {"column": 0}, {"column": 1}, {"column": 3}):
            values = {**base, **change}
            got = run_volume_script(FACTOR_VBS, values)
            stand_in(values)
            self.assertEqual(got, {k: float(v) for k, v in values.items()}, change)
        for change in ({"samplesP1": 0}, {"samplesP1": 2.5}, {"samplesP1": 97}, {"nSteps": 2, "samplesP1": 96}, {"bigTips": 10, "nSteps": 2}):
            values = {**base, **change}
            self.assertEqual(run_volume_script(FACTOR_VBS, values), {}, change)      # the script raised
            stand_in(values)
            self.assertEqual(values["csvOk"], 0, change)


@unittest.skipUnless(Config().database.is_dir(), "needs EVOware's files")
class ReadPlates(unittest.TestCase):
    """8 channels, one to three read plates for each sample plate."""

    def ready(self, reads=1, samples=(20, 0, 0), factor=100, **answers):
        helper = Helper()
        asked = helper.template("dilution")
        part = asked["parts"][0]
        part.update(reads=reads, factor={**part["factor"], "default": factor})
        for plate, n in zip(part["plates"], samples):
            plate["samples"] = n
        parts, plan = helper.method_plan(asked)
        folder = helper.config.scripts / actions.SCRIPT_SUBFOLDER
        flat, stopped = replay(one_script(parts), plan, stand_ins(folder, parts, plan), {}, answers)
        return parts[0], stopped, read_steps_back(flat, plan)

    key = staticmethod(lambda moves: sorted((t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 2)) for t in moves))

    def test_every_read_plate_gets_the_same(self):
        for reads, factor in ((1, 100), (2, 100), (3, 50), (2, 120), (3, 1600)):
            part, stopped, (got, tips) = self.ready(reads, (12, 0, 0), factor)
            self.assertEqual((stopped, tips), (False, part.tips))
            self.assertEqual(self.key(got), self.key(part.transfers))
            plates = part.reads["DWP Stamp 1"]
            self.assertEqual(plates, [f"OD Read Plate {n}" for n in range(1, reads + 1)])
            wells = [sorted((t.source, t.source_pos, t.dest_pos, t.volume_ul) for t in got if t.dest == x) for x in plates]
            self.assertTrue(all(w == wells[0] for w in wells))
            self.assertEqual(tips, self.ready(1, (12, 0, 0), factor)[0].tips)            # more reads, no more tips

    def test_answers_the_deck_cannot_do_stop_before_a_tip(self):
        for answers in ({"nReads": 2, "samplesP2": 8}, {"nReads": 1.5}, {"nReads": 3, "dilutionFactor": 120}):
            self.assertEqual(self.ready(**answers)[1:], (True, ([], 0)), answers)
        self.assertFalse(self.ready(nReads=3)[1])
        for bad in ({"reads": 4}, {"reads": 2, "samples": (8, 8, 0)}, {"reads": 3, "factor": 120}):
            with self.assertRaises(EvoError, msg=bad):
                self.ready(**bad)


class Screening(unittest.TestCase):
    TEMPLATE = {"name": "Dilute", "worktable": "deck.esc", "parts": [{"do": "dilute_samples", "plates": [{"dest": "A"}, {"dest": "B"}]}]}
    EIGHT = {"head": 8, "plates": 2, "samples": 20, "reads": 1, "dilution_factor": 200}

    def fields(self, **answers):
        return [q["field"] for q in intake.screen(answers, self.TEMPLATE)["missing"]]

    def test_asks_what_a_scientist_would_be_asked(self):
        self.assertEqual(self.fields(), ["head", "plates", "reads", "dilution_factor"])
        self.assertEqual(self.fields(head="8 channels"), ["plates", "samples", "reads", "dilution_factor"])
        self.assertEqual(self.fields(head=96), ["roma", "plates", "reads", "dilution_factor"])

    def test_answers_go_into_the_request(self):
        done = intake.screen({**self.EIGHT, "samples": [20, 8], "start": "api"}, self.TEMPLATE)
        part = done["spec"]["parts"][0]
        self.assertEqual((done["action"], done["spec"]["unattended"], part["reads"], part["factor"]["default"]), ("create_method_script", True, 1, 200))
        self.assertEqual([p["samples"] for p in part["plates"]], [20, 8])
        self.assertEqual([p["samples"] for p in intake.screen({**self.EIGHT, "plates": 1}, self.TEMPLATE)["spec"]["parts"][0]["plates"]], [20, 0])
        done = intake.screen({"head": "MCA96", "roma": False, "plates": 2, "reads": 2, "dilution_factor": 5, "format": 384}, self.TEMPLATE)
        self.assertEqual((done["action"], done["spec"]["roma"], done["spec"]["total_ul"], done["spec"]["factor"]["low"]), ("create_mca_dilution", False, 100, 5))
        self.assertNotIn("unattended", done["spec"])
        for said, means in (("Yes", True), ("no", False)):
            self.assertIs(intake.screen({"head": 96, "roma": said, "plates": 1, "reads": 1, "dilution_factor": 20}, self.TEMPLATE)["spec"]["roma"], means)

    def test_bad_answers(self):
        for bad in ({"head": 4}, {"plates": 3}, {"plates": 1.5}, {"reads": 4}, {"samples": [8]}, {"samples": 97}, {"reads": True},
                    {"dilution_factor": "lots"}, {"format": 384}, {"start": "later"}, {"plates": float("nan")}):
            with self.assertRaises(EvoError, msg=bad):
                intake.screen({**self.EIGHT, **bad}, self.TEMPLATE)


class MovesFile(Offline):
    HEAD = "source,source_well,dest,dest_well,volume_ul\n"

    def made(self, text):
        path = self.config.database / "moves.csv"
        path.write_text(text)
        request = spec([], moves_csv=str(path))
        del request["transfers"]
        return self.helper.create_worklist(request)

    def test_labels_wells_and_volumes_come_from_the_file(self):
        done = self.made(self.HEAD + "Source,A1,Dest,B1,50\nBuffer,,Dest,9,20.5\nSource,B1,Dest,C1,0\n")
        self.assertEqual([x.split(";")[:7] for x in done["lines"] if x[0] in "AD"],
                         [["A", "Source", "", "Plate", "1", "", "50"], ["D", "Dest", "", "Plate", "2", "", "50"],
                          ["A", "Buffer", "", "Trough", "2", "", "20.5"], ["D", "Dest", "", "Plate", "9", "", "20.5"]])
        self.assertIn("Dest C1", done["checks"][-1]["detail"])
        self.assertEqual(self.made("dest,dest_well,volume_ul,source,source_well\nDest,A1,5,Source,H12\n")["problems"], 0)

    def test_bad_files_name_the_line(self):
        for row, words in (("Nope,A1,Dest,A1,5", "line 2.*Nope"), ("Source,A13,Dest,A1,5", "A13"), ("Source,,Dest,A1,5", "source_well"),
                           ("Source,A1,Dest,A1,", "volume_ul"), ("Source,A1,Dest,A1,-1", "not a volume"), ("Source,A1,Dest,A1,nan", "not a volume"),
                           ("Source,A1,Dest,A1,5\nSource,1,Dest,A1,5", "line 3.*line 2"), ("Source,A1,Dest,A1,0", "no moves"), ("Source,A1,Dest", "3 values")):
            with self.assertRaisesRegex(EvoError, words, msg=row):
                self.made(self.HEAD + row + "\n")
        with self.assertRaisesRegex(EvoError, "must start with"):
            self.made("tube,well\n1,A1\n")


class SplitVolumes(Offline):
    """Volumes over one transfer. The tip of the made-up deck does 3 to 200 uL."""

    def ready(self, volumes, samples=None, source="Buffer", **over):
        path = Path(self.config.database) / "big.csv"
        path.write_text("well,volume_ul\n" + "".join(f"{'ABCDEFGH'[n % 8]}{n // 8 + 1},{v}\n" for n, v in enumerate(volumes)))
        plan, folder = make_plan(spec(stamp(1)), self.config), Path("C:/EvoAgent")
        made = build({"parts": [{"do": "split", "csv": str(path), "source": source, "dest": "Dest", "well_max_ul": 900,
                                 "samples": samples, "max_transfer_ul": 180, **over}]}, plan, folder)
        return plan, made, one_script(made), stand_ins(folder, made, plan), path

    def test_parts_are_equal_and_add_up(self):
        self.assertEqual(parts_of(1500, 1000), [750, 750])
        self.assertEqual(parts_of(1000, 1000), [1000])
        self.assertEqual(parts_of(1000.01, 1000), [500.01, 500])
        self.assertEqual(parts_of(0, 1000), [])
        for v in range(300, 200001, 777):
            cut = parts_of(v / 100, 180)
            self.assertAlmostEqual(sum(cut), v / 100)
            self.assertLessEqual(max(cut), 180)

    def test_every_well_gets_its_volume_and_tips_are_reused(self):
        dropout = [450] * 8 + [0, 30, 181, 180, 700, 3, 50, 50] + [50] * 8 + [0] * 8 + [100] * 55 + [0] * 8 + [400]
        for volumes, tips in ((([450] * 12), 12), (dropout, 88), ([50] * 95 + [700], 96), ([20], 1)):
            for source in ("Buffer", "Source"):
                plan, made, steps, vbs, _ = self.ready(volumes, source=source)
                flat, stopped = replay(steps, plan, vbs, {})
                got, used = read_steps_back(flat, plan)
                self.assertEqual((stopped, used, made[0].tips), (False, tips, tips))
                total = {}
                for t in got:
                    total[t.dest_pos] = total.get(t.dest_pos, 0) + t.volume_ul
                    self.assertIn(t.source_pos, (0, t.dest_pos))
                self.assertEqual({k: round(v, 2) for k, v in total.items()}, {n: v for n, v in enumerate(volumes, 1) if v})
                self.assertEqual([vars(t) | {"liquid_class": ""} for t in got], [vars(t) for t in made[0].transfers])

    def test_a_count_that_drops_a_well_is_refused(self):
        full = [50, 0] + [50] * 94                    # B1 is missing. A count of 95 would leave out H12, not B1
        with self.assertRaisesRegex(EvoError, "H12.*dropouts"):
            self.ready(full, samples=95)
        plan, _, steps, vbs, _ = self.ready(full)
        self.assertEqual(replay(steps, plan, vbs, {}, {"nSamples": 95}), ([], True))

    def test_a_file_that_goes_bad_in_a_run_leaves_no_tips_on(self):
        plan, _, steps, vbs, path = self.ready([450] * 12)
        name, real = next((k, v) for k, v in vbs.items() if k.endswith(SPLIT_VBS.name))

        def spoiled(values):
            if values["passNo"] == 2 and values["column"] == 2:
                path.write_text("nonsense")
            real(values)
        flat, stopped = replay(steps, plan, {**vbs, name: spoiled}, {})
        self.assertTrue(stopped)
        self.assertEqual(read_steps_back(flat, plan)[1], 12)          # raises when tips are still on

    def test_limits(self):
        for over in ({"well_max_ul": 400}, {"max_transfer_ul": 500}, {"max_transfer_ul": 4}):
            with self.assertRaises(EvoError):
                self.ready([450], **over)
        with self.assertRaises(EvoError):
            self.ready([2])

    def test_sample_cnt_works_as_in_the_probe_runs(self):
        """Each case is a script that ran in EVOware on 2026-12-30: tips and columns as its log has them."""
        plan = make_plan(spec(stamp(1)), self.config)
        from evo_helper.method import move, tips_off, tips_on
        cnt = lambda v: set_var("SAMPLE_CNT", v)
        both = [move(plan, "Aspirate", "Buffer", ["50"] * 8), move(plan, "Dispense", "Dest", ["50"] * 8, loop="c")]
        on, off = tips_on(plan), tips_off(plan)
        turn = lambda *x, n: [f'BeginLoop("{n}","c");', *x, "EndLoop();"]
        twice = lambda *x: ['BeginLoop("2","p");', *x, "EndLoop();"]
        for name, steps, want in (
                ("one loop, 12 of 32", [cnt(12), *turn(on, *both, off, n=4)], [(1, 8), (2, 4)]),
                ("two passes use the count up twice as fast", [cnt(32), *turn(on, *twice(*both), off, n=4)], [(1, 8), (1, 8), (2, 8), (2, 8)]),
                ("set once per column, the second pass is lost", [*turn(cnt(8), on, *twice(*both), off, n=2)], [(1, 8)]),
                ("off at every End Loop", [*turn(cnt(4), on, *twice(cnt(4), *both, cnt(-1)), cnt(4), off, cnt(-1), n=2)],
                 [(1, 4), (1, 4), (2, 4), (2, 4)])):
            flat, _ = replay(steps, plan, {}, {})
            got = [x for x in flat if x.startswith("Dispense")]
            seen = [(read_selection(x.split('"')[-2], plan.kind("Dest"))[0] // 8 + 1, int(re.match(r"\w+\((\d+)", x)[1]).bit_count()) for x in got]
            self.assertEqual(seen, want, name)

    @unittest.skipUnless(CSCRIPT.is_file(), "needs Windows Script Host")
    def test_vbscript_agrees_with_the_stand_in(self):
        path = self.ready([450, 0, 181.37, 180, 700.01, 3, 50, 50, 900, 20, 0, 5])[-1]
        base = dict(csvPath=str(path), nSamples=12, column=0, passNo=0, minUl=3, volMaxTransfer=180, volMaxWell=900, nCols=1,
                    nTips=8, nPasses=1, csvOk=0, **{f"v{r}": 0 for r in range(1, 9)})
        for column, number in ((0, 0), (1, 0), (1, 1), (1, 3), (1, 4), (2, 0), (2, 1), (2, 5), (2, 6)):
            values = {**base, "column": column, "passNo": number}
            got = run_volume_script(SPLIT_VBS, values)
            split_stand_in(values, PLATE)
            self.assertEqual(got, {k: float(v) for k, v in values.items() if k != "csvPath"}, (column, number))
        for change in ({"nSamples": 11}, {"nSamples": 13}, {"nSamples": 2.5}, {"volMaxWell": 800}, {"minUl": 4}):
            self.assertEqual(run_volume_script(SPLIT_VBS, {**base, **change}), {}, change)      # the script raised

    def test_worklist_keeps_the_tip_until_the_well_is_full(self):
        rows = [{**stamp(1)[0], "volume_ul": 450}, {**stamp(1)[1], "volume_ul": 50}]
        done = self.helper.create_worklist(spec(rows, well_max_ul=900, max_transfer_ul=180))
        self.assertEqual("".join(x[0] for x in done["lines"]), "ADADADWADW")
        self.assertEqual(done["problems"], 0)
        with self.assertRaisesRegex(EvoError, "would get 450"):
            self.helper.create_worklist(spec(rows, well_max_ul=400))


class LeaveItInitialized(unittest.TestCase):
    """Cyrus's rule: a script never ends, or stops itself, with tips on."""

    @unittest.skipUnless(Config().database.is_dir(), "needs EVOware's files")
    def test_no_tips_stay_on(self):
        helper = Helper()
        for name in ("evo-dilution-factor", "evo-serial-dilution", "evo-stamp-asked", "evo-split-volumes"):
            spec = load(Path(__file__).parents[1] / "examples" / f"{name}.json")
            mounted = False
            for step in one_script(helper.method_plan(spec)[0]):
                if step.startswith("GetDITI"):
                    mounted = True
                elif step.startswith("DropDITI"):
                    mounted = False
                self.assertFalse(mounted and step.startswith("EndScript"), name)
            self.assertFalse(mounted, name)


class DilutionMath(unittest.TestCase):
    def test_cyrus_example(self):
        v = volumes(200, 200)
        self.assertEqual([v[k] for k in ("nSteps", "volSampleInt", "volBufferInt", "volSampleR", "volBufferR")], [2, 5, 195, 40, 160])
        self.assertEqual([volumes(100, 200)[k] for k in ("nSteps", "volSampleR", "volBufferR")], [1, 2, 198])

    def test_steps_multiply_to_the_factor(self):
        for total in (200, 100):
            for factor in (10, 50, 51, 100, 101, 200, 777, 1600):
                v = volumes(factor, total)
                made = total / v["volSampleR"] * (total / v["volSampleInt"] if v["nSteps"] == 2 else 1)
                self.assertAlmostEqual(made, factor)
                self.assertAlmostEqual(v["volSampleR"] + v["volBufferR"], total)

    def test_impossible_settings_are_refused(self):
        for factor, total, base in ((1, 200, 40), (4001, 200, 40), (101, 200, 101), (1600, 200, 150), (1.005, 200, 40)):
            with self.assertRaises(EvoError):
                volumes(factor, total, base)

    def script(self, **change):
        """The Set Variable steps, worked out line by line, with settings changed as a scientist would."""
        values = {}
        steps = settings(Question("dilutionFactor", 100, "Dilution factor", 10, 1600), [], 96, 200, 40, 2, 200) + math_steps()
        steps = [set_var(m[1], change[m[1]]) if (m := re.match(r"Variable\((\w+),", s)) and m[1] in change else s for s in steps]
        stopped = replay([*steps, 'Execute_VBscript("look",0);'], None, {"look": values.update}, {})[1]
        return values, stopped

    def test_the_script_does_the_same_math(self):
        for change in ({}, {"dilutionFactor": 200}, {"dilutionFactor": 1600}, {"baseDF": 20, "dilutionFactor": 400}, {"volTotal96": 150, "dilutionFactor": 75}):
            values, stopped = self.script(**change)
            want = volumes(change.get("dilutionFactor", 100), change.get("volTotal96", 200), change.get("baseDF", 40))
            self.assertFalse(stopped)
            for key, value in want.items():
                self.assertAlmostEqual(values[key], value, msg=f"{key} {change}")
        for change in ({"dilutionFactor": 5000}, {"baseDF": 101, "dilutionFactor": 101}, {"baseDF": 150, "dilutionFactor": 1600}):
            self.assertTrue(self.script(**change)[1], change)


MCA_KINDS = {"96 Well Microplate": LabwareType("96 Well Microplate", 12, 8, False, None), "384 Well Plate": LabwareType("384 Well Plate", 24, 16, False, None),
             "Trough 250ml MCA96": LabwareType("Trough 250ml MCA96", 1, 96, True, None)}


class Mca96(unittest.TestCase):
    folder = Path("C:/scripts")

    def moved(self, change=lambda steps: steps, **spec):
        spec = {"roma": True, **spec}
        steps, tips = change(mca.dilution_steps(spec, MCA_KINDS, self.folder)), mca.tips_for(spec)
        return mca.wanted(spec), mca.follow(mca.play(steps, self.folder, tips), MCA_KINDS, tips)

    def test_nested_tips_need_a_confirmed_roma(self):
        self.assertEqual(mca.tips_for({"roma": True}).kind, "nested")
        self.assertEqual(mca.tips_for({"roma": False}).kind, "boxed")
        for bad in ({}, {"roma": None}, {"roma": "maybe"}, {"tip_supply": "nested"}, {"roma": False, "tip_supply": "nested"}):
            with self.assertRaises(EvoError):
                mca.tips_for(bad)
        self.assertEqual([q["field"] for q in mca.missing({"format": 384})], ["roma"])
        for spec in ({"roma": True}, {"roma": False}):
            tips = mca.tips_for(spec)
            wafers = [x for x in mca.tips_off_steps(tips) if x.startswith("Transfer_Rack")]
            self.assertEqual(len(wafers), spec["roma"])

    def test_quadrants_cover_a_384_plate_once(self):
        self.assertEqual([mca.quadrant(n)[0] for n in (1, 2, 3, 4)], [1, 2, 17, 18])         # A1, B1, A2, B2
        self.assertEqual(sorted(w for n in (1, 2, 3, 4) for w in mca.quadrant(n)), list(range(1, 385)))

    def test_steps_do_what_was_asked(self):
        for form, factor, plates, layer in ((384, 10, 1, 1), (384, 100, 4, 1), (384, 1600, 4, 2), (96, 100, 2, 8), (96, 101, 3, 4)):
            for roma in (True, False):
                want, got = self.moved(format=form, factor=factor, plates=plates, first_tips=layer, roma=roma)
                self.assertEqual(mca.differences(want, got), [], (form, factor, roma))
                for t in want["transfers"]:
                    self.assertTrue(2 <= t.volume_ul <= 200)

    def test_every_well_ends_at_its_total(self):
        for form, total in ((96, 200), (384, 100)):
            want, _ = self.moved(format=form, factor=100, plates=4)
            wells = {}
            for t in want["transfers"]:
                wells[t.dest, t.dest_pos] = wells.get((t.dest, t.dest_pos), 0) + t.volume_ul
            self.assertEqual({round(v, 2) for v in wells.values()}, {total})

    def test_read_plates(self):
        for form, factor, plates, reads, first in ((96, 100, 2, 2, 1), (96, 200, 1, 3, 1), (384, 20, 4, 3, 1), (384, 100, 3, 2, 12)):
            for roma in (True, False):
                spec = dict(format=form, factor=factor, plates=plates, reads=reads, first_tips=min(first, 16 if roma else 10), roma=roma)
                want, got = self.moved(**spec)                              # 12 and 10: the tips run out and are loaded again
                self.assertEqual(mca.differences(want, got), [], spec)
                self.assertEqual({len(x) for x in mca.reads_map(spec).values()}, {reads})
        self.assertEqual(mca.reads_map({"format": 96, "plates": 2, "reads": 2, "roma": True})["Sample Plate 2"], ["Read Plate 96 3", "Read Plate 96 4"])

    def test_menu_answers_the_deck_cannot_do(self):
        spec = {"format": 96, "roma": True}
        steps, tips = mca.dilution_steps(spec, MCA_KINDS, self.folder), mca.tips_for(spec)
        subs = {str(self.folder / f): x for f, x in zip(tips.files[1:], (mca.tips_on_steps(tips), mca.tips_off_steps(tips)))}
        for answers in ({"nPlates": 2, "nReads": 3}, {"nReads": 1.5}, {"nPlates": 2.5}, {"nReads": 3, "dilutionFactor": 101}):
            self.assertEqual(replay(steps, None, {}, subs, answers), ([], True), answers)
        self.assertFalse(replay(steps, None, {}, subs, {"nPlates": 2, "nReads": 2})[1])

    def test_print_names_plates_and_wells(self):
        words = "\n".join(mca.contents(mca.dilution_steps({"format": 384, "plates": 4, "roma": True}, MCA_KINDS, self.folder), MCA_KINDS))
        for expected in ("Aspirate volBufferR uL from Buffer\n", "to Read Plate 384, head's A1 on B2", "Mix volMix uL in Read Plate 384, head's A1 on A2, 3 times"):
            self.assertIn(expected, words)
        self.assertNotIn("MCAAspirate", words)

    def test_layers_run_down_stack_a_and_then_b(self):
        self.assertEqual(self.moved(format=384, factor=100, plates=4)[1]["tips"],
                         [(mca.NEST, n) for n in (0, 3, 6, 9, 12, 15, 18, 21, 1)])
        self.assertEqual([g for g, _ in self.moved(format=384, factor=100, plates=4, roma=False)[1]["tips"]], [9] * 2 + [52] * 4 + [58] * 3)

    def test_mistakes_are_caught(self):
        want, got = self.moved(lambda s: [x.replace(",volBufferR,", ",volBufferInt,") for x in s], format=96, factor=10)
        self.assertTrue(mca.differences(want, got))
        with self.assertRaises(EvoError):         # more picked up than dispensed
            self.moved(lambda s: [x.replace("volSampleR,22", "volBufferR,22") for x in s], format=96, factor=10)
        with self.assertRaises(EvoError):         # tips never dropped
            self.moved(lambda s: [x for x in s if "tips-off" not in x], format=96, factor=10)
        for bad in ({"factor": 5000}, {"plates": 5}, {"plates": 2, "reads": 3}, {"reads": 4}, {"factor": 101, "reads": 3}, {"format": 1536}, {"first_tips": 17}, {"factor": {"default": 5}}):
            with self.assertRaises(EvoError):
                mca.dilution_steps({"format": 96, "roma": True, **bad}, MCA_KINDS, self.folder)

    def test_log_is_read(self):
        text = """E 17:19:18  0 Line    2 : Get DiTis
              MCA96: Get tips DiTi 200ul Nested MCA96 [8,1] [431]
E 17:19:23  0 Line    4 : Dispense
              MCA96: Dispense 82.90\xb5l  1, 2 384 Well Plate [44,1]
                                        50.00\xb5l "Water free dispense" MCA96 DiTi <20.01 - 200.01\xb5l> Single 
              MCA96: Mix 50.00\xb5l 3x  2, 1 384 Well Plate [44,1]
                                  50.00\xb5l "Water free dispense" MCA96 DiTi <20.01 - 200.01\xb5l> Single 
              MCA96: Drop tips DiTi Nested Waste [8,17]
              Transfer Labware 'DiTi 200ul Nested MCA96' from Grid 52, Site 1 (DiTi Nest 3 Pos MCA96 200) to Grid 58, Site 11 (DiTi Nest 2+W LiHa 350)
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.log"
            path.write_text(text, encoding="cp1252")
            got = mca.read_log(path)
        self.assertEqual(got["moves"], [("Get", 8, 0), ("Dispense", 44, 0, (1, 2), 50.0, 1, "Water free dispense"),
                                        ("Mix", 44, 0, (2, 1), 50.0, 3, "Water free dispense"), ("Drop", 8, 16), ("Wafer", 52, 0, 58, 10, "RoMa")])
        self.assertFalse(got["finished"])


class Pooling(unittest.TestCase):
    """Six source wells into one. Reads this PC's EVOware, saves and runs nothing."""

    @classmethod
    def setUpClass(cls):
        cls.helper = Helper()
        if not (cls.helper.config.scripts / "NewScript1.esc").is_file():
            raise unittest.SkipTest("This PC does not have the worktable.")
        cls.folder = Path(__file__).parents[1] / "examples"

    def spec(self, **changes):
        return {**load(self.folder / "evo-pool.json"), **changes}

    def flat(self, spec):
        steps, plan, done = self.helper.pool_plan(spec)
        got, stopped = replay(steps, plan, {}, {})
        return got, plan, done, stopped

    def refused(self, why, **changes):
        with self.assertRaisesRegex(EvoError, why):
            self.helper.pool_plan(self.spec(**changes))

    def test_every_pick_is_drawn_once_with_its_own_tip(self):
        flat, plan, done, stopped = self.flat(self.spec())
        moved, tips = read_steps_back(flat, plan)
        self.assertEqual((stopped, tips, len(moved), sum(t.volume_ul for t in moved)), (False, 7, 6, 1200))
        self.assertEqual({(t.source_pos, t.volume_ul) for t in moved}, {(1, 200), (49, 200), (34, 300), (43, 300), (16, 100), (32, 100)})
        self.assertEqual({(t.dest, t.dest_pos) for t in moved}, {("Mother Plate 2", 1)})
        self.assertEqual(pool.one_source_each(pool.step_moves(flat, plan)), [])
        self.assertEqual(pool.mixes(plan, done), [("Mother Plate 2", 1, 600, 5)])

    def test_one_channel_at_a_time_in_the_pool(self):
        flat, *_ = self.flat(self.spec())
        masks = [int(re.match(r"\w+\((\d+)", x)[1]) for x in flat if x.startswith("Dispense(")]
        self.assertEqual(masks, [1, 2, 4, 8, 16, 32])

    def test_a_pick_over_the_tip_goes_back_with_the_same_tip(self):
        flat, plan, done, _ = self.flat(load(self.folder / "evo-pool-split.json"))
        moved, tips = read_steps_back(flat, plan)
        self.assertEqual((done["passes"], tips, len(moved), sum(t.volume_ul for t in moved)), ([2, 2, 2, 2, 1, 1], 7, 10, 1200))
        self.assertEqual(run_checks(plan, moved, tips)["problems"], 0)
        self.assertEqual(pool.one_source_each(pool.step_moves(flat, plan)), [])

    def test_more_picks_than_channels(self):
        picks = [{"source_well": f"{r}{c}", "volume_ul": 50} for c in (1, 2) for r in "ABCDEFGH"][:11]
        flat, plan, *_ = self.flat(self.spec(picks=picks))
        self.assertEqual((len(read_steps_back(flat, plan)[0]), read_steps_back(flat, plan)[1]), (11, 12))

    def test_refused_before_anything_is_written(self):
        picks = self.spec()["picks"]
        self.refused("1200 uL, and its well holds 1000", well_max_ul=1000)
        self.refused("A1 is picked twice", picks=picks + [{"source_well": "A1", "volume_ul": 50}])
        self.refused("more than the 250 uL", source_ul=300)
        self.refused("the pool itself", picks=picks + [{"source": "Mother Plate 2", "source_well": "A1", "volume_ul": 50}])
        self.refused("less than 3 uL", picks=[{"source_well": "A1", "volume_ul": 2}])
        self.refused("less than the pool", picks=[{"source_well": "A1", "volume_ul": 100}], mix_ul=100)
        self.refused("free dispense", liquid_class="Water wet contact")
        self.refused("well_max_ul", well_max_ul=None)

    def test_a_pool_too_close_to_the_tips_is_refused(self):
        self.refused("mm of air", picks=[{"source_well": w, "volume_ul": 700} for w in ("A1", "B1", "C1")], well_max_ul=2200)

    def test_the_script_stops_itself_when_a_setting_makes_the_pool_too_big(self):
        steps, plan, _ = self.helper.pool_plan(self.spec())
        for old, new in (('volPick3,"300"', 'volPick3,"1400"'), ('volWellMax,"2200"', 'volWellMax,"1100"'), ('volMix,"600"', 'volMix,"1200"')):
            changed = [x.replace(old, new) for x in steps]
            self.assertNotEqual(changed, steps)
            flat, stopped = replay(changed, plan, {}, {})
            self.assertEqual((flat, stopped), ([], True))

    def test_a_tip_in_two_sources_is_found(self):
        moves = [("get", 1, "", 0), ("aspirate", 1, "P", 1), ("aspirate", 1, "P", 1)]
        self.assertEqual(pool.one_source_each(moves), [])
        self.assertEqual(len(pool.one_source_each(moves + [("aspirate", 1, "P", 2)])), 1)

    def test_a_worklist_has_to_say_that_it_does_not_mix(self):
        with self.assertRaisesRegex(ActionError, "does not mix"):
            self.helper.create_pool_worklist(self.spec())


class ReaderDeck(Offline):
    def test_a_deck_that_was_not_saved_is_not_used(self):
        folder = Path(self.config.scripts) / "EvoAgent"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "MCA-nested-sunrise-deck.esc").write_bytes(b"")
        templates = Path(self.config.database) / "wt_templates"
        templates.mkdir(exist_ok=True)
        ids = ";".join(["14", *["-1"] * 70]) + ";"
        lines = ["00000000", "--{ CFG }--", "999;214;32;", ids, *["998;0;"] * 70, *reader.NO_DEVICE, "998;1;", "--{ RPG }--", "--{ LAB }--", ""]
        (templates / "Empty.ewt").write_bytes("\r\n".join(lines).encode())
        sent = []

        def refuse(config, source, steps, target):
            sent.append((Path(config.scripts) / source).read_bytes().decode().split("\r\n"))
            (Path(config.scripts) / target).write_bytes(b"")
            raise EvoError("no")
        with mock.patch.object(mca, "save_script", refuse), self.assertRaises(EvoError):
            mca.make_deck(self.config, mca.tips_for({"roma": True}), True)
        at = sent[0].index("998;4;0;System;")
        self.assertEqual(sent[0][at - 1:at + 6], [*reader.DEVICE, "998;1;"])
        self.assertEqual(sorted(x.name for x in folder.iterdir()), [])


class Reader(unittest.TestCase):
    folder = Path("C:/scripts")
    moved = Mca96.moved

    def test_one_plate_is_read_while_the_next_is_prepared(self):
        for plates, reads, factor in ((1, 1, 200), (2, 2, 200), (4, 1, 100), (1, 3, 200), (2, 1, 1600)):
            want, got = self.moved(format=96, plates=plates, reads=reads, factor=factor, read_seconds=120)
            self.assertEqual(mca.differences(want, got), [])
            self.assertEqual(len(want["read"]), plates * reads)
            plain, _ = self.moved(format=96, plates=plates, reads=reads, factor=factor)
            self.assertEqual((plain["transfers"], plain["tips"]), (want["transfers"], want["tips"]))
        spec = {"format": 96, "plates": 2, "reads": 2, "factor": 200, "roma": True, "read_seconds": 120}
        flat = mca.play(mca.dilution_steps(spec, MCA_KINDS, self.folder), self.folder, mca.tips_for(spec))
        lines = mca.dilution_steps(spec, MCA_KINDS, self.folder)
        self.assertIn("Export(0,32,0,0,1,40,0,1);", lines)                 # its report, before EVOware forgets it
        self.assertNotIn(",40,0", lines[-1])
        starts = [n for n, x in enumerate(flat) if x.startswith("StartTimer")]
        waits = [n for n, x in enumerate(flat) if x.startswith("WaitTimer")]
        self.assertEqual((len(starts), len(waits)), (4, 4))
        for begin, end in zip(starts[:-1], waits):
            self.assertTrue(any(x.startswith("MCADispense") for x in flat[begin:end]))
        doors = [n for n, x in enumerate(flat) if x.startswith("FACTS")]
        self.assertEqual(len(doors), 16)                                     # open and close, in and out, four plates
        for n in (doors[0], doors[1], doors[-1]):
            with self.assertRaises(EvoError):
                mca.follow(flat[:n] + flat[n + 1:], MCA_KINDS, mca.tips_for(spec))

    def test_it_is_refused_when_it_cannot_be_done(self):
        for bad in ({"format": 384}, {"roma": False}, {"read_seconds": 10}, {"read_seconds": 900}, {"read_seconds": "soon"}, {"read_seconds": float("nan")}):
            with self.assertRaises(EvoError):
                mca.wanted({"format": 96, "roma": True, "read_seconds": 120, **bad})

    def test_mistakes_are_caught(self):
        last = f'Subroutine("{self.folder / reader.FILES[1]}",0);'
        first = f'Subroutine("{self.folder / reader.FILES[0]}",0);'
        for change in (lambda s: s[:len(s) - 1 - s[::-1].index(last)] + s[len(s) - s[::-1].index(last):],      # left in the reader
                       lambda s: [x for x in s if x != last],                                                 # two plates at once
                       lambda s: [set_var("nextPlate", 1) if x.startswith("Variable(nextPlate,") else x for x in s]):
            with self.assertRaises(EvoError):
                self.moved(change, format=96, plates=2, factor=200, read_seconds=120)
        want, got = self.moved(lambda s: [x for x in s if x not in (first, last)], format=96, factor=200, read_seconds=120)
        self.assertTrue(mca.differences(want, got))

    def test_stays_in_the_log(self):
        text = """@ 23:58:59  0 RPG_FACTS::execute -> Executionstring: Sunrise_Open()#64535
E 23:59:00  0 Line    4 : Transfer Labware
              Transfer Labware '96 Well Microplate' from Grid 40, Site 1 (MP 3Pos Flat) to Grid 1, Site 1 (Sunrise)
@ 23:59:09  0 RPG_FACTS::execute -> Executionstring: Sunrise_Close()#64535
E 23:59:10  0 Line    5 : Start Timer
              Timer 1 started
              MCA96: Dispense 82.90\xb5l  1, 2 96 Well Microplate [40,2]
@ 00:01:12  0 RPG_FACTS::execute -> Executionstring: Sunrise_Open()#64535
E 00:01:12  0 Line    7 : Transfer Labware
              Transfer Labware '96 Well Microplate' from Grid 1, Site 1 (Sunrise) to Grid 40, Site 1 (MP 3Pos Flat)
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.log"
            path.write_text(text, encoding="cp1252")
            found = reader.visits(path)
            path.write_text(text.replace("Sunrise_Close", "Sunrise_Status"), encoding="cp1252")
            self.assertTrue(reader.check_visits(reader.visits(path), [(40, 1)], 120))
        self.assertEqual(found, [{"from": (40, 1), "to": (40, 1), "seconds": 122.0, "head": 1, "door": True}])
        self.assertEqual(reader.check_visits(found, [(40, 1)], 120), [])
        for homes, wait in (([(40, 2)], 120), ([(40, 1), (40, 2)], 120), ([(40, 1)], 180)):
            self.assertTrue(reader.check_visits(found, homes, wait))

    @unittest.skipUnless(CSCRIPT.is_file(), "needs Windows Script Host")
    def test_made_up_readings(self):
        with tempfile.TemporaryDirectory() as folder:
            harness = Path(folder) / "h.vbs"
            fake = (Path(actions.__file__).parent / "csv_harness.vbs").read_text().split("Dim Evoware")[0]
            harness.write_text(fake + f"""Dim Evoware, code, i
Set Evoware = New FakeEvoware
code = Replace(CreateObject("Scripting.FileSystemObject").OpenTextFile("{reader.MOCK_VBS}").ReadAll, "Option Explicit", "")
Evoware.SetStringVariable "readFolder", "{folder}"
For i = 1 To 4
  Evoware.SetDoubleVariable "inPlate", i
  Evoware.SetDoubleVariable "inSample", (i + 1) \\ 2
  Execute code
  If Evoware.GetDoubleVariable("readOk") <> 1 Then WScript.Quit 1
Next
""")
            subprocess.run([str(CSCRIPT), "//nologo", "//T:20", str(harness)], check=True, timeout=30, capture_output=True)
            files = sorted(Path(folder).glob("SIMULATED*.csv"))
            reads = {"Sample Plate 1": ["Read Plate 96 1", "Read Plate 96 2"], "Sample Plate 2": ["Read Plate 96 3", "Read Plate 96 4"]}
            self.assertEqual(reader.check_readings(files, reads), [])
            self.assertTrue(reader.check_readings(files[:3], reads))
            self.assertGreater(len({x.split(",")[3] for x in files[0].read_text().splitlines()}), 80)
            files[0].write_text(files[0].read_text().replace(",A1,", ",A2,"))
            self.assertTrue(reader.check_readings(files, reads))


@unittest.skipUnless(CSCRIPT.is_file(), "needs Windows Script Host")
class CsvScripts(Offline):
    def file(self, text):
        path = Path(self.config.database) / "volumes.csv"
        path.write_text(text)
        return path

    def wells(self, count, volume=lambda n: 10 + n):
        return "well,volume_ul\n" + "".join(
            f"{'ABCDEFGH'[n % 8]}{n // 8 + 1},{volume(n)}\n" for n in range(count))

    def test_vbscript_reads_what_python_reads(self):
        for count in (1, 8, 20, 96):
            path = self.file(self.wells(count, lambda n: 0 if n == 5 else 3 + n * 1.25))
            columns = run_vbs(path, count, 3, 200)
            self.assertEqual(len(columns), -(-count // 8))
            got = {n + 1: v for n, v in enumerate(sum(columns, [])) if v}
            _, rows = read_csv(path, count, PLATE)
            self.assertEqual(got, {r["dest_well"]: r["volume_ul"] for r in rows})

    def test_fewer_samples_than_lines(self):
        self.assertEqual(run_vbs(self.file(self.wells(20)), 9, 3, 200)[1], [18, 0, 0, 0, 0, 0, 0, 0])

    def test_vbscript_refuses_bad_files(self):
        good = self.wells(8)
        for name, text in {"header": good.replace("volume_ul", "vol"), "empty": "", "repeat": good + "A1,50\n",
                           "too small": good.replace("A1,10", "A1,2.9"), "too big": good.replace("A1,10", "A1,201"),
                           "negative": good.replace("A1,10", "A1,-5"), "no well": good.replace("A1,", "I1,"),
                           "comma decimal": good.replace("A1,10", "A1,10,5"),
                           "missing": good.replace("C1,12\n", "")}.items():
            with self.subTest(name), self.assertRaisesRegex(EvoError, "Volume file"):
                run_vbs(self.file(text), 8, 3, 200)

    def test_steps_move_the_file_volumes(self):
        path = self.file(self.wells(20))
        samples, rows = read_csv(path, None, PLATE)
        plan = self.plan([{"source": "Buffer", "dest": "Dest", **r} for r in rows])
        steps = write_csv_steps(plan, "Buffer", "Dest", path, Path("C:/x/csv_volumes.vbs"), samples)
        self.assertEqual(sum(s.startswith("Aspirate") for s in steps), 1)
        got = []
        for turn, volumes in enumerate(run_vbs(path, samples, 3, 200)):
            got += read_steps_back(play(steps, volumes), plan, {"columns1": turn})[0]
        self.assertEqual(run_checks(plan, got, 24)["problems"], 0)


class Concentrations(unittest.TestCase):
    def made(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.csv"
            path.write_text(text, encoding="ascii")
            return from_concentrations(path, target=10, final=100)

    def test_sums_and_flags(self):
        made, flagged = self.made("well,conc\nA1,50\nB1,10\nC1,8\nD1,400\nE1,10.1\nF1,0\n")
        self.assertEqual(made, [("A1", 20.0, 80.0), ("B1", 100.0, 0.0)])
        self.assertEqual([f[:2] for f in flagged], ["C1", "D1", "E1", "F1"])

    def test_bad_files_are_refused(self):
        for text in ("", "well,volume_ul\nA1,5\n", "well,conc\nA1,nan\n", "well,conc\nA1,-4\n", "well,conc\nA1,x\n",
                     "well,conc\nA1,50\na1,60\n", "well,conc\nI1,50\n", "well,conc\nA1\n", "well,conc\nA1,2\n"):
            with self.assertRaises(EvoError, msg=text):
                self.made(text)


class TipLoads(unittest.TestCase):
    def test_extra_liquid_and_air_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "DefaultLCs.XML").write_text(
                '<LiquidClass name="W"><SubClass tipType="Standard" all="True"></SubClass>'
                '<SubClass tipType="DiTi" all="False" min="15.01" max="200.01"><Aspirate><Single speed="1">'
                '<STAG volume="20" /><LAG volume="5" /><TAG volume="10" /></Single></Aspirate>'
                '<Calibration><Single offset="0.9" factor="1.034" /></Calibration></SubClass></LiquidClass>'
                '<LiquidClass name="W2"><SubClass tipType="DiTi" all="True"></SubClass></LiquidClass>', encoding="utf-8")
            self.assertEqual(read_tip_loads(Path(folder), "W"), [(15.01, 200.01, 0.9, 1.034, 10.0)])


class RunLogs(Offline):
    """The log lines are in the form EVOware 2.8 wrote on 2026-12-28."""

    def run_of(self, plan, change=lambda t: t, rack="Tips 200"):
        lines = ['D 15:18:26    Starting program "Test" (lines 1 to 6)']
        for n, t in enumerate(map(change, plan.transfers)):
            lines.append(f"              tip 1 : fetch DiTis  {n // 8 + 1}, {n % 8 + 1} {rack} [7,1] (x)")
            for verb, label, pos in (("aspirate", t.source, t.source_pos), ("dispense", t.dest, t.dest_pos)):
                place, kind = plan.placed[label], plan.kind(label)
                col, row = divmod((pos or 1) - 1, kind.rows)
                lines += [f"              tip 1 : {verb} {t.volume_ul + 2.6:.2f}\xb5l  {col + 1}, {row + 1} "
                          f"{kind.name} [{place.grid},{place.site + 1}]",
                          f'{"":31}{t.volume_ul:.2f}\xb5l "{plan.liquid_class}" DiTi <3.00 - 15.00\xb5l> Single ']
        path = Path(self.config.database) / "run.LOG"
        path.write_text("\n".join([*lines, "Script finished."]), encoding="cp1252")
        return read_run(path, plan)

    def test_match_and_mismatch(self):
        plan = self.plan([{"source": "Buffer", "dest": "Dest", "dest_well": n, "volume_ul": 10 + n}
                          for n in range(1, 13)])
        run = self.run_of(plan)
        self.assertTrue(run["finished"])
        self.assertEqual(compare(plan, run), [])
        self.assertIn("does not go with", " ".join(compare(plan, self.run_of(plan, rack="Tips 50"))))
        for change in ({"volume_ul": 11.5}, {"dest_pos": 40}):
            wrong = self.run_of(plan, lambda t: replace(t, **change) if t.dest_pos == 3 else t)
            self.assertEqual(len(compare(plan, wrong)), 2, change)


class Http(Offline):
    def setUp(self):
        super().setUp()
        HelperHandler.helper = self.helper
        self.addCleanup(setattr, HelperHandler, "log_message", HelperHandler.log_message)
        HelperHandler.log_message = lambda *a: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), HelperHandler)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"

    def call(self, path, body=None, origin=None):
        request = urllib.request.Request(self.base + path, json.dumps(body).encode() if body is not None else None,
                                         {"Origin": origin} if origin else {})
        try:
            with urllib.request.urlopen(request) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    def test_routes(self):
        self.assertEqual(self.call("/health")[1]["can_simulate"], False)
        status, done = self.call("/actions/create_worklist", {"spec": spec(stamp(1))})
        self.assertEqual((status, done["problems"]), (200, 0))
        self.assertEqual(self.call(f"/outputs/{done['id']}")[0], 200)
        self.assertEqual(len(self.call("/worktables/deck.esc")[1]["labware"]), 6)
        self.assertEqual(self.call("/actions/create_worklist", {"spec": {}})[0], 400)
        self.assertEqual(self.call("/health", origin="https://example.com")[0], 403)

    def test_template(self):
        self.assertEqual([self.call("/templates/dilution")[1][k] for k in ("total_ul", "base_df")], [200, 40])
        self.assertEqual(self.call("/templates/other")[0], 404)

    def test_nothing_runs_a_script(self):
        for name in ("run", "start", "logon"):
            self.assertEqual(self.call(f"/actions/{name}", {})[0], 404)
        self.assertEqual({a for a in ACTIONS if re.search("run|simulate|start|logon", a)}, {"simulate", "simulate_method", "runner_status"})
        # Both ways to run look in EVOware's log for EVOsim before they start anything.
        for file in ("evo_runner.ps1", "start_evo_script.ps1"):
            text = (Path(bridge.__file__).parents[1] / file).read_text(encoding="utf-8-sig")
            first = text.index("Invoke-Script $warmUp") if "runner" in file else text.index("$evo.StartScript(")
            self.assertLess(text.index("dongle type3D SIM found"), first)
        code = [l for l in Path(bridge.__file__).with_name("script_api.ps1").read_text().splitlines()
                if not l.startswith("#")]
        self.assertNotRegex("\n".join(code), r"(?i)logon|StartScript|PrepareScript|SystemClass|ExecuteScript")


LIVE = Config()


@unittest.skipUnless(LIVE.api_dll.is_file() and (LIVE.scripts / "NewScript1.esc").is_file(),
                     "needs EVOware 2.8 and Cyrus's NewScript1 worktable")
class Live(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.helper = Helper(Config(work_dir=Path(tmp.name), worklist_out=Path(tmp.name)))

    def test_our_checksum_agrees_with_files_evoware_wrote(self):
        for path in (LIVE.scripts / "NewScript1.esc", LIVE.database / "Carrier.cfg"):
            self.assertTrue(checksum_ok(path.read_bytes()), path.name)

    def test_labware_list_has_the_tips(self):
        self.assertEqual(read_labware(LIVE.database)["DiTi 200ul Filter LiHa"].tip_capacity_ul, 210)

    def test_native_script_through_evowares_api(self):
        original = (LIVE.scripts / "NewScript1.esc").read_bytes()
        for example in ("evo-stamp-plate.json", "evo-normalize.json"):
            done = self.helper.create_script(load(Path(__file__).parents[1] / "examples" / example))
            path = Path(done["path"])
            self.addCleanup(path.unlink)
            self.assertEqual(done["problems"], 0, done["checks"])
            self.assertEqual(done["checks"][0]["status"], "ok")
            self.assertEqual(read_steps(path), done["lines"])
        done = self.helper.create_csv_script(load(Path(__file__).parents[1] / "examples" / "evo-normalize-csv.json"))
        self.addCleanup(Path(done["path"]).unlink)
        self.assertEqual((done["problems"], read_steps(Path(done["path"]))), (0, done["lines"]), done["checks"])
        self.assertEqual((LIVE.scripts / "NewScript1.esc").read_bytes(), original)

    @unittest.skipUnless((LIVE.database / "wt_templates" / "Empty.ewt").is_file(), "needs EVOware's empty worktable")
    def test_mca_dilution_through_evowares_api(self):
        done = self.helper.create_mca_dilution(load(Path(__file__).parents[1] / "examples" / "evo-mca-384-dilution.json"))
        path = Path(done["path"])
        self.addCleanup(path.unlink)
        self.assertEqual((checksum_ok(path.read_bytes()), read_steps(path), done["tip_sets"]), (True, done["lines"], 9))


if __name__ == "__main__":
    unittest.main()
