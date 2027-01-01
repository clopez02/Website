"""The runner's guards, read off the script itself.

PowerShell is not exercised here -- these assert the shape of the
guards, so that a later edit cannot quietly remove one. What they are
guarding against is in `mm4-agent/lessons/15`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "mm4-agent"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "examples"))

RUNNER = (ROOT / "tools" / "mm4_remote_run.ps1").read_text(encoding="utf-8")


class TheRunnerRefusesAStaleTab(unittest.TestCase):
    """MM4 runs its open editor tab, and running a method opens one.

    Reporting it afterwards was not enough: the wrong method had
    already done 90 seconds of work on the deck.
    """

    def test_the_stamp_is_read_before_the_method_starts(self):
        self.assertLess(RUNNER.index("$stampWanted = "),
                        RUNNER.index('Call "StartMethod"'))

    def test_the_check_happens_inside_the_wait_loop(self):
        loop = RUNNER.index("foreach ($i in 1..")
        stop = RUNNER.index("STALE TAB - STOPPING")
        self.assertLess(loop, stop)
        # and before the loop ends, not after it
        self.assertLess(stop, RUNNER.index("# An error-paused method"))

    def test_a_mismatch_stops_the_method(self):
        block = RUNNER[RUNNER.index("STALE TAB - STOPPING"):]
        self.assertIn('Call "StopMethod"', block[:2000])
        self.assertIn("exit 1", block[:2500])

    def test_it_reports_the_state_rather_than_the_return_value(self):
        # StopMethod answers ApplicationError when the method is between
        # steps, which is not a failure to stop.
        block = RUNNER[RUNNER.index("STALE TAB - STOPPING"):]
        self.assertIn('Call "GetMethodState"', block[:2500])
        self.assertIn("COULD NOT STOP IT", block[:2500])

    def test_it_says_to_tidy_up_afterwards(self):
        # A method stopped part-way leaves tips on the head, and MM4
        # remembers: the next run fails at its first Load Tips.
        block = RUNNER[RUNNER.index("STALE TAB - STOPPING"):]
        self.assertIn("AGENT Tidy.met", block[:3000])

    def test_the_end_of_run_check_is_still_there(self):
        # The early one cannot catch a method that logs no stamp at all.
        self.assertIn("The run logged no build stamp", RUNNER)

    def test_reading_variables_starts_nothing(self):
        # -GetVariable and -WhatIsAt exist to look at a paused run.
        for flag in ("$GetVariable.Count -gt 0", "$WhatIsAt.Count -gt 0"):
            self.assertLess(RUNNER.index(flag),
                            RUNNER.index('Call "StartMethod"'), msg=flag)


class TheTidyMethod(unittest.TestCase):

    def test_it_ejects_and_turns_the_pump_off(self):
        import tidy
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        m = tidy.build(template)
        names = [s.command_name for s in m.steps]
        self.assertIn("Eject Tips(VVP96)", names)
        self.assertIn("Set Output", names)
        pump = next(s for s in m.steps if s.command_name == "Set Output")
        self.assertEqual(pump.param("stateActive"), "False")

    def test_it_does_not_load_tips(self):
        # A tidy that picks tips up to put them down is a tidy that can
        # fail on a head that already holds some.
        import tidy
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        self.assertNotIn("Load Tips(VVP96)",
                         [s.command_name for s in tidy.build(template).steps])
