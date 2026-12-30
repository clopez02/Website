"""Leaving the instrument as you found it.

Cyrus's rule, 2026-12-29, for every agent on every platform: return the
instrument to an initialized state -- no adapters, no tips, devices awaited,
labware back on the deck, in storage or in waste.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "..", "mm4-agent", "tools"))

import endstate
from endstate import (check_end_state, concurrency_notes, gripper_left_holding,
                      runtime_plates_left)
from met import Method, Step

_DEVICE = "2776287b-aaeb-4fcc-9481-c994542e4ade"


def _step(name, **params):
    return Step(command_name=name, command_id="x", device_id=_DEVICE,
                parameters={k: ("System.String, mscorlib", v)
                            for k, v in params.items()})


def _method(*names_or_steps):
    m = Method()
    m.steps = [s if isinstance(s, Step) else _step(s) for s in names_or_steps]
    return m


class TheGripperEndsEmpty(unittest.TestCase):

    def test_a_balanced_method_is_clean(self):
        m = _method(endstate.GET_PLATE, endstate.PUT_PLATE)
        self.assertEqual(gripper_left_holding(m), 0)
        self.assertEqual(check_end_state(m), [])

    def test_a_plate_left_in_the_gripper_is_caught(self):
        m = _method(endstate.GET_PLATE)
        self.assertEqual(gripper_left_holding(m), 1)
        self.assertTrue(any("still holds 1 plate" in p
                            for p in check_end_state(m)))

    def test_putting_down_a_plate_never_picked_up_is_caught(self):
        m = _method(endstate.PUT_PLATE)
        self.assertTrue(any("never picked up" in p for p in check_end_state(m)))

    def test_several_plates_are_counted(self):
        m = _method(endstate.GET_PLATE, endstate.GET_PLATE, endstate.PUT_PLATE)
        self.assertEqual(gripper_left_holding(m), 1)


class RuntimePlatesAreRemoved(unittest.TestCase):
    """A plate added at run time outlives the method unless deleted."""

    def test_adding_and_deleting_is_clean(self):
        m = _method(endstate.NEW_PLATE, endstate.DELETE_PLATE)
        self.assertEqual(runtime_plates_left(m), 0)
        self.assertEqual(check_end_state(m), [])

    def test_adding_and_forgetting_is_caught(self):
        m = _method(endstate.NEW_PLATE)
        self.assertTrue(any("never\nremoved" in p.replace(" ", "\n")
                            for p in check_end_state(m)))

    def test_it_says_why_it_matters(self):
        m = _method(endstate.NEW_PLATE)
        self.assertTrue(any("every run after this" in p
                            for p in check_end_state(m)))


class ConcurrencyIsANoteNotAVerdict(unittest.TestCase):
    """A note means look, not ignore.

    I first made this a note because the methods tripping it were Cyrus's
    production methods and so, I assumed, correct. They were not: he
    confirmed the NGS methods really did have awaiting errors. It stays a
    note because fire-and-forget is *sometimes* deliberate and the method
    alone cannot tell which.
    """

    def _sub(self, wait="False", status=""):
        return _step(endstate.RUN_SUB, Filename="Submethods\\X.met",
                     WaitForExecution=wait, StatusVariable=status)

    def test_an_unawaited_sub_is_never_a_hard_failure(self):
        m = Method()
        m.steps = [self._sub()]
        self.assertEqual(check_end_state(m), [])
        self.assertTrue(concurrency_notes(m))

    def test_a_sub_with_no_status_variable_is_noted(self):
        m = Method()
        m.steps = [self._sub(status="")]
        self.assertTrue(any("no StatusVariable" in n
                            for n in concurrency_notes(m)))

    def test_a_status_variable_nobody_waits_on_is_noted(self):
        m = Method()
        m.steps = [self._sub(status="SubDone")]
        self.assertTrue(any("'SubDone'" in n for n in concurrency_notes(m)))

    def test_waiting_afterwards_clears_the_note(self):
        m = Method()
        m.steps = [self._sub(status="SubDone"),
                   _step("Wait For Variable", _variableName="SubDone")]
        self.assertEqual(concurrency_notes(m), [])

    def test_waiting_BEFORE_the_sub_does_not_count(self):
        m = Method()
        m.steps = [_step("Wait For Variable", _variableName="SubDone"),
                   self._sub(status="SubDone")]
        self.assertTrue(concurrency_notes(m))

    def test_a_sub_that_is_waited_for_inline_is_not_concurrent(self):
        m = Method()
        m.steps = [self._sub(wait="True", status="")]
        self.assertEqual(concurrency_notes(m), [])


class CyrusVacuumConvention(unittest.TestCase):
    """Uniform profile names and an active/idle status per slot."""

    def test_profiles_are_built_not_looked_up(self):
        self.assertEqual(endstate.vacuum_profile("Standard_Vac", 2),
                         "Standard_Vac2")
        self.assertEqual(endstate.vacuum_profile("pulse1min_Vac", 0),
                         "pulse1min_Vac0")

    def test_all_five_slots_of_each_family(self):
        names = {endstate.vacuum_profile(f, s)
                 for f in endstate.VACUUM_PROFILE_FAMILIES
                 for s in range(5)}
        self.assertEqual(len(names), 10)

    def test_a_slot_outside_the_range_is_refused(self):
        for slot in (-1, 5):
            with self.assertRaises(ValueError):
                endstate.vacuum_profile("Standard_Vac", slot)

    def test_an_unknown_family_is_refused(self):
        with self.assertRaises(ValueError):
            endstate.vacuum_profile("Vac", 0)

    def test_the_two_status_values(self):
        self.assertEqual((endstate.ACTIVE, endstate.IDLE), ("active", "idle"))


class AgainstTheRealWorkspace(unittest.TestCase):
    """What the checks are worth is what they say about methods that work."""

    WORKSPACE = r"C:\MethodManager4\Workspaces\LO5042\Methods"

    def test_every_real_method_passes_the_hard_checks(self):
        import glob
        paths = [p for p in glob.glob(self.WORKSPACE + r"\**\*.met",
                                      recursive=True)
                 if not os.path.basename(p).startswith("AGENT")]
        if not paths:
            self.skipTest("the LO5042 workspace is not on this machine")
        for path in paths:
            try:
                m = Method.read(path)
            except Exception:
                continue
            with self.subTest(method=os.path.basename(path)):
                self.assertEqual(check_end_state(m), [])


if __name__ == "__main__":
    unittest.main()
