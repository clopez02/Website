"""Tests for reading MM4's run log.

Every fixture here is text MM4 actually wrote on this PC on 2026-12-29,
trimmed.  The point of most of these tests is the three ways the log
misleads a careless reader, which is why the module exists.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mm4-agent" / "tools"))

from runlog import parse, whole_run, _columns  # noqa: E402


SUCCESS = """\
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met' MethodStarted
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met'[0] 'Comment' CommandStarted
12/29/2026 12:35:54.3 [Comment] AGENT TASK2 MARKER 7f3c91
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met'[0] 'Comment' CommandCompleted
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met' MethodCompleted
1 of 1 method(s) completed successfully.
"""

# The NGS run of 11:53.  Note that step 4 is logged CommandCompleted and then
# CommandFailed, and that MethodCompleted carries the failure text.
FAILURE = """\
12/29/2026 11:53:57.3 Process 'NGS Multiple Column Types_GN.met' MethodStarted
12/29/2026 11:53:57.3 Process 'NGS Multiple Column Types_GN.met'[0] 'Comment' CommandStarted
12/29/2026 11:53:57.4 Process 'NGS Multiple Column Types_GN.met'[0] 'Comment' CommandCompleted
12/29/2026 11:53:57.8 Process 'NGS Multiple Column Types_GN.met'[4] 'Run Script' CommandStarted
12/29/2026 11:54:13.5 Process 'NGS Multiple Column Types_GN.met'[4] 'Run Script' CommandCompleted
12/29/2026 11:54:13.5 Process 'NGS Multiple Column Types_GN.met'[4] 'Run Script' CommandFailed, A C# script 'UserInput.cs' encountered an error.
12/29/2026 11:54:25.1 Process 'NGS Multiple Column Types_GN.met' MethodCompleted, A C# script 'UserInput.cs' encountered an error.
0 of 1 method(s) completed successfully.
"""

# Reagent Drain: two loops, each body run twice.
LOOPS = """\
12/29/2026 12:16:22.2 Process 'AGENT Reagent Drain user.met' MethodStarted
12/29/2026 12:16:22.2 Process 'AGENT Reagent Drain user.met'[0] 'Begin Loop' CommandStarted
12/29/2026 12:16:22.2 Process 'AGENT Reagent Drain user.met'[0] 'Begin Loop' CommandCompleted
12/29/2026 12:16:22.3 Process 'AGENT Reagent Drain user.met'[1] 'Expression' CommandStarted
12/29/2026 12:16:22.3 Process 'AGENT Reagent Drain user.met'[1] 'Expression' CommandCompleted
12/29/2026 12:16:22.4 Process 'AGENT Reagent Drain user.met'[4] 'Loop Until' CommandStarted
12/29/2026 12:16:22.4 Process 'AGENT Reagent Drain user.met'[4] 'Loop Until' CommandCompleted
12/29/2026 12:16:22.4 Process 'AGENT Reagent Drain user.met'[1] 'Expression' CommandStarted
12/29/2026 12:16:22.5 Process 'AGENT Reagent Drain user.met'[1] 'Expression' CommandCompleted
12/29/2026 12:16:23.1 Process 'AGENT Reagent Drain user.met' MethodCompleted
1 of 1 method(s) completed successfully.
"""


class ASuccessfulRun(unittest.TestCase):
    def setUp(self) -> None:
        self.run = parse(SUCCESS)[0]

    def test_it_knows_the_method(self):
        self.assertEqual(self.run.method, "AGENT Task2 One Comment.met")

    def test_it_succeeded(self):
        self.assertTrue(self.run.succeeded)

    def test_it_reads_what_the_comment_step_wrote(self):
        self.assertEqual(self.run.comments(), ["AGENT TASK2 MARKER 7f3c91"])

    def test_one_step_started(self):
        self.assertEqual(len(self.run.started_steps), 1)


class AFailedRun(unittest.TestCase):
    """The three traps, each as a test that would pass wrongly without care."""

    def setUp(self) -> None:
        self.run = parse(FAILURE)[0]

    def test_it_did_not_succeed(self):
        self.assertFalse(self.run.succeeded)

    def test_the_failing_step_is_also_logged_completed(self):
        """CommandCompleted does not mean the step worked."""
        events = [e.event for e in self.run.events if e.index == 4]
        self.assertIn("CommandCompleted", events)
        self.assertIn("CommandFailed", events)

    def test_method_completed_carries_the_failure(self):
        """MethodCompleted does not mean the method worked."""
        self.assertIn("UserInput.cs", self.run.failure)

    def test_the_failed_step_is_named(self):
        self.assertEqual([e.command for e in self.run.failed_steps], ["Run Script"])

    def test_a_zero_summary_is_not_success(self):
        self.assertEqual((self.run.completed_methods, self.run.total_methods), (0, 1))


class LoopPasses(unittest.TestCase):
    def setUp(self) -> None:
        self.run = parse(LOOPS)[0]

    def test_a_repeated_index_counts_as_two_passes(self):
        self.assertEqual(self.run.passes_of(1), 2)

    def test_a_step_run_once_counts_once(self):
        self.assertEqual(self.run.passes_of(0), 1)

    def test_step_starts_count_passes_not_distinct_steps(self):
        self.assertEqual(len(self.run.started_steps), 4)

    def test_it_still_succeeded(self):
        self.assertTrue(self.run.succeeded)


class SeveralRunsInOneLog(unittest.TestCase):
    def test_runs_are_separated_and_ordered(self):
        runs = parse(SUCCESS + FAILURE + LOOPS)
        self.assertEqual(len(runs), 3)
        self.assertTrue(runs[0].succeeded)
        self.assertFalse(runs[1].succeeded)
        self.assertTrue(runs[2].succeeded)

    def test_a_run_does_not_pick_up_the_next_ones_lines(self):
        runs = parse(SUCCESS + FAILURE)
        self.assertFalse(runs[0].contains("UserInput.cs"))

    def test_a_run_with_no_summary_line_is_not_a_success(self):
        """A run cut short by MM4 closing must never read as passing."""
        cut = SUCCESS.rsplit("1 of 1", 1)[0]
        self.assertFalse(parse(cut)[0].succeeded)


if __name__ == "__main__":
    unittest.main()


PIPETTING = """\
12/29/2026 12:46:05.7 Process 'AGENT Task3 One Column v2.met' MethodStarted
12/29/2026 12:46:05.8 Process 'AGENT Task3 One Column v2.met'[2] 'Aspirate(VVP96)' CommandStarted
12/29/2026 12:46:05.8 [Lynx.Aspirate(VVP96).VVP96] Plate 'Source_Res', column/row offset (0, 0), X/Y offset (0.00 mm,0.00 mm), height: 2.00 mm.
12/29/2026 12:46:05.8 [Lynx.Aspirate(VVP96).VVP96] Current tip 'Teach96_DDX'.
12/29/2026 12:46:05.8 [Lynx.Aspirate(VVP96).VVP96] Aspirate parameters (8): Ch:A01 100.0uL/1.2uL; Ch:B01 100.0uL/1.2uL; Ch:C01 100.0uL/1.2uL; Ch:D01 100.0uL/1.2uL; Ch:E01 100.0uL/1.2uL; Ch:F01 100.0uL/1.2uL; Ch:G01 100.0uL/1.2uL; Ch:H01 100.0uL/1.2uL
12/29/2026 12:46:05.9 Process 'AGENT Task3 One Column v2.met'[2] 'Aspirate(VVP96)' CommandCompleted
12/29/2026 12:46:06.0 [Lynx.Dispense(VVP96).VVP96] Dispense parameters (2): Ch:A01 50.0uL/1.4uL; Ch:B01 25.5uL/1.4uL
12/29/2026 12:46:06.1 Process 'AGENT Task3 One Column v2.met' MethodCompleted
1 of 1 method(s) completed successfully.
"""


class ReadingChannels(unittest.TestCase):
    def setUp(self) -> None:
        self.run = parse(PIPETTING)[0]

    def test_it_reads_both_actions_in_order(self):
        self.assertEqual([a for a, _ in self.run.pipetting()], ["Aspirate", "Dispense"])

    def test_exactly_the_channels_that_moved(self):
        _, channels = self.run.pipetting()[0]
        self.assertEqual(sorted(channels), [f"{r}01" for r in "ABCDEFGH"])

    def test_no_other_channel_is_reported(self):
        """The pass condition of task 3: the other 88 must be absent."""
        _, channels = self.run.pipetting()[0]
        self.assertNotIn("A02", channels)
        self.assertEqual(len(channels), 8)

    def test_volumes_are_microlitres_not_the_residual(self):
        _, channels = self.run.pipetting()[1]
        self.assertEqual(channels, {"A01": 50.0, "B01": 25.5})

    def test_a_count_that_disagrees_with_the_channels_is_an_error(self):
        """MM4 states the count itself; if the two disagree, do not guess."""
        bad = PIPETTING.replace("parameters (8)", "parameters (9)")
        with self.assertRaises(ValueError):
            parse(bad)[0].pipetting()

    def test_a_run_with_no_pipetting_reports_none(self):
        self.assertEqual(parse(SUCCESS)[0].pipetting(), [])


LOOPED = """\
12/29/2026 13:05:00.0 Process 'AGENT Task4 Twelve Columns.met' MethodStarted
12/29/2026 13:05:00.1 [Lynx.Aspirate(VVP96).VVP96] Plate 'Source_Res', column/row offset (0, 0), X/Y offset (0.00 mm,0.00 mm), height: 2.00 mm.
12/29/2026 13:05:00.2 [Lynx.Dispense(VVP96).VVP96] Plate 'Dest_Plate', column/row offset (0, 0), X/Y offset (0.00 mm,0.00 mm), height: 2.00 mm.
12/29/2026 13:05:00.3 [Lynx.Aspirate(VVP96).VVP96] Plate 'Source_Res', column/row offset (0, 0), X/Y offset (0.00 mm,0.00 mm), height: 2.00 mm.
12/29/2026 13:05:00.4 [Lynx.Dispense(VVP96).VVP96] Plate 'Dest_Plate', column/row offset (1, 0), X/Y offset (0.00 mm,0.00 mm), height: 2.00 mm.
12/29/2026 13:05:00.5 Process 'AGENT Task4 Twelve Columns.met' MethodCompleted
1 of 1 method(s) completed successfully.
"""


class ReadingPlateVisits(unittest.TestCase):
    def setUp(self) -> None:
        self.run = parse(LOOPED)[0]

    def test_one_entry_per_pass_in_order(self):
        self.assertEqual(
            self.run.visits(),
            [("Aspirate", "Source_Res", 0, 0), ("Dispense", "Dest_Plate", 0, 0),
             ("Aspirate", "Source_Res", 0, 0), ("Dispense", "Dest_Plate", 1, 0)],
        )

    def test_the_destination_column_walks_and_the_source_does_not(self):
        cols = lambda a: [c for act, _, c, _ in self.run.visits() if act == a]
        self.assertEqual(cols("Dispense"), [0, 1])
        self.assertEqual(cols("Aspirate"), [0, 0])


class ParsingColumnSpecs(unittest.TestCase):
    def test_a_range(self):
        self.assertEqual(_columns("0-11"), list(range(12)))

    def test_a_repeat(self):
        self.assertEqual(_columns("0*3"), [0, 0, 0])

    def test_a_plain_list(self):
        self.assertEqual(_columns("0,2,4"), [0, 2, 4])

    def test_the_forms_mix(self):
        self.assertEqual(_columns("0-2,7*2,9"), [0, 1, 2, 7, 7, 9])

    def test_a_negative_column_is_not_a_range(self):
        """columnOffset can be -1; the minus must not be read as 0-1."""
        self.assertEqual(_columns("-1,0"), [-1, 0])


class ReadingSubmethods(unittest.TestCase):
    """A child's lines say SubProcess, which contains Process.

    Before task 7 the top-level pattern matched both, so a child's
    MethodStarted began a new run and cut the parent's off. The checker then
    reported three steps instead of forty-nine and failed for the wrong
    reason -- or, worse, could have passed a thin expectation.
    """

    LOG = """\
12/29/2026 13:54:54.7 Process 'Parent.met' MethodStarted
12/29/2026 13:54:54.7 lynx.Process 'Parent.met'[0] 'Comment' CommandStarted
12/29/2026 13:54:54.8 SubProcess 'Submethods\\Child A.met' MethodStarted
12/29/2026 13:54:54.9 lynx.SubProcess 'Submethods\\Child A.met'[0] 'Comment' CommandStarted
12/29/2026 13:55:02.3 SubProcess 'Submethods\\Child A.met' MethodCompleted
12/29/2026 13:55:02.6 SubProcess 'Submethods\\Child B.met' MethodStarted
12/29/2026 13:55:02.7 lynx.SubProcess 'Submethods\\Child B.met'[0] 'Comment' CommandStarted
12/29/2026 13:55:03.7 SubProcess 'Submethods\\Child B.met' MethodCompleted
12/29/2026 13:55:03.8 Process 'Parent.met' MethodCompleted
12/29/2026 13:55:03.9 1 of 1 method(s) completed successfully.
"""

    def test_a_submethod_does_not_start_a_new_run(self):
        self.assertEqual(len(parse(self.LOG)), 1)

    def test_the_run_is_the_whole_tree(self):
        run = parse(self.LOG)[0]
        self.assertEqual(run.method, "Parent.met")
        self.assertEqual(len(run.events), 3)

    def test_children_are_listed_in_the_order_they_started(self):
        self.assertEqual(parse(self.LOG)[0].submethods,
                         ["Submethods\\Child A.met", "Submethods\\Child B.met"])

    def test_the_run_still_succeeds(self):
        self.assertTrue(parse(self.LOG)[0].succeeded)

    def test_a_childs_failure_survives_the_parents_clean_completion(self):
        failing = self.LOG.replace(
            "SubProcess 'Submethods\\Child A.met' MethodCompleted",
            "SubProcess 'Submethods\\Child A.met' MethodCompleted, "
            "A 'Aspirate(VVP96)' command has a logic or parameter error")
        run = parse(failing)[0]
        self.assertIn("logic or parameter error", run.failure)


# What a concurrent run looks like. The thing to notice is that a
# concurrently-started submethod is logged as a top-level **Process**,
# not as a SubProcess -- the 2026-12-30 driver log contains no
# SubProcess line at all -- and its lines are interleaved with the
# parent's. Trimmed from that log.
CONCURRENT = """\
12/30/2026 03:10:00.1 Process 'Driver.met' MethodStarted
12/30/2026 03:10:00.2 Process 'Driver.met'[0] 'Comment' CommandStarted
12/30/2026 03:10:00.2 [Comment] build abc12345
12/30/2026 03:10:00.3 Process 'Driver.met'[0] 'Comment' CommandCompleted
12/30/2026 03:10:01.0 Process 'Submethods\\Vac0.met' MethodStarted
12/30/2026 03:10:01.1 Process 'Submethods\\Vac0.met'[0] 'Wait' CommandStarted
12/30/2026 03:10:01.2 Process 'Driver.met'[7] 'Aspirate(VVP96)' CommandStarted
12/30/2026 03:10:01.2 [Lynx.Aspirate(VVP96).VVP96] Plate 'Buffer_01', column/row offset (0, 0), 1
12/30/2026 03:10:01.2 [Lynx.Aspirate(VVP96).VVP96] Aspirate parameters (1): Ch:A01 1000.0uL/1.2uL
12/30/2026 03:10:01.3 Process 'Driver.met'[7] 'Aspirate(VVP96)' CommandCompleted
12/30/2026 03:10:01.4 Process 'Submethods\\Vac0.met' MethodCompleted
12/30/2026 03:10:02.0 Process 'Submethods\\Vac1.met' MethodStarted
12/30/2026 03:10:02.2 Process 'Driver.met'[8] 'Dispense(VVP96)' CommandStarted
12/30/2026 03:10:02.2 [Lynx.Dispense(VVP96).VVP96] Plate 'RPC_01', column/row offset (0, 0), 1
12/30/2026 03:10:02.2 [Lynx.Dispense(VVP96).VVP96] Dispense parameters (1): Ch:A01 1000.0uL/1.2uL
12/30/2026 03:10:02.3 Process 'Driver.met'[8] 'Dispense(VVP96)' CommandCompleted
12/30/2026 03:10:02.9 Process 'Submethods\\Vac1.met' MethodCompleted
12/30/2026 03:10:03.0 Process 'Driver.met' MethodCompleted
12/30/2026 03:10:03.0 3 of 3 method(s) completed successfully.
"""


class AConcurrentRunIsOneRun(unittest.TestCase):
    """parse() splits at every SubProcess; whole_run() does not.

    With concurrency on, the parent's lines are interleaved with its
    children's. Read fragment by fragment, a 48-transfer run came back
    as dozens of two-line runs with every count wrong -- which is how
    the task 12 checker first reported one transfer where there were
    48.
    """

    def test_parse_alone_chops_the_parent_up(self):
        # Not a complaint about parse: this is the behaviour whole_run
        # exists to work around, pinned so a change to one is noticed.
        runs = parse(CONCURRENT)
        self.assertGreater(len(runs), 1)
        self.assertEqual(runs[0].method, "Driver.met")
        # The parent's own fragment ends where its first child begins,
        # so it has no summary line and cannot be judged at all.
        self.assertIsNone(runs[0].completed_methods)

    def test_whole_run_keeps_the_span(self):
        run = whole_run(CONCURRENT, "Driver.met")
        self.assertTrue(run.succeeded)
        self.assertEqual((run.completed_methods, run.total_methods), (3, 3))

    def test_it_sees_both_halves_of_the_transfer(self):
        run = whole_run(CONCURRENT, "Driver.met")
        self.assertEqual(run.visits(),
                         [("Aspirate", "Buffer_01", 0, 0),
                          ("Dispense", "RPC_01", 0, 0)])

    def test_the_events_are_the_parent_own(self):
        # The child's 'Wait' is in the span but is not the parent's step.
        run = whole_run(CONCURRENT, "Driver.met")
        self.assertNotIn("Wait", [e.command for e in run.events])
        self.assertEqual([e.command for e in run.started_steps],
                         ["Comment", "Aspirate(VVP96)", "Dispense(VVP96)"])

    def test_a_concurrent_child_is_logged_as_a_top_level_process(self):
        # Which is exactly why parse() cannot keep the run together:
        # it has no way to tell a child's MethodStarted from a new run.
        self.assertNotIn("SubProcess", CONCURRENT)
        self.assertEqual([r.method for r in parse(CONCURRENT)],
                         ["Driver.met", "Submethods\\Vac0.met",
                          "Submethods\\Vac1.met"])

    def test_a_method_that_did_not_run_is_an_error_not_an_empty_run(self):
        with self.assertRaises(LookupError):
            whole_run(CONCURRENT, "Nothing.met")
