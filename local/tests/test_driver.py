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


CSHARP_FOR_DRIVER = os.path.join(
    os.path.dirname(__file__), "..", "..", "mm4-agent", "scripts",
    "AGENT_Protocol.cs")


def _driver(names=("M1", "M2", "M3", "M4"), concurrent=True,
            read=False) -> Method:
    """The driver. ``read=False`` by default, so the tests in this file
    keep describing the protocol phase and nothing else.

    Task 13's read phase is a sibling of the protocol nest, not part of
    it: its own loop, its own waits, its own script calls. Folding it
    into assertions about "the loops" or "the waits" here would make
    both halves harder to read and would leave neither properly
    described. test_reader.py covers the read phase, and
    `TheReadPhaseIsASibling` below covers the join between them.
    """
    protocols = P.read(FIXTURE)
    batch = [protocols[n] for n in names]
    return D.build_driver(batch, _template(), tag=" test",
                          concurrent=concurrent, read=read)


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

    def test_the_five_loops_are_k_then_pm_then_c_then_p_then_s(self):
        opened = [s.param("VariableName") for s in self.m.steps
                  if s.command_name == "Begin Loop"]
        self.assertEqual(opened, ["k", "pm", "c", "p", "s"])

    def test_the_loops_close_innermost_first(self):
        closed = [s.param("VariableName") for s in self.m.steps
                  if s.command_name == "Loop Until"]
        self.assertEqual(closed, ["s", "p", "c", "pm", "k"])

    def test_each_loop_counts_against_its_own_bound(self):
        # The counter in VariableName, the bound in ValueVariable. Reversed,
        # the loop still runs and increments the bound instead -- which is
        # what Cyrus's step 51 did.
        bounds = {s.param("VariableName"): s.param("ValueVariable")
                  for s in self.m.steps if s.command_name == "Loop Until"}
        self.assertEqual(bounds, {"s": "Cur_Pass", "p": "Cur_SlotCount",
                                  "c": "Cur_CyclesMax", "pm": "PrioRange",
                                  "k": "maxSteps"})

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

    def test_the_script_is_called_for_each_of_its_two_modes(self):
        # init (once), step (per k), vi (per slot, once the volume is
        # parsed out). Three distinct modes, each with its own call.
        # Two now. The "prio" mode went when the mask took over the
        # choosing, and the "vi" mode went when the VIs became lists
        # like everything else -- which also took one script call per
        # slot per cycle out of the run.
        self.assertEqual(self.names.count("Run Script"), 2)
        modes = [v for k, v in self.pairs if k == "Cur_ProtocolMode"]
        self.assertEqual(modes, ["init", "step"])

    def test_the_step_call_is_inside_loop_k_and_outside_loop_c(self):
        # Outside k it would emit one step's lists for the whole run;
        # inside c it would re-emit them on every cycle for no reason.
        def loop(counter):
            return next(i for i, s in enumerate(self.m.steps)
                        if s.command_name == "Begin Loop"
                        and s.param("VariableName") == counter)
        call = next(i for i, s in enumerate(self.m.steps)
                    if s.command_name == "Run Script"
                    and self.m.steps[i - 1].param("Expression") == "step")
        self.assertGreater(call, loop("k"), "the step call is outside loop k")
        self.assertLess(call, loop("c"), "the step call is inside loop c")



    def test_the_mode_is_set_before_each_call(self):
        for i, name in enumerate(self.names):
            if name == "Run Script":
                before = self.m.steps[i - 1]
                self.assertEqual(before.param("AssignToVariable"),
                                 "Cur_ProtocolMode")

    def test_tips_and_buffer_follow_the_current_reagent(self):
        # The deck's real names. Cyrus wrote Reagent_/Tips_ in the
        # schema and Buffer_/TipsBuff_ in his template; the deck has
        # Buffer_01..12 and TipsBuff_01..12 and no Reagent_ anything.
        self.assertEqual(self.assigned["TipSource"],
                         "TipsBuff_#Cur_Reagent#")
        self.assertEqual(self.assigned["BufferSource"],
                         "Buffer_#Cur_Reagent#")

    def test_the_protocol_lists_are_parsed_in_mm4_not_built_there(self):
        parsed = {s.param("ListVariable") for s in self.m.steps
                  if s.command_name == "ListParser"}
        from_script = {"Cur_Reagents", "Cur_VacProfs", "Cur_Cycles",
                       "Cur_Volumes"}
        self.assertTrue(from_script <= parsed, parsed)
        # None of the script's lists is assigned by the method itself.
        for name in from_script:
            self.assertNotIn(name, self.assigned)

    def test_the_deck_lists_are_the_methods_own(self):
        # LocsRPC and DestPlates describe the deck, not the protocol,
        # so they are written by the method and parsed like the rest.
        for name in ("LocsRPC", "DestPlates"):
            self.assertIn(name, self.assigned)

    def test_a_dispense_goes_to_a_plate_not_a_location(self):
        # A Dispense given Loc_26 fails with "can not locate a top-most
        # plate", naming the location as though it were a missing plate.
        disp = next(s for s in self.m.steps
                    if s.command_name == "Dispense(VVP96)")
        self.assertEqual(disp.param("plateVariable"), "Cur_DestPlate")
        self.assertEqual(self.assigned["DestPlates"],
                         "RPC_01+RPC_02+RPC_03+RPC_04")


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
        self.assertIn("Reagent = reagent,", self.source)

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

    def test_one_wait_for_each_slot_in_the_loop_and_again_at_the_end(self):
        # Four inside the branch, one per slot; four more before the
        # pump stops, because every slot must be Idle by then.
        names = [w.param("_variableName") for w in self.waits]
        self.assertEqual(names, [f"VacStatus{i}" for i in range(4)] * 2)

    def test_the_final_waits_are_not_behind_a_branch(self):
        # Inside the loop the If chain picks the one slot whose turn it
        # is. At the end all four must be waited on, so a branch there
        # would leave three slots running and stop the pump under them.
        first_wait = next(i for i, s in enumerate(self.m.steps)
                          if s.command_name == "Wait For Variable"
                          and i > max(j for j, t in enumerate(self.m.steps)
                                      if t.command_name == "Loop Until"))
        window = self.m.steps[first_wait:first_wait + 4]
        self.assertEqual([s.command_name for s in window],
                         ["Wait For Variable"] * 4)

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
        status = [a for a in assigns if a[0].startswith("VacStatus")]
        self.assertEqual(status[0], ("VacStatus2", "Active"))
        self.assertEqual(status[-1], ("VacStatus2", "Idle"))

    def test_it_names_its_own_station_one_based(self):
        # Slot 2 drives VacStation3. An off-by-one here is a method that
        # runs perfectly and vacuums somebody else's plate.
        self.assertEqual(
            next(s.param("Expression") for s in self.sub.steps
                 if s.param("AssignToVariable") == "VacName"),
            "VacStation3")

    def test_the_pump_goes_on_before_the_station(self):
        # A station opened onto a pump that is not running is not a
        # vacuum, and nothing would report it.
        outs = [s for s in self.sub.steps if s.command_name == "Set Output"]
        self.assertEqual(outs[0].param("outputName"), "VacPump")
        self.assertEqual(outs[1].param("outputNameVariable"), "VacName")

    def test_the_sub_never_turns_the_pump_off(self):
        # Another slot may still be vacuuming -- that is the point of
        # the design -- and stopping the pump under it would end its
        # vacuum silently, station still open, status still Active.
        off = [s for s in self.sub.steps if s.command_name == "Set Output"
               and s.param("stateActive") == "False"]
        self.assertEqual([s.param("outputNameVariable") for s in off],
                         ["VacName"])

    def test_the_station_closes_before_the_status_goes_idle(self):
        names = [s.command_name for s in self.sub.steps]
        idle = next(i for i, s in enumerate(self.sub.steps)
                    if s.param("Expression") == "Idle")
        closed = max(i for i, s in enumerate(self.sub.steps)
                     if s.command_name == "Set Output")
        self.assertLess(closed, idle)

    def test_idle_is_the_last_step_of_all(self):
        # If anything followed it, a failure there would leave the slot
        # Idle while work was still outstanding.
        self.assertEqual(self.sub.steps[-1].param("Expression"), "Idle")

    def test_each_slot_writes_only_its_own_status(self):
        for slot in range(4):
            _, sub = D.build_submethod("Pulse_Vac", slot, _template(), "")
            written = {s.param("AssignToVariable") for s in sub.steps
                       if s.command_name == "String Builder"
                       and s.param("AssignToVariable").startswith("VacStatus")}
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


class ThePrioritySweep(unittest.TestCase):
    """Task 13, as Cyrus set it: the slots are parallelised by step, so
    k is the parent and priority sits inside it and outside cycles."""

    def setUp(self):
        self.m = _driver()
        self.names = [s.command_name for s in self.m.steps]

    def _at(self, name, **params):
        return next(i for i, s in enumerate(self.m.steps)
                    if s.command_name == name
                    and all(s.param(k) == v for k, v in params.items()))

    def test_the_step_loop_is_the_parent(self):
        # The first attempt had the sweep outermost, which made k count
        # the steps at the current priority rather than the steps of
        # the protocol. Cyrus: "since we are parallelising by step,
        # that should be our parent" -- otherwise the slots drift out
        # of step with each other.
        self.assertLess(self._at("Begin Loop", VariableName="k"),
                        self._at("Begin Loop", VariableName="pm"))

    def test_priority_is_outside_the_cycles_loop(self):
        # So that every cycle of a priority finishes before the next
        # priority starts.
        self.assertLess(self._at("Begin Loop", VariableName="pm"),
                        self._at("Begin Loop", VariableName="c"))

    def test_k_counts_the_protocols_own_steps(self):
        self.assertEqual(
            self.m.steps[self._at("Loop Until", VariableName="k")]
            .param("ValueVariable"), "maxSteps")

    def test_the_mask_starts_at_the_top_and_is_decremented(self):
        # The mask descends while the loop counter ascends, because
        # MM4 accepts a StepSize of -1 and does not honour it.
        self.assertEqual(
            self.m.steps[self._at("Expression",
                                  AssignToVariable="Cur_PriorityMask")]
            .param("Expression"), "#PrioMax#")
        dec = [s for s in self.m.steps if s.command_name == "Expression"
               and s.param("AssignToVariable") == "Cur_PriorityMask"]
        self.assertEqual(dec[-1].param("Expression"), "#Cur_PriorityMask#-1")

    def test_the_mask_is_set_once_per_step_not_once_per_run(self):
        # Set outside k and it would keep descending across steps, so
        # every step after the first would find no slot at its mask.
        self.assertGreater(self._at("Expression",
                                    Expression="#PrioMax#"),
                           self._at("Begin Loop", VariableName="k"))

    def test_every_path_reaches_the_decrement(self):
        # The one way this stalls: a jump that leaves the priority loop
        # without decrementing. The Continue label is inside the slot
        # body, so the jump lands before Loop Until p and the two loops
        # close normally before the decrement is reached.
        jump = self._at("Go To Label")
        label = self._at("Label")
        p_end = self._at("Loop Until", VariableName="p")
        c_end = self._at("Loop Until", VariableName="c")
        dec = max(i for i, s in enumerate(self.m.steps)
                  if s.command_name == "Expression"
                  and s.param("AssignToVariable") == "Cur_PriorityMask")
        self.assertLess(jump, label, "the jump must go forwards")
        self.assertLess(label, p_end, "the label is the slot loop's Continue")
        self.assertLess(p_end, c_end)
        self.assertLess(c_end, dec, "the decrement is after the cycles loop")
        self.assertLess(dec, self._at("Loop Until", VariableName="pm"))

    def test_the_label_is_named_as_cyrus_names_it(self):
        self.assertEqual(self.m.steps[self._at("Label")].param("Data"),
                         "Continue")

    def test_the_jump_target_is_the_label_that_exists(self):
        # Go To Label and Label are one character from If and Comment
        # in their ids; a jump to a name nothing defines is a method
        # that loads and then does not do what it says.
        self.assertEqual(
            self.m.steps[self._at("Go To Label")].param("TargetLabel"),
            self.m.steps[self._at("Label")].param("Data"))

    def test_the_slot_sits_out_when_it_is_not_its_turn(self):
        # An equality with the jump in the Else. MM4 does have "!=",
        # but "<>" does not exist and was accepted and evaluated false
        # every pass, so no slot ever sat out and the method still
        # reported Success. Cyrus kept this shape: "your strategy
        # works fine for mask".
        test = self._at("If", VariableName="Cur_Priority")
        self.assertEqual(self.m.steps[test].param("Operator"), "==")
        self.assertEqual(self.m.steps[test].param("UseValueVariable"),
                         "True")
        self.assertEqual(self.m.steps[test].param("ValueVariable"),
                         "Cur_PriorityMask")
        after = [i for i, st in enumerate(self.m.steps) if i > test]
        els = next(i for i in after if self.m.steps[i].command_name == "Else")
        jump = next(i for i in after
                    if self.m.steps[i].command_name == "Go To Label")
        self.assertLess(els, jump, "the jump is the Else of the equality")

    def test_the_non_numeric_guard_comes_before_the_numeric_tests(self):
        # == and >= are numeric, and a slot with no step k has & in
        # every field. MM4 stops the method with "contents '&' can not
        # be resolved as a numeric value" -- which it did, at k=4,
        # three steps after a run that looked perfect.
        skip = self._at("If", VariableName="Cur_Cycle")
        self.assertEqual(self.m.steps[skip].param("Operator"), "Matches")
        self.assertLess(skip, self._at("If", VariableName="Cur_Priority"))
        self.assertLess(skip, self._at("If", VariableName="c"))

    def test_all_three_sit_out_tests_jump_to_the_same_label(self):
        jumps = [s.param("TargetLabel") for s in self.m.steps
                 if s.command_name == "Go To Label"]
        self.assertEqual(len(jumps), 3, "no step k, wrong priority, "
                                        "out of cycles")
        self.assertEqual(set(jumps), {self.m.steps[self._at("Label")]
                                      .param("Data")})

    def test_the_priorities_come_from_the_script(self):
        parsed = {s.param("ListVariable") for s in self.m.steps
                  if s.command_name == "ListParser"}
        self.assertIn("Cur_Priorities", parsed)
        assigned = {s.param("AssignToVariable") for s in self.m.steps
                    if s.command_name == "String Builder"}
        self.assertNotIn("Cur_Priorities", assigned)


class OperatorsAreChecked(unittest.TestCase):
    """An operator MM4 does not know never fires and never errors."""

    def test_a_made_up_operator_is_refused(self):
        # "<>" looks like not-equal and is not one. MM4 accepts it and
        # evaluates it false on every pass.
        for bad in ("<>", "~=", "/="):
            with self.assertRaises(ValueError) as e:
                C.if_("x", operator=bad, value_variable="y")
            self.assertIn("'!='", str(e.exception))

    def test_the_real_not_equal_is_allowed(self):
        # Cyrus, 2026-12-30: "not equals in MM4 is '!=' for numbers".
        C.if_("x", "1", operator="!=")
        self.assertIn("!=", C.OPERATORS)
        self.assertIn("!=", C.NUMERIC)

    def test_an_operator_that_is_merely_wrong_is_refused(self):
        with self.assertRaises(ValueError):
            C.if_("x", "1", operator="equals")

    def test_the_real_ones_are_allowed(self):
        for good in C.OPERATORS:
            C.if_("x", "1", operator=good)


class TheVisComeDownAsLists(unittest.TestCase):
    """Cyrus: emit Cur_AspVIs and parse for Cur_AspVI, like every other
    list, so the execution strategy is the same everywhere and a plate
    can carry its own wells-on mask."""

    def setUp(self):
        self.m = _driver()

    def test_both_vis_are_parsed_per_slot(self):
        # Two parses each now: the slot's entry out of the batch list,
        # then the pass's VI out of that entry.
        parsed = {s.param("ListVariable"): s.param("OutputVariable")
                  for s in self.m.steps if s.command_name == "ListParser"}
        self.assertEqual(parsed.get("Cur_AspVIs"), "Cur_AspVIList")
        self.assertEqual(parsed.get("Cur_DispVIs"), "Cur_DispVIList")
        self.assertEqual(parsed.get("Cur_AspVIList"), "Cur_AspVI")
        self.assertEqual(parsed.get("Cur_DispVIList"), "Cur_DispVI")

    def test_the_transfers_use_the_parsed_ones(self):
        asp = next(s for s in self.m.steps
                   if s.command_name == "Aspirate(VVP96)")
        disp = next(s for s in self.m.steps
                    if s.command_name == "Dispense(VVP96)")
        self.assertEqual(asp.param("inputDataName"), ",,;Cur_AspVI")
        self.assertEqual(disp.param("inputDataName"), ",,;Cur_DispVI")

    def test_they_are_parsed_before_the_transfer(self):
        names = [s.command_name for s in self.m.steps]
        parse = max(i for i, s in enumerate(self.m.steps)
                    if s.command_name == "ListParser"
                    and s.param("ListVariable").endswith(("VIs", "VIList")))
        self.assertLess(parse, names.index("Aspirate(VVP96)"))

    def test_nothing_sets_a_tip_type(self):
        # Cyrus: "You don't need a Set Tip Type, it knows by tips it
        # loads for MM4 and/or config stuff."
        self.assertEqual(
            [s.command_name for s in self.m.steps
             if "Set Tip Type" in s.command_name], [])


class TheSlotLoopCountsPositions(unittest.TestCase):
    """The lists are indexed by plate position, so the loop has to walk
    positions. Bounding it by the number of live plates stops short the
    moment the deck has a hole in it -- and reports Success."""

    def test_the_bound_is_the_slot_count(self):
        bound = next(s for s in _driver().steps
                     if s.command_name == "Loop Until"
                     and s.param("VariableName") == "p")
        self.assertEqual(bound.param("ValueVariable"), "Cur_SlotCount")

    def test_a_deck_with_a_hole_still_reaches_the_last_plate(self):
        import protocol as PP
        lib = PP.read_csharp(CSHARP_FOR_DRIVER)
        batch = [lib["M1"], None, lib["M3"], None]
        want = PP.expected_transfers(batch)
        self.assertTrue(any(dst == "RPC_03" for _, dst in want))
        self.assertFalse(any(dst in ("RPC_02", "RPC_04") for _, dst in want))


class VolumesThatExceedOneTip(unittest.TestCase):
    """Task 12: the pass loop, and the tips it must not throw away."""

    def setUp(self):
        self.m = _driver()
        self.names = _names(self.m)

    def _index(self, predicate) -> int:
        return next(i for i, s in enumerate(self.m.steps) if predicate(s))

    def test_the_pass_loop_is_the_innermost_thing(self):
        begin_s = self._index(lambda s: s.command_name == "Begin Loop"
                              and s.param("VariableName") == "s")
        begin_p = self._index(lambda s: s.command_name == "Begin Loop"
                              and s.param("VariableName") == "p")
        end_s = self._index(lambda s: s.command_name == "Loop Until"
                            and s.param("VariableName") == "s")
        end_p = self._index(lambda s: s.command_name == "Loop Until"
                            and s.param("VariableName") == "p")
        self.assertLess(begin_p, begin_s)
        self.assertLess(end_s, end_p)

    def test_the_bound_is_this_slot_own_pass_count(self):
        # Not a maximum across slots, unlike cycles: the passes of one
        # step run back to back on one plate, so there is nothing to
        # keep the slots in step on.
        until = self._index(lambda s: s.command_name == "Loop Until"
                            and s.param("VariableName") == "s")
        self.assertEqual(self.m.steps[until].param("ValueVariable"),
                         "Cur_Pass")

    def test_the_transfers_are_inside_the_pass_loop(self):
        begin_s = self._index(lambda s: s.command_name == "Begin Loop"
                              and s.param("VariableName") == "s")
        end_s = self._index(lambda s: s.command_name == "Loop Until"
                            and s.param("VariableName") == "s")
        for command in ("Aspirate(VVP96)", "Dispense(VVP96)"):
            at = self.names.index(command)
            self.assertTrue(begin_s < at < end_s, command)

    def test_the_tips_are_loaded_outside_it(self):
        # This is the reuse. Loading inside the pass loop would throw
        # a set of tips away per tipful, for a source and destination
        # that have not changed.
        begin_s = self._index(lambda s: s.command_name == "Begin Loop"
                              and s.param("VariableName") == "s")
        end_s = self._index(lambda s: s.command_name == "Loop Until"
                            and s.param("VariableName") == "s")
        for command in ("Load Tips(VVP96)", "Eject Tips(VVP96)"):
            for i, name in enumerate(self.names):
                if name == command:
                    self.assertFalse(begin_s < i < end_s,
                                     f"{command} at {i} is inside the "
                                     f"pass loop")

    def test_the_pass_lists_are_split_on_the_second_delimiter(self):
        inner = {s.param("ListVariable"): s.param("Delimiter")
                 for s in self.m.steps if s.command_name == "ListParser"}
        self.assertEqual(inner["Cur_AspVIList"], D.PASS)
        self.assertEqual(inner["Cur_DispVIList"], D.PASS)
        self.assertEqual(inner["Cur_PassVolList"], D.PASS)
        # and the slot-level ones still use "+"
        self.assertEqual(inner["Cur_AspVIs"], "+")
        self.assertEqual(inner["Cur_Passes"], "+")

    def test_the_counter_is_reset_on_every_entry_to_the_slot_body(self):
        # The EVO failure this task exists to avoid: a split-volume
        # loop carrying a count left by the plate before it, which
        # stopped a run at 48 of 96 samples. Begin Loop writes the
        # start value, so it has to BE the start value.
        begin_s = self._index(lambda s: s.command_name == "Begin Loop"
                              and s.param("VariableName") == "s")
        self.assertEqual(self.m.steps[begin_s].param("VariableValue"), "0")

    def test_the_vacuum_waits_for_every_pass_to_finish_first(self):
        end_s = self._index(lambda s: s.command_name == "Loop Until"
                            and s.param("VariableName") == "s")
        self.assertLess(end_s, self.names.index("Run Sub"))


class TheReadPhaseIsASibling(unittest.TestCase):
    """Where the protocol phase ends and task 13's read phase begins."""

    def setUp(self):
        self.whole = _driver(read=True)
        self.names = _names(self.whole)

    def test_the_read_loop_opens_after_every_protocol_loop_has_closed(self):
        # Nested instead, the reads would run once per protocol step.
        opens = [i for i, n in enumerate(self.names) if n == "Begin Loop"]
        closes = [i for i, n in enumerate(self.names) if n == "Loop Until"]
        self.assertEqual(len(opens), 6)
        self.assertGreater(opens[-1], closes[-2])

    def test_the_protocol_phase_is_unchanged_by_it(self):
        without = _names(_driver(read=False))
        self.assertEqual(self.names[:len(without)], without)

    def test_the_gripper_only_moves_once_the_head_is_empty(self):
        # Carrying a plate with tips on the head is how a tip meets a
        # plate lip. The protocol phase's eject comes first.
        eject = max(i for i, n in enumerate(self.names)
                    if n == "Eject Tips(VVP96)")
        first_move = min(i for i, n in enumerate(self.names)
                         if n == "Move Plate(Gripper)")
        without = _names(_driver(read=False))
        protocol_eject = max(i for i, n in enumerate(without)
                             if n == "Eject Tips(VVP96)")
        self.assertLess(protocol_eject, first_move)
        self.assertGreater(eject, first_move)   # the prep's own eject

    def test_the_vacuum_is_finished_before_a_plate_is_lifted(self):
        # A gripper that lifts a plate off an open vacuum station while
        # the pump is running is a spill at best.
        pump_off = max(i for i, s in enumerate(self.whole.steps)
                       if s.command_name == "Set Output"
                       and s.param("stateActive") == "False")
        first_move = min(i for i, n in enumerate(self.names)
                         if n == "Move Plate(Gripper)")
        self.assertLess(pump_off, first_move)
