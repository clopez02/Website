"""The EVOsim runner's hand-over. Starts nothing; the Live tests save scripts through EVOware's API and delete them."""
import hashlib
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evo_helper import runner                          # noqa: E402
from evo_helper.actions import ActionError, Helper     # noqa: E402
from evo_helper.config import Config                   # noqa: E402
from evo_helper.worktable import EvoError, read_steps, read_worktable    # noqa: E402

DECK = ["x", "--{ CFG }--", "999;1;32;", "14;-1;5;5;7;", "998;0;", "998;2;Tips A;Plate;", "998;T1;P1;", "998;1;Tips B;", "998;T2;", "998;1;Plate;", "998;P2;",
        "998;0;", "--{ RPG }--", ""]


class HandOver(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Config(work_dir=Path(tmp.name), database=Path(tmp.name) / "db")
        self.folder = runner.jobs(self.config)
        self.folder.mkdir()
        self.script = Path(tmp.name) / "A-sim.esc"
        self.script.write_bytes(b"abc")

    def say(self, state, seen=None, note=""):
        (self.folder / "status.json").write_text(json.dumps({"state": state, "job": "", "note": note, "seen": time.time() if seen is None else seen}))

    def test_status(self):
        self.assertEqual(runner.status(self.config)["state"], "closed")
        self.say("ready")
        self.assertEqual(runner.status(self.config)["state"], "ready")
        self.say("ready", seen=time.time() - 60)
        self.assertEqual(runner.status(self.config)["state"], "closed")
        self.say("sign-in", seen=time.time() - 600)          # it waits for a person, so it has no heartbeat
        self.assertEqual(runner.status(self.config)["state"], "sign-in")

    def answer(self, ended, note=""):
        def tick(_):
            self.say("ready")
            for f in self.folder.glob("job-*.json"):
                self.job = json.loads(f.read_text())
                f.unlink()
                (self.folder / f"result-{self.job['id']}.json").write_text(json.dumps({"ended": ended, "note": note}))
        return tick

    def test_a_job_names_the_script_and_its_content(self):
        self.say("ready")
        self.assertEqual(runner.run(self.config, self.script, wait=self.answer("done"))["ended"], "done")
        self.assertEqual((self.job["script"], self.job["sha256"]), ("A-sim.esc", hashlib.sha256(b"abc").hexdigest().upper()))
        self.assertEqual([x.name for x in self.folder.iterdir()], ["status.json"])

    def test_a_run_that_does_not_end_well_is_an_error(self):
        self.say("ready")
        with self.assertRaisesRegex(EvoError, "aborted"):
            runner.run(self.config, self.script, wait=self.answer("aborted"))

    def test_stuck_or_closed_stops_the_wait_and_takes_the_job_back(self):
        for state in ("stuck", "closed"):
            self.say("ready")
            with self.subTest(state), self.assertRaisesRegex(EvoError, "did not finish"):
                runner.run(self.config, self.script, wait=lambda _: self.say(state))
            self.assertEqual(list(self.folder.glob("job-*")), [])

    def test_nothing_is_written_when_the_runner_is_not_open(self):
        helper = Helper(self.config)
        with mock.patch.object(helper, "create_pool_script") as made, self.assertRaisesRegex(ActionError, "not ready"):
            helper.simulate({"action": "create_pool_script", "spec": {}})
        made.assert_not_called()
        for action in ("create_mca_dilution", "simulate_method", "_save", None):
            with self.assertRaisesRegex(ActionError, "Send an action"):
                helper.simulate({"action": action, "spec": {}})


class Twins(unittest.TestCase):
    def cleared(self, used, tips, deck=DECK):
        return runner.clear_grid("\r\n".join(deck), used, tips).split("\r\n")[3:]

    def test_grid_1_is_emptied(self):
        self.assertEqual(self.cleared({"P2"}, {"Tips B"}), ["14;-1;-1;5;7;", "998;0;", "998;0;", *DECK[7:]])

    def test_tips_on_grid_1_take_a_place_that_is_not_used(self):
        self.assertEqual(self.cleared({"P2"}, {"Tips A"}), ["14;-1;-1;5;7;", "998;0;", "998;0;", *DECK[5:7], *DECK[9:]])

    def test_refused_when_grid_1_is_needed(self):
        with self.assertRaisesRegex(EvoError, "labware on grid 1"):
            self.cleared({"P1"}, {"Tips B"})
        with self.assertRaisesRegex(EvoError, "no other carrier"):
            self.cleared({"P2"}, {"Tips A", "Tips B"})

    def test_a_free_grid_1_changes_nothing(self):
        deck = ["x", "--{ CFG }--", "999;1;32;", "14;-1;-1;7;", "998;0;", "998;0;", "998;1;Plate;", "998;P2;", "998;0;", "--{ RPG }--", ""]
        self.assertEqual(self.cleared({"P2"}, {"Tips A"}, deck), deck[3:])

    def test_steps_that_wait_for_a_person(self):
        ask = 'Variable(n,"8",1,"Samples",1,1.000000,96.000000,0,2,1,1);'
        fixed = 'Variable(n,"8",0,"",0,1.000000,10.000000,0,2,0,0);'
        self.assertEqual(runner.questions([ask, fixed, 'UserPrompt("x",1,-1);', 'Comment("y");']), [ask, 'UserPrompt("x",1,-1);'])


class Live(unittest.TestCase):
    def setUp(self):
        self.config = Helper().config
        self.deck = self.config.scripts / "NewScript1.esc"
        if not self.deck.is_file() or not self.config.api_dll.is_file():
            self.skipTest("This PC does not have EVOware and the worktable.")

    def test_the_twin_has_the_same_steps_and_an_empty_grid_1(self):
        from evo_helper.bridge import save_script
        from evo_helper.plan import make_plan
        steps = ['GetDITI2(1,"DiTi 1000ul Filter LiHa",0,0,10,70);', "DropDITI(1,25,6,10,70,0);"]
        script = self.config.scripts / "EvoAgent" / "runner-test.esc"
        save_script(self.config, self.deck.name, steps, "EvoAgent\\runner-test.esc")
        self.addCleanup(script.unlink)
        plan = make_plan({"worktable": self.deck.name, "liquid_class": "Water free dispense", "waste": "Waste",
                          "tips": {"type": "DiTi 1000ul Filter LiHa", "channels": 8},
                          "transfers": [{"source": "Mother Plate 1", "source_well": 1, "dest": "Mother Plate 2", "dest_well": 1, "volume_ul": 50}]}, self.config)
        twin = runner.make_twin(self.config, script, plan)
        self.addCleanup(twin.unlink)
        self.assertEqual(read_steps(twin)[2:], steps)
        self.assertEqual(read_steps(twin)[1], 'Set_DITI_Counter2("DiTi 1000ul Filter LiHa","7","1","1",0);')
        before, after = read_worktable(self.deck), read_worktable(twin)
        self.assertFalse([p for p in after if p.grid == 1])
        self.assertEqual([p for p in after if p.grid > 7], [p for p in before if p.grid > 7])


if __name__ == "__main__":
    unittest.main()
