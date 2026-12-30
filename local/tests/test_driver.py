"""The emitted task 11 driver, checked against Cyrus's template's shape."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "mm4-agent"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "examples"))

import protocol as P          # noqa: E402
import commands as C          # noqa: E402
import task11_driver as D     # noqa: E402
from met import Method        # noqa: E402

FIXTURE = str(ROOT / "examples" / "protocols.txt")


def _template() -> Method:
    m = Method()
    m.properties, m.only_properties, m.worktable_maps = {}, [], []
    return m


def _driver(names=("M1", "M2", "M3", "M4"), concurrent=True) -> Method:
    protocols = P.read(FIXTURE)
    batch = [protocols[n] for n in names]
    return D.build_driver(batch, _template(), tag=" test",
                          concurrent=concurrent)


def _names(method) -> list[str]:
    return [s.command_name for s in method.steps]


class TheDriverIsWellFormed(unittest.TestCase):

    def setUp(self):
        self.m = _driver()

    def test_every_if_is_closed_and_never_closed_twice(self):
        depth = 0
        for name in _names(self.m):
            if name == "If":
                depth += 1
            elif name == "End If":
                depth -= 1
            self.assertGreaterEqual(depth, 0, "an End If with no If")
        self.assertEqual(depth, 0, "an If left open")

    def test_every_loop_is_closed(self):
        depth = 0
        for name in _names(self.m):
            if name == "Begin Loop":
                depth += 1
            elif name == "Loop Until":
                depth -= 1
            self.assertGreaterEqual(depth, 0)
        self.assertEqual(depth, 0)

    def test_else_and_else_if_only_appear_inside_an_if(self):
        depth = 0
        for name in _names(self.m):
            if name == "If":
                depth += 1
            elif name == "End If":
                depth -= 1
            elif name in ("Else", "Else If"):
                self.assertGreater(depth, 0, f"{name} outside an If")

    def test_the_three_loops_are_k_then_c_then_p(self):
        opened = [s.param("VariableName") for s in self.m.steps
                  if s.command_name == "Begin Loop"]
        self.assertEqual(opened, ["k", "c", "p"])

    def test_the_loops_close_innermost_first(self):
        closed = [s.param("VariableName") for s in self.m.steps
                  if s.command_name == "Loop Until"]
        self.assertEqual(closed, ["p", "c", "k"])

    def test_each_loop_counts_against_its_own_bound(self):
        # The counter in VariableName, the bound in ValueVariable. Reversed,
        # the loop still runs and increments the bound instead -- which is
        # what Cyrus's step 51 did.
        bounds = {s.param("VariableName"): s.param("ValueVariable")
                  for s in self.m.steps if s.command_name == "Loop Until"}
        self.assertEqual(bounds, {"p": "Cur_ActiveSlots",
                                  "c": "Cur_CyclesMax", "k": "maxSteps"})

    def test_every_step_has_a_vid(self):
        for s in self.m.steps:
            self.assertTrue(s.param("VID"))


class WhatTheDriverEmits(unittest.TestCase):

    def setUp(self):
        self.m = _driver()
        # A list, not a dict. Cur_Reagents is assigned once per step of
        # the protocol, and a dict would keep only the last -- which is
        # how the first version of this test managed to fail on code that
        # was right.
        self.pairs = [(s.param("AssignToVariable"), s.param("Expression"))
                      for s in self.m.steps
                      if s.command_name == "String Builder"]
        self.assigned = dict(self.pairs)

    def values_for(self, variable):
        return [v for k, v in self.pairs if k == variable]

    def test_max_steps_is_the_longest_protocol(self):
        # Cyrus: "you should be emitting that value as the longest active
        # protocol step count". M4 has five steps.
        self.assertEqual(self.assigned["maxSteps"], "5")

    def test_active_slots_counts_the_plates(self):
        self.assertEqual(self.assigned["Cur_ActiveSlots"], "4")

    def test_max_steps_is_set_before_the_loop_that_reads_it(self):
        names = _names(self.m)
        setter = next(i for i, s in enumerate(self.m.steps)
                      if s.param("AssignToVariable") == "maxSteps")
        self.assertLess(setter, names.index("Begin Loop"))

    def test_every_status_variable_is_initialised(self):
        # Cyrus's init rule: never run stale. A VacStatus left Active by a
        # crashed run would hang the next one on Wait For Variable.
        for slot in range(4):
            self.assertEqual(self.assigned[f"VacStatus{slot}"], "Idle")

    def test_the_first_step_emits_his_own_example(self):
        self.assertIn("01+01+01+05", self.values_for("Cur_Reagents"))

    def test_tips_and_buffer_follow_the_current_reagent(self):
        self.assertEqual(self.assigned["TipSource"], "Tips_#cur_reagent#")
        self.assertEqual(self.assigned["BufferSource"],
                         "Reagent_#cur_reagent#")

    def test_a_list_is_emitted_for_every_step_of_the_longest_protocol(self):
        batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]
        self.assertEqual(self.values_for("Cur_Reagents"),
                         [P.reagents_for(batch, k) for k in range(1, 6)])

    def test_the_emitted_lists_are_in_step_order(self):
        # Out of order they would still all be present, and the method
        # would run the protocol's steps in the wrong sequence.
        batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]
        self.assertEqual(self.values_for("Cur_VacProfs"),
                         [P.vacuum_profiles_for(batch, k)
                          for k in range(1, 6)])


class SittingOutHasTwoReasons(unittest.TestCase):
    """& is not a number, so it cannot be compared to the cycle counter."""

    def setUp(self):
        self.m = _driver()

    def test_the_skip_marker_is_tested_before_the_cycle_count(self):
        tests = [(i, s) for i, s in enumerate(self.m.steps)
                 if s.command_name == "If"
                 and s.param("VariableName") in ("Cur_Cycle", "c")]
        self.assertEqual(tests[0][1].param("VariableName"), "Cur_Cycle")
        self.assertEqual(tests[0][1].param("VariableValue"), P.SKIP)
        self.assertEqual(tests[0][1].param("Operator"), "Matches")

    def test_the_cycle_test_compares_against_this_slots_own_count(self):
        test = next(s for s in self.m.steps if s.command_name == "If"
                    and s.param("VariableName") == "c")
        self.assertEqual(test.param("ValueVariable"), "Cur_Cycle")
        self.assertEqual(test.param("Operator"), ">=")


class WaitingPerSlot(unittest.TestCase):

    def setUp(self):
        self.m = _driver()
        self.waits = [s for s in self.m.steps
                      if s.command_name == "Wait For Variable"]

    def test_one_wait_for_each_slot(self):
        self.assertEqual([w.param("_variableName") for w in self.waits],
                         [f"VacStatus{i}" for i in range(4)])

    def test_each_waits_for_idle(self):
        for w in self.waits:
            self.assertEqual(w.param("_compareWith"), "Idle")

    def test_the_wait_errors_on_timeout_rather_than_carrying_on(self):
        # Carrying on would pipette into a plate still under vacuum.
        for w in self.waits:
            self.assertEqual(w.param("_errorOnTimeout"), "True")

    def test_the_wait_comes_before_the_sub_that_sets_it_active(self):
        names = _names(self.m)
        self.assertLess(names.index("Wait For Variable"),
                        names.index("Run Sub"))


class CallingTheVacuumSub(unittest.TestCase):

    def test_the_name_is_built_at_run_time(self):
        m = _driver()
        sub = next(s for s in m.steps if s.command_name == "Run Sub")
        self.assertEqual(sub.param("FilenameVariable"), "Cur_VacProfPath")
        self.assertEqual(sub.param("Filename"), "")

    def test_the_built_path_appends_the_slot_to_the_profile(self):
        m = _driver()
        path = next(s.param("Expression") for s in m.steps
                    if s.param("AssignToVariable") == "Cur_VacProfPath")
        self.assertIn("#Cur_VacProf##p#", path)

    def test_concurrent_means_not_waiting(self):
        sub = next(s for s in _driver().steps if s.command_name == "Run Sub")
        self.assertEqual(sub.param("WaitForExecution"), "False")

    def test_serial_is_available_as_a_control(self):
        sub = next(s for s in _driver(concurrent=False).steps
                   if s.command_name == "Run Sub")
        self.assertEqual(sub.param("WaitForExecution"), "True")

    def test_run_sub_refuses_both_a_name_and_a_variable(self):
        with self.assertRaises(ValueError):
            C.run_sub(filename="a.met", filename_variable="V")
        with self.assertRaises(ValueError):
            C.run_sub()


class TheVacuumSubmethods(unittest.TestCase):
    """Cyrus: each sub starts Active and completing returns Idle."""

    def setUp(self):
        _, self.sub = D.build_submethod("Standard_Vac", 2, _template(), "")

    def test_it_goes_active_first_and_idle_last(self):
        assigns = [(s.param("AssignToVariable"), s.param("Expression"))
                   for s in self.sub.steps
                   if s.command_name == "String Builder"]
        self.assertEqual(assigns[0], ("VacStatus2", "Active"))
        self.assertEqual(assigns[-1], ("VacStatus2", "Idle"))

    def test_idle_is_the_last_step_of_all(self):
        # If anything followed it, a failure there would leave the slot
        # Idle while work was still outstanding.
        self.assertEqual(self.sub.steps[-1].param("Expression"), "Idle")

    def test_each_slot_writes_only_its_own_status(self):
        for slot in range(4):
            _, sub = D.build_submethod("Pulse_Vac", slot, _template(), "")
            written = {s.param("AssignToVariable") for s in sub.steps
                       if s.command_name == "String Builder"}
            self.assertEqual(written, {f"VacStatus{slot}"})

    def test_the_sub_is_named_for_its_profile_and_slot(self):
        name, _ = D.build_submethod("Pulse_Vac", 3, _template(), "")
        self.assertEqual(name, "AGENT Pulse_Vac3.met")


if __name__ == "__main__":
    unittest.main()
