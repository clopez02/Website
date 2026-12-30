"""Tips, after Cyrus corrected what tasks 1-9 did.

Every practice method up to task 9 used ``Set Tip Type(Teach96_DDX)`` and
never picked up a tip at all. These tests pin the real pattern so it cannot
quietly come back.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "..", "mm4-agent", "tools"))

import tipfix
from met import Method, Step
from tipfix import (buffer_box, check_tips, clear_tips_step, disposable_box,
                    eject_tips_step, load_tips_step)

_PIPETTE_ID = "aaaaaaaa-0000-0000-0000-000000000001"
_DEVICE = "2776287b-aaeb-4fcc-9481-c994542e4ade"


def _pipetting_step(name="Aspirate(VVP96)"):
    return Step(command_name=name, command_id=_PIPETTE_ID, device_id=_DEVICE,
                parameters={})


def _method(steps):
    m = Method()
    m.steps = list(steps)
    return m


class TheRealTipPattern(unittest.TestCase):
    """clear, load, pipette, eject -- in that order."""

    def test_a_good_method_has_no_problems(self):
        m = _method([clear_tips_step(), load_tips_step(plate="TipsBuff_01"),
                     _pipetting_step(), eject_tips_step(plate="TipsBuff_01")])
        self.assertEqual(check_tips(m), [])

    def test_pipetting_without_loading_tips_is_caught(self):
        m = _method([_pipetting_step()])
        self.assertTrue(any("no Load Tips" in p for p in check_tips(m)))

    def test_it_says_so_only_once(self):
        m = _method([_pipetting_step(), _pipetting_step("Dispense(VVP96)")])
        self.assertEqual(sum("no Load Tips" in p for p in check_tips(m)), 1)

    def test_loading_and_never_ejecting_is_caught(self):
        # Why it matters: the simulated head KEEPS its tips between runs, so
        # the next run fails with "can not have an existing tip type".
        m = _method([load_tips_step(plate="TipsBuff_01"), _pipetting_step()])
        self.assertIn("tips are loaded and never ejected", check_tips(m))

    def test_the_lab_motion_profiles(self):
        self.assertEqual(load_tips_step(plate="T").param("motionProfileName"),
                         "Tip Load")
        self.assertEqual(eject_tips_step(plate="T").param("motionProfileName"),
                         "Tip Eject")

    def test_another_load_profile_is_caught(self):
        step = load_tips_step(plate="TipsBuff_01")
        step.parameters["motionProfileName"] = (
            "System.String, mscorlib", "Fast Speed")
        m = _method([step, _pipetting_step(), eject_tips_step(plate="T")])
        self.assertTrue(any("'Fast Speed'" in p for p in check_tips(m)))

    def test_a_tip_box_is_required(self):
        for build in (load_tips_step, eject_tips_step):
            with self.assertRaises(ValueError):
                build()


class SetTipTypeIsForClearing(unittest.TestCase):
    """Not for picking tips up, which is what tasks 1-9 had wrong."""

    def test_clearing_uses_none(self):
        self.assertEqual(clear_tips_step().param("tipTypeName"), "None")

    def test_setting_a_real_tip_type_is_caught(self):
        step = clear_tips_step()
        step.parameters["tipTypeName"] = (
            "System.String, mscorlib", "Teach96_DDX")
        m = _method([step, load_tips_step(plate="T"), _pipetting_step(),
                     eject_tips_step(plate="T")])
        self.assertTrue(any("use Load Tips" in p for p in check_tips(m)))

    def test_clearing_does_not_count_as_loading(self):
        m = _method([clear_tips_step(), _pipetting_step()])
        self.assertTrue(any("no Load Tips" in p for p in check_tips(m)))


class TipBoxNames(unittest.TestCase):
    """Cyrus's conventions: buffer tips by reagent, sample tips by counter."""

    def test_disposable_boxes_count_from_one(self):
        self.assertEqual(disposable_box(1), "TipsDisp_1")
        self.assertEqual(disposable_box(12), "TipsDisp_12")

    def test_a_counter_below_one_is_refused(self):
        with self.assertRaises(ValueError):
            disposable_box(0)

    def test_buffer_boxes_are_two_digit(self):
        self.assertEqual(buffer_box("EtOH", 1), "TipsBuff_01")

    def test_every_disposable_box_differs(self):
        # The whole point of the counter: never load a contaminated tip twice.
        names = [disposable_box(t) for t in range(1, 25)]
        self.assertEqual(len(set(names)), 24)


class WasteAtLoc36(unittest.TestCase):
    """Cyrus set Loc_36 aside for disposable tips on 2026-12-29."""

    def test_the_location_and_labware_are_recorded(self):
        self.assertEqual(tipfix.WASTE_LOCATION, "Loc_36")
        self.assertEqual(tipfix.WASTE_LABWARE[0], "Waste")

    def test_teach_labware_is_known_to_be_off_limits(self):
        self.assertIn("Teach96_DDX", tipfix.TEACH_LABWARE)


if __name__ == "__main__":
    unittest.main()
