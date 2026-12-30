"""The emitted task 11 driver, checked against Cyrus's template's shape."""
import os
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


class TheScriptEmitsTheLists(unittest.TestCase):
    """Cyrus: parse in MM4, emit from C#, because it is easier to debug.

    So the driver no longer carries the lists. It tells the script where
    the protocols are and which slots to read, and calls it. What the
    script emits is covered by the protocol tests, which test the same
    logic in Python; what is tested here is that the method sets the
    script up correctly and in the right order.
    """

    def setUp(self):
        self.m = _driver()
        self.pairs = [(s.param("AssignToVariable"), s.param("Expression"))
                      for s in self.m.steps
                      if s.command_name == "String Builder"]
        self.assigned = dict(self.pairs)
        self.names = _names(self.m)

    def test_the_script_is_told_where_the_protocols_are(self):
        self.assertTrue(self.assigned["Cur_ProtocolFile"].endswith(".txt"))

    def test_the_script_is_told_which_slots_to_read(self):
        self.assertEqual(self.assigned["Cur_ProtocolNames"], "M1+M2+M3+M4")

    def test_an_empty_slot_is_named_with_the_skip_marker(self):
        protocols = P.read(FIXTURE)
        m = D.build_driver([protocols["M1"], None, protocols["M3"], None],
                           _template(), tag="", names=("M1", P.SKIP,
                                                       "M3", P.SKIP))
        names = next(s.param("Expression") for s in m.steps
                     if s.param("AssignToVariable") == "Cur_ProtocolNames")
        self.assertEqual(names, "M1+&+M3+&")

    def test_init_runs_before_the_step_loop(self):
        # Init writes maxSteps, Cur_ActiveSlots and every VacStatus. If
        # the loop started first it would read whatever a previous run
        # left -- the stale-variable problem Cyrus wanted an init for.
        modes = [v for k, v in self.pairs if k == "Cur_ProtocolMode"]
        self.assertEqual(modes[0], "init")
        init_at = next(i for i, s in enumerate(self.m.steps)
                       if s.param("Expression") == "init")
        self.assertLess(init_at, self.names.index("Begin Loop"))

    def test_the_script_is_called_once_for_init_and_once_per_step(self):
        self.assertEqual(self.names.count("Run Script"), 2)

    def test_the_step_call_is_inside_loop_k_and_outside_loop_c(self):
        # Outside k it would emit one step's lists for the whole run;
        # inside c it would re-emit them on every cycle for no reason.
        opens = [i for i, n in enumerate(self.names) if n == "Begin Loop"]
        call = [i for i, n in enumerate(self.names)
                if n == "Run Script"][-1]
        self.assertGreater(call, opens[0], "the step call is outside loop k")
        self.assertLess(call, opens[1], "the step call is inside loop c")

    def test_the_mode_is_set_before_each_call(self):
        for i, name in enumerate(self.names):
            if name == "Run Script":
                before = self.m.steps[i - 1]
                self.assertEqual(before.param("AssignToVariable"),
                                 "Cur_ProtocolMode")

    def test_tips_and_buffer_follow_the_current_reagent(self):
        self.assertEqual(self.assigned["TipSource"], "Tips_#cur_reagent#")
        self.assertEqual(self.assigned["BufferSource"],
                         "Reagent_#cur_reagent#")

    def test_the_lists_are_parsed_in_mm4_not_built_there(self):
        parsed = {s.param("ListVariable") for s in self.m.steps
                  if s.command_name == "ListParser"}
        self.assertEqual(parsed, {"Cur_Reagents", "Cur_VacProfs",
                                  "Cur_Cycles"})
        # And none of them is assigned by the method itself.
        for name in parsed:
            self.assertNotIn(name, self.assigned)


class TheScriptAgreesWithThePython(unittest.TestCase):
    """Two implementations of one rule drift apart silently.

    The C# cannot be run from here, so this checks the constants it was
    written with still match the Python's. It is a weak test and it is
    worth having: if SEPARATOR or SKIP changed on one side only, every
    emitted list would be wrong and nothing else here would notice.
    """

    def setUp(self):
        self.source = (ROOT / "scripts" / "AGENT_Protocol.cs").read_text()

    def test_the_separator_matches(self):
        self.assertIn(f'const string SEP = "{P.SEPARATOR}"', self.source)

    def test_the_skip_marker_matches(self):
        self.assertIn(f'const string SKIP = "{P.SKIP}"', self.source)

    def test_the_slot_count_matches(self):
        self.assertIn(f"const int SLOTS = {P.SLOTS}", self.source)

    def test_the_script_keeps_the_reagent_a_string(self):
        # int.Parse on the reagent would turn "01" into Reagent_1.
        self.assertIn("Reagent = f[0]", self.source)

    def test_the_script_leaves_absent_slots_out_of_the_maximum(self):
        self.assertIn("Where(s => s != null)", self.source)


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


class EverySubmethodNamedMustExist(unittest.TestCase):
    """The check that was missing on 2026-12-30.

    A generated vacuum submethod called `AGENT Vac Wait.met`, a file
    nothing had ever written. The method loaded, started, ran its first
    two steps and failed at the third -- which surfaced as an error in
    the *driver's* loop and looked like a concurrency fault. One
    existence test would have caught it before the run.
    """

    def setUp(self):
        import methodcheck
        self.check = methodcheck.missing_submethods

    def _method(self, step):
        m = Method()
        m.steps = [step]
        return m

    def test_a_name_that_does_not_exist_is_reported(self):
        problems = self.check(self._method(
            C.run_sub(filename=r"C:\nowhere\AGENT Vac Wait.met")))
        self.assertEqual(len(problems), 1)
        self.assertIn("Vac Wait", problems[0])

    def test_a_name_built_at_run_time_is_not_reported(self):
        # Cur_VacProfPath is only knowable while running. Flagging it
        # would make the check cry wolf on the one call that matters.
        self.assertEqual(self.check(self._method(
            C.run_sub(filename_variable="Cur_VacProfPath"))), [])

    def test_a_method_with_no_subs_is_clean(self):
        self.assertEqual(self.check(self._method(C.comment("hi"))), [])

    def test_the_generated_submethods_pass(self):
        for vacuum in ("Standard_Vac", "Pulse_Vac"):
            for slot in range(4):
                _, sub = D.build_submethod(vacuum, slot, _template(), "")
                with self.subTest(sub=f"{vacuum}{slot}"):
                    self.assertEqual(self.check(sub), [])

    def test_the_submethod_waits_rather_than_calling_another_sub(self):
        # The fix: the vacuum is a Wait, not a nested submethod. A sub
        # calling a sub was an invention of mine with nothing behind it.
        _, sub = D.build_submethod("Standard_Vac", 0, _template(), "")
        self.assertNotIn("Run Sub", [s.command_name for s in sub.steps])
        waits = [s for s in sub.steps if s.command_name == "Wait"]
        self.assertEqual(len(waits), 1)
        self.assertEqual(float(waits[0].param("Duration")),
                         P.seconds_for("Standard_Vac", simulated=True))

    def test_the_wait_sits_between_active_and_idle(self):
        _, sub = D.build_submethod("Pulse_Vac", 1, _template(), "")
        names = [s.command_name for s in sub.steps]
        active = next(i for i, s in enumerate(sub.steps)
                      if s.param("Expression") == "Active")
        idle = next(i for i, s in enumerate(sub.steps)
                    if s.param("Expression") == "Idle")
        self.assertLess(active, names.index("Wait"))
        self.assertLess(names.index("Wait"), idle)


class EveryOpenerNeedsItsCloser(unittest.TestCase):
    """Cyrus, 2026-12-30: every If needs an End If, every loop a Loop Until.

    And the part that matters for debugging: *"a missing loop until could
    just mean a missing end if -- doesn't exactly differentiate 100% of
    the time"*. MM4 blames the step it choked on, which is downstream of
    the one that is wrong, so the check names the opener.
    """

    def setUp(self):
        import methodcheck
        self.check = methodcheck.unbalanced

    def _method(self, *steps):
        m = Method()
        m.steps = list(steps)
        return m

    def test_the_generated_driver_balances(self):
        self.assertEqual(self.check(_driver()), [])

    def test_an_unclosed_if_is_named_by_its_own_step(self):
        problems = self.check(self._method(
            C.if_("p", "0"), C.begin_loop("c"), C.loop_until("c", "n")))
        self.assertEqual(len(problems), 1)
        self.assertIn("step 0", problems[0])

    def test_an_unclosed_if_warns_that_mm4_will_blame_the_loop(self):
        # Without this the reader chases the Loop Until, which is fine.
        problems = self.check(self._method(C.if_("p", "0")))
        self.assertIn("Loop Until", problems[0])

    def test_an_unclosed_loop_is_reported(self):
        problems = self.check(self._method(C.begin_loop("c")))
        self.assertEqual(len(problems), 1)
        self.assertIn("Loop Until", problems[0])

    def test_a_closer_with_nothing_open_is_reported(self):
        self.assertIn("no If open", self.check(self._method(C.end_if()))[0])

    def test_an_else_outside_an_if_is_reported(self):
        self.assertIn("outside any If",
                      self.check(self._method(C.else_()))[0])

    def test_ifs_and_loops_are_counted_separately(self):
        # An If closed by a Loop Until must not look balanced.
        problems = self.check(self._method(C.if_("p", "0"),
                                           C.loop_until("c", "n")))
        self.assertEqual(len(problems), 2)

    def test_nesting_is_followed_not_just_counted(self):
        # Equal numbers of openers and closers in the wrong order.
        problems = self.check(self._method(
            C.end_if(), C.if_("p", "0")))
        self.assertEqual(len(problems), 2)

    def test_cyrus_own_template_balances(self):
        path = (r"C:\MethodManager4\Workspaces\LO5042\Methods"
                r"\Train_Agent_Concurrent_Await.met")
        if os.path.exists(path):
            self.assertEqual(self.check(Method.read(path)), [])
