"""Task 13: the reader stand-in, and the pipeline that feeds it.

The important test in this file is not any single assertion about the
generator -- it is `TheTwoLanguagesAgree`, which compiles the script and
calls its own arithmetic. Everything else here checks the shape of the
method; that one checks that the Python predicting the run and the C#
producing it are the same function.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "mm4-agent"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "examples"))

import protocol as P          # noqa: E402
import scriptcheck            # noqa: E402
import csharp_oracle          # noqa: E402
import task11_driver as D     # noqa: E402

CSHARP = ROOT / "scripts" / "AGENT_Protocol.cs"


class TheReaderStandsInForNothingReal(unittest.TestCase):

    def test_the_reader_is_a_location_not_a_device(self):
        # A fake device would have to fake a reading. A location only
        # has to hold a plate, which it really does.
        self.assertTrue(P.READER_LOCATION.startswith("Loc_"))

    def test_the_reader_is_not_a_slot_or_a_park(self):
        self.assertNotIn(P.READER_LOCATION, P.SLOT_LOCATION)
        self.assertNotIn(P.READER_LOCATION, P.PARK_LOCATION)

    def test_every_slot_parks_somewhere_of_its_own(self):
        # A shared park is a second contended resource, and the task is
        # about a pipeline that does not block on the wrong thing.
        self.assertEqual(len(set(P.PARK_LOCATION)), P.SLOTS)
        self.assertEqual(len(set(P.SLOT_LOCATION)), P.SLOTS)
        self.assertFalse(set(P.PARK_LOCATION) & set(P.SLOT_LOCATION))


class TheSimulatedRead(unittest.TestCase):

    def test_a_read_takes_one_to_five_minutes(self):
        for slot in range(P.SLOTS):
            self.assertLessEqual(60, P.read_seconds(slot))
            self.assertLessEqual(P.read_seconds(slot), 300)

    def test_simulation_shortens_it_but_keeps_the_order(self):
        real = [P.read_seconds(s) for s in range(P.SLOTS)]
        sim = [P.read_seconds(s, simulated=True) for s in range(P.SLOTS)]
        self.assertTrue(all(a > b for a, b in zip(real, sim)))
        # The overlap check needs the reads to still differ in length.
        self.assertEqual(sorted(range(P.SLOTS), key=lambda s: real[s]),
                         sorted(range(P.SLOTS), key=lambda s: sim[s]))

    def test_the_values_are_in_range_and_there_are_96(self):
        for slot in range(P.SLOTS):
            values = P.absorbances(slot)
            self.assertEqual(len(values), 96)
            self.assertTrue(all(P.ABS_MIN <= v <= P.ABS_MAX for v in values))

    def test_each_plate_reads_differently(self):
        self.assertEqual(len({tuple(P.absorbances(s))
                              for s in range(P.SLOTS)}), P.SLOTS)

    def test_the_same_plate_reads_the_same_twice(self):
        # Without this the run could not be checked at all.
        self.assertEqual(P.absorbances(2), P.absorbances(2))

    def test_the_duration_draw_is_not_also_the_first_value(self):
        # Both come off one seed; the generator skips the duration's draw
        # so a slot's first well is not a function of its read time.
        span = P.READ_SECONDS_MAX - P.READ_SECONDS_MIN + 1
        for slot in range(P.SLOTS):
            drawn = (P.read_seconds(slot) - P.READ_SECONDS_MIN) % span
            self.assertNotEqual(P.absorbances(slot, 1)[0], drawn)

    def test_a_slot_outside_the_deck_is_refused(self):
        with self.assertRaises(ValueError):
            P.read_seed(P.SLOTS)


class TheTwoLanguagesAgree(unittest.TestCase):
    """Compile the script and call its own arithmetic.

    Not a re-implementation of the C# in Python and not a comparison of
    constants scraped out of the source: the actual method, invoked.
    """

    @classmethod
    def setUpClass(cls):
        gap = csharp_oracle.unavailable()
        if gap:
            raise unittest.SkipTest(gap)
        cls.said = csharp_oracle.ask(CSHARP)

    def test_the_absorbances_are_identical(self):
        for slot in range(P.SLOTS):
            self.assertEqual(self.said[f"abs{slot}"], P.absorbances(slot),
                             msg=f"slot {slot}")

    def test_the_durations_are_identical(self):
        for slot in range(P.SLOTS):
            real, sim = self.said[f"secs{slot}"]
            self.assertEqual(real, P.read_seconds(slot))
            self.assertEqual(sim, P.read_seconds(slot, simulated=True))

    def test_the_volume_splits_are_identical(self):
        for volume in (700, 1000, 1001, 1800, 2500, 3000, 12345, 4567, 250):
            self.assertEqual(self.said[f"split{volume}"],
                             P.split_volume(volume), msg=f"{volume} uL")


class TheScriptCompiles(unittest.TestCase):

    def test_it_compiles_today(self):
        ok, report = scriptcheck.compile_script(CSHARP)
        self.assertTrue(ok, report)

    def test_a_broken_script_is_caught(self):
        if scriptcheck.missing():
            self.skipTest("; ".join(scriptcheck.missing()))
        import tempfile
        text = CSHARP.read_text(encoding="utf-8-sig")
        broken = text.replace("long ReadSeed(int slot)",
                              "long ReadSeed(int slot", 1)
        self.assertNotEqual(broken, text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.cs"
            path.write_text(broken, encoding="utf-8-sig")
            ok, report = scriptcheck.compile_script(path)
        self.assertFalse(ok)
        self.assertIn("error", report)

    def test_a_missing_compiler_is_a_skip_not_a_pass_and_not_a_failure(self):
        ok, report = scriptcheck.compile_script(ROOT / "no-such-script.cs")
        self.assertFalse(ok)
        self.assertIn("no such script", report)


class ThePipeline(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.steps = D.read_phase(tag="")
        cls.names = [s.command_name for s in cls.steps]

    def _index(self, name, nth=0):
        hits = [i for i, n in enumerate(self.names) if n == name]
        return hits[nth]

    def test_the_first_plate_is_de_stacked_before_the_loop(self):
        # Nobody is reading ahead of it, so its de-stack cannot be
        # anyone's overlap: it is the pipeline's fill.
        self.assertLess(self._index("Move Plate(Gripper)"),
                        self._index("Begin Loop"))

    def test_the_reader_is_waited_for_before_a_plate_goes_in(self):
        wait = self._index("Wait For Variable")
        into = [i for i, s in enumerate(self.steps)
                if s.command_name == "Comment"
                and "-> reader" in s.param("Comment", "")]
        self.assertTrue(into)
        self.assertLess(wait, into[0])

    def test_the_prep_is_inside_the_read(self):
        # THE claim. The Run Sub starts the read without waiting; the
        # prep has to sit between it and the Loop Until, or the pipeline
        # is a queue with no overlap at all.
        start = self._index("Run Sub")
        end = self._index("Loop Until")
        prep = [i for i, s in enumerate(self.steps)
                if s.command_name == "Comment"
                and "prep " in s.param("Comment", "")][0]
        self.assertLess(start, prep)
        self.assertLess(prep, end)
        for command in ("Load Tips(VVP96)", "Aspirate(VVP96)",
                        "Dispense(VVP96)", "Eject Tips(VVP96)"):
            self.assertLess(start, self._index(command), msg=command)
            self.assertLess(self._index(command), end, msg=command)

    def test_the_read_sub_does_not_block(self):
        run_sub = self.steps[self._index("Run Sub")]
        self.assertEqual(run_sub.param("WaitForExecution"), "False")

    def test_the_status_goes_active_on_this_side_too(self):
        # The sub sets it as well, but it is concurrent: without this
        # the driver can read Idle before the sub's first step has run.
        order = [i for i, s in enumerate(self.steps)
                 if s.command_name == "String Builder"
                 and s.param("Expression") == "Active"]
        self.assertTrue(order)
        self.assertLess(order[0], self._index("Run Sub"))

    def test_the_elution_plate_goes_home_before_its_column_plate(self):
        # The other order stacks the column plate on an empty location
        # and then asks the gripper to put a plate underneath it.
        texts = [s.param("Comment", "") for s in self.steps
                 if s.command_name == "Comment"]
        self.assertTrue(any("then #Read_HoldingPark# on top" in t
                            for t in texts))

    def test_the_tips_come_off_inside_the_loop(self):
        self.assertLess(self._index("Eject Tips(VVP96)"),
                        self._index("Loop Until"))

    def test_the_last_plate_is_waited_for_and_put_back(self):
        last_wait = max(i for i, n in enumerate(self.names)
                        if n == "Wait For Variable")
        self.assertGreater(last_wait, self._index("Loop Until"))
        self.assertGreater(max(i for i, n in enumerate(self.names)
                               if n == "Move Plate(Gripper)"), last_wait)

    def test_it_ends_saying_the_deck_is_whole(self):
        self.assertIn("back on the deck",
                      self.steps[-1].param("Comment", ""))


class OneReadSubPerLiveSlot(unittest.TestCase):

    def test_the_sub_goes_active_first_and_idle_last(self):
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        _, sub = D.build_read_submethod(1, template, "")
        values = [s.param("Expression") for s in sub.steps
                  if s.command_name == "String Builder"]
        self.assertEqual(values[0], "Active")
        self.assertEqual(values[-1], "Idle")

    def test_the_values_are_produced_after_the_wait(self):
        # A reader reports when it has finished reading.
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        _, sub = D.build_read_submethod(0, template, "")
        names = [s.command_name for s in sub.steps]
        self.assertLess(names.index("Wait"), names.index("Run Script"))

    def test_the_wait_is_the_slot_s_own_duration(self):
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        for slot in range(P.SLOTS):
            _, sub = D.build_read_submethod(slot, template, "")
            wait = next(s for s in sub.steps if s.command_name == "Wait")
            self.assertEqual(float(wait.param("Duration")),
                             P.read_seconds(slot, simulated=True))

    def test_the_comment_says_the_values_are_generated(self):
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        _, sub = D.build_read_submethod(0, template, "")
        self.assertIn("GENERATED", sub.steps[0].param("Comment", ""))


class TheScriptIsDeployedWithTheMethod(unittest.TestCase):
    """The method, the deck and the script are one artefact.

    On 2026-12-31 they were not, and it cost a run: the repository's
    script emitted `Read_Parks`, the workspace's older copy did not, and
    the method failed 90 seconds in with "Variable 'Read_Parks' does not
    exist". The build stamp did not catch it and could not have -- it is
    a hash of the METHOD's steps, and the method was current.
    """

    def test_generate_writes_the_script_to_the_workspace(self):
        source = (ROOT / "examples" / "task11_driver.py").read_text(
            encoding="utf-8")
        # The deploy has to be unconditional. An `if` on the comparison
        # would be the same bug with a longer fuse.
        self.assertIn("script.write_bytes(repo_script.read_bytes())", source)

    def test_it_happens_before_the_driver_is_built(self):
        source = (ROOT / "examples" / "task11_driver.py").read_text(
            encoding="utf-8")
        self.assertLess(source.index("script.write_bytes("),
                        source.index("driver = build_driver("))


class AConcurrentSubSharesTheCallersVariables(unittest.TestCase):
    """The bug the first clean run found, kept from coming back.

    MM4 variables belong to the workspace, not to a method. A read sub
    that set `Cur_ReadSlot` on entry and then waited ~20 s reported
    whatever the driver had written into it meanwhile, so both reads
    claimed the same plate.
    """

    def _sub(self, slot=0):
        from met import Method
        template = Method()
        template.properties, template.only_properties = {}, []
        template.worktable_maps = []
        return D.build_read_submethod(slot, template, "")[1]

    def test_the_sub_sets_the_slot_after_its_wait(self):
        sub = self._sub(1)
        names = [s.command_name for s in sub.steps]
        writes = [i for i, s in enumerate(sub.steps)
                  if s.command_name == "String Builder"
                  and s.param("AssignToVariable") == "Cur_ReadSlot"]
        self.assertEqual(len(writes), 1)
        self.assertGreater(writes[0], names.index("Wait"))
        self.assertLess(writes[0], names.index("Run Script"))

    def test_the_driver_does_not_write_the_subs_variable(self):
        steps = D.read_phase(tag="")
        written = {s.param("OutputVariable") for s in steps
                   if s.command_name == "ListParser"}
        written |= {s.param("AssignToVariable") for s in steps
                    if s.command_name == "String Builder"}
        self.assertNotIn("Cur_ReadSlot", written)
        self.assertIn("Cur_ReadQueueSlot", written)

    def test_serial_reads_make_it_a_queue_not_a_pipeline(self):
        # The falsification build. It is a valid method that reports
        # Success, which is exactly why the overlap check exists.
        steps = D.read_phase(tag="", concurrent=False)
        run_sub = next(s for s in steps if s.command_name == "Run Sub")
        self.assertEqual(run_sub.param("WaitForExecution"), "True")
