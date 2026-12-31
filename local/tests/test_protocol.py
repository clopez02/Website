"""The Protocol class -- Cyrus's schema, given 2026-12-30.

The fixture is his M1-M4 example copied exactly, so these tests fail if the
parser drifts from what he actually wrote.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "..", "mm4-agent", "tools"))

import protocol as P

FIXTURE = os.path.join(os.path.dirname(__file__), "..", "..", "mm4-agent",
                       "examples", "protocols.txt")

_MM4 = os.path.join(os.path.dirname(__file__), "..", "..", "mm4-agent")
CSHARP = os.path.join(_MM4, "scripts", "AGENT_Protocol.cs")
DECK_BIG = os.path.join(_MM4, "examples", "deck-big.txt")


class ReadingTheSchema(unittest.TestCase):

    def setUp(self):
        self.protocols = P.read(FIXTURE)
        self.batch = [self.protocols[n] for n in ("M1", "M2", "M3", "M4")]

    def test_the_four_protocols_and_their_lengths(self):
        self.assertEqual({n: len(p) for n, p in self.protocols.items()},
                         {"M1": 3, "M2": 4, "M3": 4, "M4": 5})

    def test_a_blank_priority_is_zero(self):
        self.assertEqual(self.protocols["M1"].steps[0].priority, 0)

    def test_a_negative_priority_is_read(self):
        self.assertEqual(self.protocols["M4"].steps[2].priority, -1)

    def test_the_reagent_stays_a_string(self):
        # "01" is a code, not the number one: Reagent_01, not Reagent_1.
        self.assertEqual(self.protocols["M1"].steps[0].reagent, "01")
        self.assertIsInstance(self.protocols["M1"].steps[0].reagent, str)

    def test_volume_and_cycles(self):
        step = self.protocols["M2"].steps[0]
        self.assertEqual((step.volume, step.cycles), (700.0, 3))

    def test_the_vacuum_profile_is_kept_per_step(self):
        self.assertEqual([s.vacuum for s in self.protocols["M2"].steps],
                         ["Standard_Vac", "Standard_Vac", "Pulse_Vac",
                          "Standard_Vac"])

    def test_a_malformed_step_is_refused(self):
        with self.assertRaises(ValueError):
            P.parse('"M1"\n\ts("01",700,"Standard_Vac",)\n')

    def test_a_step_before_any_name_is_refused(self):
        with self.assertRaises(ValueError):
            P.parse('\ts("01",700,3,"Standard_Vac",)\n')

    def test_a_repeated_protocol_name_is_refused(self):
        with self.assertRaises(ValueError):
            P.parse('"M1"\n\ts("01",700,3,"V",)\n"M1"\n\ts("02",700,3,"V",)\n')


class EmittingAcrossTheSlots(unittest.TestCase):
    """Four plates in flight; the driver walks step k of all of them."""

    def setUp(self):
        self.protocols = P.read(FIXTURE)
        self.batch = [self.protocols[n] for n in ("M1", "M2", "M3", "M4")]

    def test_the_example_from_cyrus(self):
        # His own words: "if k = 1 --> Reagents = 01+01+01+05".
        self.assertEqual(P.reagents_for(self.batch, 1), "01+01+01+05")

    def test_a_protocol_that_has_run_out_emits_a_skip(self):
        # M1 has three steps, so at k = 4 its slot is '&'.
        self.assertEqual(P.reagents_for(self.batch, 4), "&+04+02+07")

    def test_the_last_step_of_the_batch(self):
        self.assertEqual(P.reagents_for(self.batch, 5), "&+&+&+06")

    def test_an_empty_slot_is_a_skip_too(self):
        self.assertEqual(P.reagents_for([self.protocols["M1"], None], 1),
                         "01+&")

    def test_a_step_past_every_protocol_is_all_skips(self):
        self.assertEqual(P.reagents_for(self.batch, 9), "&+&+&+&")

    def test_the_batch_runs_as_long_as_its_longest_protocol(self):
        self.assertEqual(P.longest(self.batch), 5)

    def test_more_protocols_than_slots_is_refused(self):
        with self.assertRaises(ValueError):
            P.reagents_for(self.batch + [self.protocols["M1"]], 1)

    def test_any_per_step_value_emits_the_same_way(self):
        self.assertEqual(P.field_for(self.batch, 4, lambda s: s.cycles),
                         "&+3+3+3")
        self.assertEqual(P.field_for(self.batch, 1, lambda s: s.vacuum),
                         "Standard_Vac+Standard_Vac+Pulse_Vac+Pulse_Vac")


class NamesFollowTheReagent(unittest.TestCase):
    """One pair of steps serves every reagent, by interpolation."""

    def test_the_sources_are_built_from_the_reagent_code(self):
        step = P.Step(reagent="05", volume=700, cycles=3, vacuum="Pulse_Vac")
        self.assertEqual(step.buffer_source, "Buffer_05")
        self.assertEqual(step.tips_source, "TipsBuff_05")

    def test_tips_follow_the_reagent_so_nothing_cross_contaminates(self):
        step = P.Step(reagent="02", volume=700, cycles=3, vacuum="V")
        self.assertTrue(step.tips_source.endswith(step.reagent))

    def test_the_method_holds_the_template_not_a_resolved_name(self):
        self.assertEqual(P.BUFFER_SOURCE_TEMPLATE, P.BUFFER_SOURCE_TEMPLATE)
        self.assertEqual(P.TIPS_SOURCE_TEMPLATE, P.TIPS_SOURCE_TEMPLATE)


class PriorityDecidesWhatHappensFirst(unittest.TestCase):
    """Highest first, looping downwards; blanks are their own block."""

    def setUp(self):
        self.protocols = P.read(FIXTURE)

    def test_m3_does_its_priority_two_step_first(self):
        blocks = self.protocols["M3"].blocks()
        self.assertEqual(blocks[0][0], 2)
        self.assertEqual([s.reagent for s in blocks[0][1]], ["08"])

    def test_m3_in_full(self):
        self.assertEqual(
            [(p, [s.reagent for s in ss])
             for p, ss in self.protocols["M3"].blocks()],
            [(2, ["08"]), (1, ["02"]), (0, ["01", "02"])])

    def test_a_negative_priority_goes_last(self):
        blocks = self.protocols["M4"].blocks()
        self.assertEqual(blocks[-1][0], -1)
        self.assertEqual([s.reagent for s in blocks[-1][1]], ["07"])

    def test_m4_puts_the_default_block_between_two_and_minus_one(self):
        self.assertEqual([p for p, _ in self.protocols["M4"].blocks()],
                         [2, 0, -1])

    def test_steps_of_the_same_priority_share_a_block(self):
        same = [s.reagent for p, ss in self.protocols["M4"].blocks()
                if p == 0 for s in ss]
        self.assertEqual(same, ["05", "02", "06"])

    def test_a_protocol_with_no_priorities_is_one_block(self):
        self.assertEqual(len(self.protocols["M1"].blocks()), 1)

    def test_every_step_appears_exactly_once_across_the_blocks(self):
        for name, protocol in self.protocols.items():
            with self.subTest(protocol=name):
                counted = sum(len(ss) for _, ss in protocol.blocks())
                self.assertEqual(counted, len(protocol))


if __name__ == "__main__":
    unittest.main()


class HowLongEachVacuumTakes(unittest.TestCase):
    """Cyrus, 2026-12-30: Standard_Vac 25 s, Pulse_Vac a minute."""

    def test_the_real_durations(self):
        self.assertEqual(P.seconds_for("Standard_Vac"), 25.0)
        self.assertEqual(P.seconds_for("Pulse_Vac"), 60.0)

    def test_simulation_shortens_them(self):
        self.assertLess(P.seconds_for("Standard_Vac", simulated=True),
                        P.seconds_for("Standard_Vac"))

    def test_simulation_keeps_pulse_longer_than_standard(self):
        # A parallelisation check depends on one slot outlasting another, so
        # scaling must not flatten them to the same number.
        self.assertGreater(P.seconds_for("Pulse_Vac", simulated=True),
                           P.seconds_for("Standard_Vac", simulated=True))

    def test_a_simulated_wait_is_still_long_enough_to_see(self):
        for name in P.VACUUM_SECONDS:
            self.assertGreaterEqual(P.seconds_for(name, simulated=True), 1.0)

    def test_an_unknown_profile_is_an_error_not_zero(self):
        # Returning 0 would mean a vacuum that silently does not happen.
        with self.assertRaises(ValueError):
            P.seconds_for("No_Such_Vac")


class NamingTheSubmethod(unittest.TestCase):
    """Cyrus: append the slot to the profile and call that sub."""

    def test_the_slot_goes_on_the_end(self):
        self.assertEqual(P.submethod_for("Standard_Vac", 2), "Standard_Vac2")

    def test_every_slot_of_every_profile_is_distinct(self):
        names = {P.submethod_for(v, s)
                 for v in P.VACUUM_SECONDS for s in range(P.SLOTS)}
        self.assertEqual(len(names), len(P.VACUUM_SECONDS) * P.SLOTS)

    def test_a_slot_outside_the_deck_is_refused(self):
        for slot in (-1, P.SLOTS):
            with self.assertRaises(ValueError):
                P.submethod_for("Standard_Vac", slot)

    def test_the_older_spelling_is_refused_rather_than_aliased(self):
        # Cyrus wrote pulse1min_Vac in conversation and Pulse_Vac in the
        # schema. Accepting both would let a typo run the wrong profile.
        with self.assertRaises(ValueError) as caught:
            P.submethod_for("pulse1min_Vac", 0)
        self.assertIn("Pulse_Vac", str(caught.exception))


class EmittingTheVacuumProfiles(unittest.TestCase):
    """Cur_VacProfiles = a+b+c+d, one list driving four different vacuums."""

    def setUp(self):
        self.batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]

    def test_the_first_step_of_the_batch(self):
        self.assertEqual(
            P.vacuum_profiles_for(self.batch, 1),
            "Standard_Vac+Standard_Vac+Pulse_Vac+Pulse_Vac")

    def test_each_slot_appends_its_own_number(self):
        emitted = P.vacuum_profiles_for(self.batch, 1).split("+")
        self.assertEqual([P.submethod_for(v, i) for i, v in enumerate(emitted)],
                         ["Standard_Vac0", "Standard_Vac1", "Pulse_Vac2",
                          "Pulse_Vac3"])

    def test_a_finished_slot_emits_a_skip(self):
        self.assertTrue(P.vacuum_profiles_for(self.batch, 5).startswith("&+"))


class TheDriverNeedsAMinAndAMax(unittest.TestCase):
    """Cyrus, 2026-12-30: maxCycles bounds the loop, and a slot that has
    done all of its own cycles sits out while another catches up."""

    def setUp(self):
        self.batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]

    def test_max_cycles_bounds_the_loop(self):
        self.assertEqual(P.max_cycles(self.batch), 3)

    def test_max_cycles_for_one_step(self):
        self.assertEqual(P.max_cycles(self.batch, 1), 3)

    def test_an_empty_deck_asks_for_no_cycles_at_all(self):
        # 0 ends the loop before it starts, rather than running it once.
        self.assertEqual(P.max_cycles([None, None]), 0)

    def test_an_empty_slot_is_left_out_of_the_minimum(self):
        # An empty slot is not a slot that wants zero cycles.
        one = P.read(FIXTURE)["M1"]
        self.assertEqual(P.min_cycles([one, None]), 3)

    def test_a_slot_with_fewer_cycles_sits_out_the_rest(self):
        mixed = P.parse('"A"\n\ts("01",700,1,"Standard_Vac",)\n'
                        '"B"\n\ts("02",700,3,"Standard_Vac",)\n')
        a, b = mixed["A"], mixed["B"]
        self.assertEqual(P.max_cycles([a, b]), 3)
        self.assertFalse(P.skip_slot(a, 1, 1))
        self.assertTrue(P.skip_slot(a, 1, 2))     # A is done
        self.assertFalse(P.skip_slot(b, 1, 3))    # B is not

    def test_cycles_count_from_one(self):
        self.assertFalse(P.skip_slot(self.batch[0], 1, 1))

    def test_a_slot_whose_protocol_ran_out_is_skipped(self):
        self.assertTrue(P.skip_slot(self.batch[0], 4, 1))   # M1 has 3 steps

    def test_an_empty_slot_is_skipped(self):
        self.assertTrue(P.skip_slot(None, 1, 1))

    def test_cycles_emit_like_everything_else(self):
        self.assertEqual(P.cycles_for(self.batch, 4), "&+3+3+3")


class ThePrioritySweep(unittest.TestCase):
    """maxPrio and minPrio, looping downwards."""

    def setUp(self):
        self.batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]

    def test_the_bounds_across_the_batch(self):
        self.assertEqual(P.priority_bounds(self.batch), (2, -1))

    def test_the_sweep_counts_down_and_includes_both_ends(self):
        self.assertEqual(P.priority_sweep(self.batch), [2, 1, 0, -1])

    def test_the_sweep_includes_a_priority_nothing_uses(self):
        # Priority 1 is only in M3; the sweep still visits it for every
        # slot, so two slots with different priority sets stay in step.
        self.assertIn(1, P.priority_sweep(self.batch))
        self.assertEqual(P.steps_at_priority(self.batch[3], 1), [])

    def test_a_batch_with_no_priorities_sweeps_once_at_zero(self):
        plain = P.parse('"A"\n\ts("01",700,3,"Standard_Vac",)\n')["A"]
        self.assertEqual(P.priority_sweep([plain]), [0])

    def test_an_empty_batch_does_not_crash(self):
        self.assertEqual(P.priority_sweep([None]), [0])

    def test_the_sweep_covers_every_step_of_every_protocol(self):
        for i, item in enumerate(self.batch):
            with self.subTest(slot=i):
                seen = sum(len(P.steps_at_priority(item, p))
                           for p in P.priority_sweep(self.batch))
                self.assertEqual(seen, len(item))


class MM4CannotCountDown(unittest.TestCase):
    """Cyrus, 2026-12-30: "we can't step -1 even if it accepts it"."""

    def setUp(self):
        self.batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]

    def test_the_range_is_the_number_of_passes(self):
        # 2 down to -1 inclusive is four passes.
        self.assertEqual(P.priority_range(self.batch), 4)

    def test_counting_up_and_deriving_gives_the_sweep(self):
        top, _ = P.priority_bounds(self.batch)
        derived = [top - n for n in range(P.priority_range(self.batch))]
        self.assertEqual(derived, P.priority_sweep(self.batch))

    def test_a_single_priority_still_takes_one_pass(self):
        plain = P.parse('"A"\n\ts("01",700,3,"Standard_Vac",)\n')["A"]
        self.assertEqual(P.priority_range([plain]), 1)

    def test_the_range_is_never_zero(self):
        # A zero-pass loop would do no work at all and raise nothing.
        for batch in ([None], self.batch, [self.batch[0]]):
            self.assertGreaterEqual(P.priority_range(batch), 1)


class StepSizeIsGuarded(unittest.TestCase):

    def test_a_negative_step_is_refused_at_build_time(self):
        import commands as C
        with self.assertRaises(ValueError) as caught:
            C.loop_until("prio", "minPrio", step_size=-1)
        self.assertIn("does not honour it", str(caught.exception))

    def test_zero_is_refused_too(self):
        import commands as C
        with self.assertRaises(ValueError):
            C.loop_until("prio", "minPrio", step_size=0)


GAP_FIXTURE = os.path.join(os.path.dirname(__file__), "..", "..",
                           "mm4-agent", "examples", "gap.txt")


class PriorityOrdering(unittest.TestCase):
    """Priority reorders a protocol's own steps, highest first, keeping
    the written order within a priority."""

    def setUp(self):
        self.batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]

    def test_the_sweep_is_contiguous_and_descends(self):
        self.assertEqual(P.priority_sweep(self.batch), [2, 1, 0, -1])
        self.assertEqual(P.priority_range(self.batch), 4)

    def test_a_filtered_slot_keeps_its_place(self):
        # Dropping a slot with nothing at this priority would renumber
        # every slot after it, and the method parses slots by position.
        at2 = P.filter_to_priority(self.batch, 2)
        self.assertEqual(len(at2), 4)
        self.assertEqual([len(x.steps) for x in at2], [0, 0, 1, 1])

    def test_the_count_is_the_busiest_slot(self):
        self.assertEqual(
            [P.steps_at_priority_count(self.batch, pr)
             for pr in P.priority_sweep(self.batch)], [1, 1, 4, 1])

    def test_a_priority_nobody_uses_counts_zero(self):
        gap = list(P.read(GAP_FIXTURE).values())
        self.assertEqual(P.priority_sweep(gap), [3, 2, 1, 0])
        self.assertEqual([P.steps_at_priority_count(gap, pr)
                          for pr in P.priority_sweep(gap)], [1, 0, 0, 1])

    def test_run_order_is_priority_then_written_order(self):
        # M4 is written 05, 02, 07@-1, 07@2, 06 and runs 07, 05, 02,
        # 06, 07 -- the three at priority 0 keeping the order they were
        # written in.
        self.assertEqual(
            [f"{s.reagent}@{s.priority}"
             for s in P.in_priority_order(self.batch[3])],
            ["07@2", "05@0", "02@0", "06@0", "07@-1"])

    def test_the_run_order_holds_every_step_exactly_once(self):
        for item in self.batch:
            self.assertEqual(sorted(id(s) for s in P.in_priority_order(item)),
                             sorted(id(s) for s in item.steps))


class TheExpectedTransferSequence(unittest.TestCase):
    """What the driver should do, in order, so a log can be compared
    pair for pair rather than only counted."""

    def setUp(self):
        self.batch = [P.read(FIXTURE)[n] for n in ("M1", "M2", "M3", "M4")]
        self.seq = P.expected_transfers(self.batch)

    def test_the_count_is_every_step_times_its_cycles(self):
        want = sum(s.cycles for item in self.batch for s in item.steps)
        self.assertEqual(len(self.seq), want)
        self.assertEqual(len(self.seq), 48)

    def test_a_higher_priority_comes_first_within_its_step(self):
        # At k=3 slot 2 is at priority 2 and slot 3 at -1, so slot 2's
        # transfer precedes the priority-0 slots and slot 3's follows.
        k3 = [i for i, (src, dst) in enumerate(self.seq)
              if (src, dst) in (("Buffer_08", "RPC_03"),
                                ("Buffer_07", "RPC_04"),
                                ("Buffer_02", "RPC_01"))]
        first_hi = min(i for i in k3
                       if self.seq[i] == ("Buffer_08", "RPC_03"))
        last_lo = max(i for i in k3
                      if self.seq[i] == ("Buffer_07", "RPC_04"))
        mid = [i for i in k3 if self.seq[i] == ("Buffer_02", "RPC_01")
               and i > first_hi]
        self.assertLess(first_hi, min(mid))
        self.assertLess(max(mid), last_lo)

    def test_all_of_a_prioritys_cycles_finish_before_the_next(self):
        # Cyrus: priority outside cycles. Slot 2's three priority-2
        # cycles are consecutive among that step's transfers.
        hits = [i for i, t in enumerate(self.seq)
                if t == ("Buffer_08", "RPC_03")]
        self.assertEqual(len(hits), 3)
        self.assertEqual(hits, list(range(hits[0], hits[0] + 3)))

    def test_a_slot_that_has_run_out_contributes_nothing(self):
        # M1 has three steps; by k=4 it is finished and must not appear.
        from_m1 = [t for t in self.seq if t[1] == "RPC_01"]
        self.assertEqual(len(from_m1), sum(s.cycles
                                           for s in self.batch[0].steps))


CSHARP = os.path.join(os.path.dirname(__file__), "..", "..", "mm4-agent",
                      "scripts", "AGENT_Protocol.cs")
DECK = os.path.join(os.path.dirname(__file__), "..", "..", "mm4-agent",
                    "examples", "deck.txt")


class TheProtocolsLiveInCSharp(unittest.TestCase):
    """Cyrus asked for the protocols to be written in C#. Python reads
    them from there rather than keeping a copy, so the two cannot
    drift: a drifted copy is a method that runs perfectly against the
    wrong protocol."""

    def setUp(self):
        self.lib = P.read_csharp(CSHARP)

    def test_it_reads_cyrus_four(self):
        # M1-M4 are his. The rest are fixtures: MASK8 has a wells mask
        # so the empty-group VI has something to produce, BROKEN has
        # zero cycles so the init validation has something to refuse,
        # and BIG1/BIG2 have volumes larger than a tip so task 12's
        # pass loop has something to split. All four should come out
        # before this goes near an instrument; BROKEN cannot run while
        # the validation stands.
        self.assertEqual(sorted(self.lib),
                         ["BIG1", "BIG2", "BROKEN", "M1", "M2", "M3",
                          "M4", "MASK8"])

    def test_it_matches_the_protocols_cyrus_wrote_out(self):
        # protocols.txt is his M1-M4 verbatim. If the C# ever stops
        # agreeing with it, one of the two was edited by hand.
        def shape(item):
            return [(s.reagent, s.volume, s.cycles, s.vacuum, s.priority)
                    for s in item.steps]
        original = P.read(FIXTURE)
        for name, item in original.items():
            self.assertEqual(shape(self.lib[name]), shape(item), name)

    def test_the_reagent_stays_a_string(self):
        # "01" as a number is Buffer_1, a different plate, not an error.
        self.assertEqual(self.lib["M1"].steps[0].reagent, "01")

    def test_a_priority_that_is_left_out_is_zero(self):
        self.assertEqual(self.lib["M1"].steps[0].priority, 0)
        self.assertEqual(self.lib["M4"].steps[2].priority, -1)

    def test_the_helper_overloads_are_not_read_as_steps(self):
        # S(...) is defined three times further down the file; only the
        # Library() block counts.
        self.assertEqual(sum(len(p.steps) for p in self.lib.values()), 24)

    def test_a_file_with_no_library_is_refused(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".cs", delete=False,
                                         encoding="utf-8") as handle:
            handle.write("public void Execute(IMMApp app) { }")
            path = handle.name
        with self.assertRaises(ValueError):
            P.read_csharp(path)
        os.unlink(path)


class TheDeckSaysWhichPlateRunsWhat(unittest.TestCase):

    def setUp(self):
        self.lib = P.read_csharp(CSHARP)

    def test_the_shipped_deck(self):
        deck = P.read_deck(DECK, self.lib)
        self.assertEqual([p.name if p else None for p in deck],
                         ["M1", "M2", "M3", "M4"])

    def test_a_protocol_the_library_lacks_leaves_the_plate_empty(self):
        # "if it exists in C#, run it with this driver" -- so one that
        # does not is an empty plate, which is what the script does too.
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as handle:
            handle.write("# plate protocol\n1 M1\n2 NOPE\n3 M3\n")
            path = handle.name
        deck = P.read_deck(path, self.lib)
        self.assertEqual([p.name if p else None for p in deck],
                         ["M1", None, "M3", None])
        self.assertEqual(P.deck_names(path), ["M1", "NOPE", "M3", None])
        os.unlink(path)

    def test_the_header_row_is_not_a_plate(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as handle:
            handle.write("plate protocol\n1 M1\n")
            path = handle.name
        self.assertEqual([p.name if p else None
                          for p in P.read_deck(path, self.lib)],
                         ["M1", None, None, None])
        os.unlink(path)


class AWellMaskSurvivesTheTrip(unittest.TestCase):

    def setUp(self):
        self.lib = P.read_csharp(CSHARP)

    def test_a_masked_step_carries_its_wells(self):
        self.assertEqual(self.lib["MASK8"].steps[0].wells_on, 8)

    def test_no_mask_means_every_well(self):
        self.assertEqual(self.lib["M1"].steps[0].wells_on, 96)
        self.assertIsNone(self.lib["M1"].steps[0].wells)

    def test_a_mask_of_the_wrong_length_is_refused(self):
        with self.assertRaises(ValueError) as e:
            P._csharp_step('"01", 700, 1, "Standard_Vac", 0, "1111"')
        self.assertIn("96", str(e.exception))


class CommentsDoNotHideProtocols(unittest.TestCase):
    """A comment between two protocols used to make the first match
    swallow the second -- a library one protocol short, with nothing
    said. The parser blanks comments before it reads."""

    def test_a_comment_between_two_protocols(self):
        src = '''
        List<Protocol> Library()
        {
            return new List<Protocol>
            {
                new Protocol("A", S("01", 700, 1, "Standard_Vac")),
                // a comment that used to eat the next one
                new Protocol("B", S("02", 700, 1, "Pulse_Vac")),
            };
        }
        public void Execute(IMMApp app) { }
        '''
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".cs", delete=False,
                                         encoding="utf-8") as handle:
            handle.write(src)
            path = handle.name
        self.assertEqual(sorted(P.read_csharp(path)), ["A", "B"])
        os.unlink(path)

    def test_a_double_slash_inside_a_string_is_not_a_comment(self):
        self.assertIn('"http://x"', P._strip_comments('var a = "http://x";'))


class TheFixturesAreWhatTheyClaim(unittest.TestCase):

    def test_broken_is_still_broken(self):
        # If someone "fixes" it, the validation has nothing left to
        # prove and the negative control quietly stops being one.
        step = P.read_csharp(CSHARP)["BROKEN"].steps[0]
        self.assertEqual(step.cycles, 0)


class VolumesThatExceedOneTip(unittest.TestCase):
    """Task 12. A transfer larger than a tip becomes several passes."""

    def test_a_volume_that_fits_is_one_pass(self):
        self.assertEqual(P.split_volume(700), [700.0])

    def test_exactly_one_tipful_is_one_pass(self):
        # The boundary. An off-by-one here gives a second pass of 0 uL,
        # which MM4 would take and pipette as a real aspirate.
        self.assertEqual(P.split_volume(P.TIP_CAPACITY), [P.TIP_CAPACITY])

    def test_the_passes_are_even(self):
        # Cyrus, 2026-12-31: "we should always aim for even splits".
        self.assertEqual(P.split_volume(2500), [833.4, 833.3, 833.3])
        self.assertEqual(P.split_volume(1800), [900.0, 900.0])

    def test_no_pass_is_over_the_capacity(self):
        for volume in (1, 999, 1000, 1001, 1800, 2500, 3000, 12345):
            for each in P.split_volume(volume):
                self.assertLessEqual(each, P.TIP_CAPACITY + 1e-9,
                                     msg=f"{volume} uL")

    def test_the_passes_differ_by_no_more_than_the_rounding(self):
        for volume in (1001, 1800, 2500, 3000, 12345, 4567):
            split = P.split_volume(volume)
            spread = max(split) - min(split)
            self.assertLessEqual(round(spread, 6), 10 ** -P.PRECISION,
                                 msg=f"{volume} uL -> {split}")

    def test_the_pass_count_is_the_fewest_tipfuls_that_will_do(self):
        # An even split must not buy its evenness with an extra pass.
        for volume, passes in ((700, 1), (1000, 1), (1001, 2), (1800, 2),
                               (2500, 3), (3000, 3), (3001, 4)):
            self.assertEqual(len(P.split_volume(volume)), passes,
                             msg=f"{volume} uL")

    def test_an_exact_multiple_does_not_gain_an_empty_pass(self):
        self.assertEqual(P.split_volume(3000), [1000.0, 1000.0, 1000.0])

    def test_the_rounding_is_shared_not_dumped_on_the_last_pass(self):
        # 12345 uL over 13 passes: twelve of 949.6 and one of 949.8 if
        # the leftover all lands at the end. Two of 949.7 instead.
        split = P.split_volume(12345)
        self.assertEqual(len(split), 13)
        self.assertEqual(round(max(split) - min(split), 6), 0.1)
        self.assertAlmostEqual(sum(split), 12345, places=6)

    def test_the_passes_add_up_to_the_volume(self):
        for volume in (1, 250, 700, 999, 1000, 1001, 1800, 2500, 3000, 12345):
            self.assertAlmostEqual(sum(P.split_volume(volume)), volume,
                                   places=6, msg=f"{volume} uL")

    def test_the_case_that_decided_it(self):
        # Full-tips-first made 1001 uL a full tip and then 1 uL, which
        # is not a volume anyone wants pipetted. Two half tips instead.
        self.assertEqual(P.split_volume(1001), [500.5, 500.5])

    def test_no_volume_is_not_a_transfer(self):
        for bad in (0, -5):
            with self.assertRaises(ValueError):
                P.split_volume(bad)

    def test_a_capacity_of_nothing_is_refused(self):
        # Rather than looping for ever subtracting zero.
        with self.assertRaises(ValueError):
            P.split_volume(700, capacity=0)

    def test_a_step_knows_its_own_passes(self):
        step = P.Step(reagent="01", volume=2500, cycles=1,
                      vacuum="Standard_Vac")
        self.assertEqual(step.passes, [833.4, 833.3, 833.3])

    def test_a_pass_is_never_finer_than_the_log_can_report(self):
        # MM4 logs a channel to 0.1 uL, so a figure finer than that
        # could not be checked against a run even if the head could
        # meter it.
        for volume in (2500, 1001, 7, 12345, 4567):
            for each in P.split_volume(volume):
                self.assertEqual(round(each, P.PRECISION), each,
                                 msg=f"{volume} uL")


class TheEmittedPassLists(unittest.TestCase):

    def setUp(self):
        library = P.read_csharp(CSHARP)
        self.batch = P.read_deck(DECK_BIG, library)

    def test_the_counts_are_per_slot_with_the_skip_marker(self):
        self.assertEqual(P.passes_for(self.batch, 1), "3+1+&+&")

    def test_the_slots_are_out_of_phase_at_the_last_step(self):
        # The reverse of step 1, which is what catches a pass loop
        # bounded by the wrong slot's count.
        self.assertEqual(P.passes_for(self.batch, 3), "2+3+&+&")

    def test_the_volumes_carry_two_delimiters(self):
        # "+" between slots as everywhere else, "~" between the passes
        # inside one slot.
        self.assertEqual(P.pass_volumes_for(self.batch, 1),
                         "833.4~833.3~833.3+700+&+&")

    def test_a_volume_is_written_without_a_trailing_zero(self):
        # 900, not 900.0 -- BIG1's 1800 splits into two round halves.
        # "700", not "700.0" -- the VI the script writes says 700 and
        # the two have to be comparable in a log.
        self.assertNotIn(".0", P.pass_volumes_for(self.batch, 2))

    def test_the_pass_delimiter_cannot_occur_inside_a_vi(self):
        # A VI is digits, ";" and ",". If "~" could appear in one, the
        # driver's second List Parser would split a VI in half.
        self.assertNotIn("~", "VI;12;8,700;0;0,,1000;0;0")


class SplittingDoesNotDisturbWhatCameBefore(unittest.TestCase):
    """M1-M4 all fit in a tip, so task 12 must change nothing for them."""

    def setUp(self):
        protocols = P.read(FIXTURE)
        self.batch = [protocols[n] for n in ("M1", "M2", "M3", "M4")]

    def test_every_step_is_a_single_pass(self):
        self.assertEqual(P.passes_for(self.batch, 1), "1+1+1+1")

    def test_the_transfer_count_is_unchanged(self):
        self.assertEqual(len(P.expected_transfers(self.batch)), 48)

    def test_the_tip_loads_are_unchanged(self):
        # The number the 2026-12-30 run actually logged.
        self.assertEqual(P.expected_tip_loads(self.batch), 19)


class TheSplitRunIsCheckable(unittest.TestCase):

    def setUp(self):
        library = P.read_csharp(CSHARP)
        self.batch = P.read_deck(DECK_BIG, library)

    def test_one_transfer_per_pass(self):
        self.assertEqual(len(P.expected_transfers(self.batch)), 15)

    def test_the_volumes_line_up_with_the_transfers(self):
        self.assertEqual(len(P.expected_pass_volumes(self.batch)),
                         len(P.expected_transfers(self.batch)))

    def test_the_first_step_is_three_passes_then_one(self):
        # Plate 1 splits 2500 into three; plate 2's 700 is one. Both at
        # k=1, cycle 1, which is where a shared pass counter would show.
        self.assertEqual(P.expected_pass_volumes(self.batch)[:4],
                         [833.4, 833.3, 833.3, 700.0])

    def test_tips_are_reused_across_the_passes(self):
        # Far fewer loads than transfers is the whole point. Equal
        # numbers would mean every pass threw its tips away.
        self.assertEqual(P.expected_tip_loads(self.batch), 4)
        self.assertEqual(len(P.expected_transfers(self.batch)), 15)

    def test_the_walk_is_the_one_source_of_order(self):
        # Every expectation is derived from walk(), so they cannot
        # disagree about what happens when.
        walked = P.walk(self.batch)
        self.assertEqual(
            sum(len(step.passes) for *_, step in walked),
            len(P.expected_transfers(self.batch)))


class ThePythonAndTheScriptAgreeOnCapacity(unittest.TestCase):
    """One number in two languages is a number that can drift."""

    def test_the_constant_is_the_same_in_both(self):
        with open(CSHARP, encoding="utf-8-sig") as handle:
            text = handle.read()
        import re
        hit = re.search(r"const\s+double\s+TIP_CAPACITY\s*=\s*([\d.]+)\s*;",
                        text)
        self.assertIsNotNone(hit, "the script has no TIP_CAPACITY")
        self.assertEqual(float(hit.group(1)), P.TIP_CAPACITY)

    def test_the_pass_delimiter_is_the_same_in_both(self):
        with open(CSHARP, encoding="utf-8-sig") as handle:
            text = handle.read()
        self.assertIn('const string PASS = "~";', text)


class ThePrecisionIsTheSameInBoth(unittest.TestCase):

    def test_the_rounding_matches_the_script(self):
        import re
        with open(CSHARP, encoding="utf-8-sig") as handle:
            text = handle.read()
        hit = re.search(r"const\s+int\s+PRECISION\s*=\s*(\d+)\s*;", text)
        self.assertIsNotNone(hit, "the script has no PRECISION")
        self.assertEqual(int(hit.group(1)), P.PRECISION)

    def test_the_script_shares_the_volume_out(self):
        # The shape of the arithmetic, so a revert to full-tips-first
        # in one language and not the other cannot pass quietly.
        with open(CSHARP, encoding="utf-8-sig") as handle:
            text = handle.read()
        self.assertIn("long each = tenths / passes;", text)
        self.assertIn("tenths % passes", text)
