"""Cherry picks from a workflow spec. Reads this PC's EVOware, saves and runs nothing."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evo_helper import cherry                          # noqa: E402
from evo_helper.actions import Helper                  # noqa: E402
from evo_helper.worktable import EvoError              # noqa: E402

FOLDER = Path(__file__).resolve().parents[2] / "evo-agent" / "handoffs" / "02-cherry-pick"
ASKED = [(1, "A1", "A1", 200), (2, "A7", "B1", 200), (3, "B5", "C1", 300), (4, "C6", "D1", 300), (5, "H2", "E1", 100), (6, "H4", "F1", 100)]


class CherryPick(unittest.TestCase):
    def setUp(self):
        self.config = Helper().config
        if not (self.config.scripts / "NewScript1.esc").is_file():
            self.skipTest("This PC does not have the worktable.")
        self.spec, self.setup = (json.loads((FOLDER / f).read_text(encoding="utf-8")) for f in ("workflow-spec.json", "setup.json"))

    def plan(self, rows="", **setup):
        self.spec["transfers"]["csv"] += rows
        return cherry.plan_of(self.spec, {**self.setup, **setup}, self.config)

    def test_six_aspirates_and_one_shared_dispense(self):
        plan = self.plan()
        lines = cherry.steps(plan)
        report = cherry.check(plan, lines)
        self.assertEqual((report["problems"], report["steps"]), (0, {"GetDITI2": 1, "Aspirate": 6, "Dispense": 1, "DropDITI": 1}))

    def test_a_new_column_starts_a_new_trip(self):
        plan = self.plan("\nSource,A2,Destination,A2,50")
        report = cherry.check(plan, cherry.steps(plan))
        self.assertEqual((report["steps"]["Dispense"], report["steps"]["GetDITI2"]), (2, 2))

    def test_refused(self):
        for why, rows, setup in (("filled 2 times", "\nSource,A2,Destination,F1,50", {}), ("drawn from 2 times", "", {}),
                                 ("does not fit", "", {"dest_max_ul": 250}),
                                 ("does not split", "", {"tips": {"type": "DiTi 200ul Filter LiHa", "channels": 8}})):
            self.setUp()
            rows = rows or ("\nSource,A1,Destination,G1,50" if "drawn" in why else "")
            with self.subTest(why), self.assertRaisesRegex(EvoError, why):
                self.plan(rows, **setup)

    def test_a_class_without_level_detection_is_refused(self):
        for first, second, want in (("True", "True", True), ("True", "False", False)):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "DefaultLCs.XML").write_text('<LiquidClass name="X">' + "".join(
                    f'<SubClass tipType="DiTi"><Aspirate><LLD detect="{x}" /></Aspirate>' for x in (first, second)) + "</LiquidClass>", encoding="utf-8")
                self.assertEqual(cherry.detects(Path(tmp), "X"), want)
        with mock.patch.object(cherry, "detects", return_value=False), self.assertRaisesRegex(EvoError, "liquid level"):
            self.plan()

    def test_the_log_gives_tip_wells_and_volumes(self):
        plan, out = self.plan(), ['Starting program "x"', "  Line    4 : Get DiTis"]
        out += [f"tip {t} : fetch DiTis  1, {t} DiTi 1000ul Filter LiHa [1,1] (x)" for t, *_ in ASKED]
        cell = lambda w: f"{w[1:]}, {ord(w[0]) - 64}"
        for t, s, _, v in ASKED:
            out += ["  Line    5 : Aspirate", "  > C5,MDT1,,,,8", f"tip {t} : aspirate {v + 9:.2f}ul  {cell(s)} 96 Well DeepWell square [19,1]",
                    f'      {v:.2f}ul "Serum free dispense" DiTi <x> Single']
        out.append("  Line   11 : Dispense")
        for t, _, d, v in ASKED:
            out += [f"tip {t} : dispense {v + 20:.2f}ul  {cell(d)} 96 Well Microplate [29,13]", f'      {v:.2f}ul "Serum free dispense" DiTi <x> Single']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.LOG"
            path.write_text("\n".join([*out, "Script finished."]), encoding="cp1252")
            got = cherry.from_log(path, plan)
            path.write_text("\n".join([*out, "Script finished."]).replace("7, 1 96 Well Deep", "8, 1 96 Well Deep"), encoding="cp1252")
            wrong = cherry.from_log(path, plan)
        self.assertEqual([(r["tip"], r["source"].split()[-1], r["dest"].split()[-1], r["dispensed_ul"]) for r in got["rows"]], ASKED)
        self.assertEqual((got["differences"], got["count"]["Aspirate"], got["count"]["Dispense"], got["count"]["level detection"]), ([], 6, 1, 6))
        self.assertTrue(wrong["differences"])


if __name__ == "__main__":
    unittest.main()
