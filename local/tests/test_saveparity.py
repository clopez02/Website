"""Does the save-parity classifier fail on the thing it exists to catch?

A classifier that calls everything harmless is worse than no check at
all, because check 5 then looks done. Each test here is one kind of
difference MM4's save could produce, and the question is only whether
it lands in "notes" or in "CHANGED".
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "mm4-agent"
sys.path.insert(0, str(ROOT / "tools"))

import commands as C          # noqa: E402
from met import Method        # noqa: E402
from saveparity import classify  # noqa: E402


def _method(*steps) -> Method:
    m = Method()
    m.properties, m.only_properties, m.worktable_maps = {}, [], []
    m.steps = list(steps)
    return m


def _pair():
    """Two methods that mean the same thing."""
    return (_method(C.comment("build abcd1234"), C.begin_loop("s"),
                    C.loop_until("s", "Cur_Pass")),
            _method(C.comment("build abcd1234"), C.begin_loop("s"),
                    C.loop_until("s", "Cur_Pass")))


class WhatMM4DoesEveryTime(unittest.TestCase):

    def test_an_identical_pair_has_nothing_to_report(self):
        real, notes = classify(*_pair())
        self.assertEqual(real, [])
        self.assertEqual(notes, [])

    def test_a_dropped_false_is_harmless(self):
        ours, theirs = _pair()
        del theirs.steps[2].parameters["UseValueVariable"]  # was "True"...
        ours.steps[2].parameters["UseValueVariable"] = (C.BOOL, "False")
        del theirs.steps[2].parameters["ValueVariable"]
        ours.steps[2].parameters["ValueVariable"] = (C.STR, "")
        real, notes = classify(ours, theirs)
        self.assertEqual(real, [])
        self.assertEqual(len(notes), 2)

    def test_a_dropped_zero_is_harmless(self):
        ours, theirs = _pair()
        ours.steps[1].parameters["Extra"] = (C.INT, "0")
        real, notes = classify(ours, theirs)
        self.assertEqual(real, [])

    def test_a_parameter_mm4_added_is_a_note(self):
        ours, theirs = _pair()
        theirs.steps[0].parameters["tipLoadForceString"] = (C.STR, "75")
        real, notes = classify(ours, theirs)
        self.assertEqual(real, [])
        self.assertIn("MM4 added '75'", notes[0])


class WhatMustFail(unittest.TestCase):

    def test_a_changed_value_matters(self):
        ours, theirs = _pair()
        theirs.steps[2].parameters["ValueVariable"] = (C.STR, "Cur_Cycle")
        real, _ = classify(ours, theirs)
        self.assertEqual(len(real), 1)
        self.assertIn("'Cur_Pass' became 'Cur_Cycle'", real[0])

    def test_a_dropped_value_that_is_not_a_default_matters(self):
        # The dangerous case: MM4 leaving out something we meant.
        ours, theirs = _pair()
        del theirs.steps[2].parameters["ValueVariable"]
        real, _ = classify(ours, theirs)
        self.assertEqual(len(real), 1)
        self.assertIn("which is not a default", real[0])

    def test_a_missing_step_matters(self):
        ours, theirs = _pair()
        del theirs.steps[1]
        real, _ = classify(ours, theirs)
        self.assertIn("3 steps against 2", real[0])

    def test_a_reordered_step_matters(self):
        ours, theirs = _pair()
        theirs.steps[1], theirs.steps[2] = theirs.steps[2], theirs.steps[1]
        real, _ = classify(ours, theirs)
        self.assertTrue(real)

    def test_a_changed_declared_type_matters(self):
        # MM4 reads the declared .NET type and does not infer it, so a
        # Boolean that became a String is a step that misbehaves.
        ours, theirs = _pair()
        name, value = "UseValueVariable", theirs.steps[2].parameters[
            "UseValueVariable"][1]
        theirs.steps[2].parameters[name] = (C.STR, value)
        real, _ = classify(ours, theirs)
        self.assertIn("declared", real[0])

    def test_a_changed_property_matters(self):
        ours, theirs = _pair()
        ours.properties["UserPermission"] = True
        theirs.properties["UserPermission"] = False
        real, _ = classify(ours, theirs)
        self.assertIn("UserPermission", real[0])

    def test_the_vid_is_not_a_difference(self):
        # Regenerated on every build; comparing them would make every
        # pair differ at every step.
        ours, theirs = _pair()
        for s in theirs.steps:
            s.parameters["VID"] = (C.STR, "something-else")
        real, notes = classify(ours, theirs)
        self.assertEqual(real, [])
        self.assertEqual(notes, [])
