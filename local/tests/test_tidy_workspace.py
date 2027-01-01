"""What counts as a one-off copy, and what must never be moved."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "mm4-agent"
sys.path.insert(0, str(ROOT / "tools"))

import tidy_workspace as T  # noqa: E402


class WhatIsAOneOff(unittest.TestCase):

    def test_a_tagged_driver_is(self):
        for stem in ("AGENT Task11 Driver r13b", "AGENT Task11 Driver mask2",
                     "AGENT Task11 Driver resave", "AGENT Standard_Vac0 p2a",
                     "AGENT Read1 r13ser", "AGENT Tips Waste 4a10"):
            self.assertTrue(T.is_stray(stem), stem)

    def test_a_probe_is(self):
        self.assertTrue(T.is_stray("AGENT Probe MovePlate"))
        self.assertTrue(T.is_stray("AGENT Probe ReadPhase"))

    def test_the_method_itself_is_not(self):
        for stem in ("AGENT Task11 Driver", "AGENT Task11 Slots",
                     "AGENT Standard_Vac0", "AGENT Read0", "AGENT Tidy"):
            self.assertFalse(T.is_stray(stem), stem)

    def test_a_training_task_is_never_a_one_off(self):
        # One method per task is the record of that task, tag or not.
        for stem in ("AGENT Task1 Settled", "AGENT Task1 MM4 saved",
                     "AGENT Task3 One Column v2", "AGENT Task9c Partial v2",
                     "AGENT Task7 Parent", "AGENT Reagent Drain user"):
            self.assertFalse(T.is_stray(stem), stem)


class TidyingMoves(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "Submethods").mkdir()
        for n in ("AGENT Task11 Driver.met", "AGENT Task11 Driver.stamp",
                  "AGENT Task11 Driver r13b.met", "AGENT Task11 Driver r13b.stamp",
                  "AGENT Probe MovePlate.met", "AGENT Task4 Twelve Columns.met",
                  "NGS Multiple Column Types_GN.met"):
            (self.tmp / n).write_text("x", encoding="utf-8")
        for n in ("AGENT Read0.met", "AGENT Read0 r13b.met"):
            (self.tmp / "Submethods" / n).write_text("x", encoding="utf-8")

    def test_it_moves_the_copies_and_nothing_else(self):
        T.tidy(self.tmp, move=True, when="2026-12-31")
        left = sorted(f.name for f in self.tmp.iterdir() if f.is_file())
        self.assertEqual(left, ["AGENT Task11 Driver.met",
                                "AGENT Task11 Driver.stamp",
                                "AGENT Task4 Twelve Columns.met",
                                "NGS Multiple Column Types_GN.met"])
        self.assertEqual([f.name for f in (self.tmp / "Submethods").iterdir()],
                         ["AGENT Read0.met"])

    def test_nothing_is_deleted(self):
        before = sum(1 for _ in self.tmp.rglob("*.met"))
        T.tidy(self.tmp, move=True, when="2026-12-31")
        self.assertEqual(sum(1 for _ in self.tmp.rglob("*.met")), before)

    def test_the_stamp_goes_with_its_method(self):
        T.tidy(self.tmp, move=True, when="2026-12-31")
        archive = self.tmp / "Checkpoints" / "2026-12-31-training-variants"
        self.assertTrue((archive / "AGENT Task11 Driver r13b.stamp").exists())
        self.assertTrue((archive / "README.md").exists())

    def test_without_move_it_only_reports(self):
        found = T.tidy(self.tmp, move=False)
        self.assertEqual(len(found), 4)
        self.assertTrue((self.tmp / "AGENT Probe MovePlate.met").exists())
