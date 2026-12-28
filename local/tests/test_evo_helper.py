"""Tests for the EVO helper.

    python -m unittest discover -s local/tests

Most use a small made-up worktable and need no EVOware. The Live tests read this
PC's EVOware, and save one script through its API and delete it again. Nothing
is ever run.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evo_helper import actions, bridge                                        # noqa: E402
from evo_helper.actions import ACTIONS, ActionError, Helper                   # noqa: E402
from evo_helper.checks import run_checks                                      # noqa: E402
from evo_helper.config import Config                                          # noqa: E402
from evo_helper.plan import make_plan                                         # noqa: E402
from evo_helper.recommend import FACTS, recommend                             # noqa: E402
from evo_helper.script import read_selection, read_steps_back, selection, write_steps    # noqa: E402
from evo_helper.server import HelperHandler                                   # noqa: E402
from evo_helper.worklist import read_gwl, write_gwl                           # noqa: E402
from evo_helper.worktable import (EvoError, LabwareType, checksum, checksum_ok, read_labware,  # noqa: E402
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
        self.assertEqual(pick("volumes_change_each_run", "people_edit_it"), ("worklist", "native"))
        self.assertEqual(pick("started_by_software"), ("api", None))
        self.assertEqual(pick("started_by_software", "people_edit_it"), ("native", "api"))
        self.assertEqual(len(recommend({})["questions"]), 3)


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

    def test_nothing_runs_a_script(self):
        for name in ("run", "simulate", "start", "logon"):
            self.assertEqual(self.call(f"/actions/{name}", {})[0], 404)
            self.assertFalse(any(name in a for a in ACTIONS))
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
        self.assertEqual((LIVE.scripts / "NewScript1.esc").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
