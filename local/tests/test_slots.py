"""Slot-based parallelisation -- Cyrus's task 11 design, 2026-12-30.

Four plates take turns without queueing: a slot that is vacuuming is
*skipped*, not waited for, so it holds up only itself.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", "..", "mm4-agent", "tools"))

import slots as slotlib
from slots import (ACTIVE, IDLE, Slot, everything_waiting, format_field,
                   next_slot, parse_field, read_slots, schedule)


def _write(body):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8", newline="\n")
    handle.write(body)
    handle.close()
    return handle.name


_GOOD = ("Plates=RPC_1+RPC_2+RPC_3+&\n"
         "Protocols=Standard_Vac+Standard_Vac+pulse1min_Vac+&\n"
         "Channels=" + "1" * 96 + "+" + "0" * 96 + "+"
         + "1" * 24 + "0" * 72 + "+&\n")


class CyrusListConventions(unittest.TestCase):
    """``+`` separates; ``&`` holds a position open rather than dropping it."""

    def test_an_ampersand_is_an_empty_position_not_a_missing_one(self):
        self.assertEqual(parse_field("a+&+c"), ["a", "", "c"])
        self.assertEqual(len(parse_field("a+&+c")), 3)

    def test_it_round_trips(self):
        self.assertEqual(format_field(parse_field("a+&+c")), "a+&+c")

    def test_a_single_value_is_a_list_of_one(self):
        self.assertEqual(parse_field("only"), ["only"])


class ReadingTheMockInput(unittest.TestCase):

    def setUp(self):
        self.slots = read_slots(_write(_GOOD))

    def test_the_held_open_position_is_still_a_slot(self):
        # Dropping it would renumber slot 3, and the submethod names are
        # numbered, so the wrong vacuum would run.
        self.assertEqual(len(self.slots), 4)
        self.assertTrue(self.slots[3].empty)

    def test_each_slot_has_its_own_status_variable(self):
        self.assertEqual([s.status_variable for s in self.slots],
                         ["VacStatus0", "VacStatus1", "VacStatus2",
                          "VacStatus3"])

    def test_the_submethod_is_built_from_protocol_and_slot(self):
        self.assertEqual(self.slots[0].submethod, "Standard_Vac0")
        self.assertEqual(self.slots[2].submethod, "pulse1min_Vac2")

    def test_an_empty_slot_has_no_submethod(self):
        with self.assertRaises(ValueError):
            _ = self.slots[3].submethod

    def test_channels_are_counted_not_guessed(self):
        self.assertEqual(self.slots[0].wells, 96)
        self.assertEqual(self.slots[1].wells, 0)
        self.assertEqual(self.slots[2].wells, 24)

    def test_lists_of_different_lengths_are_refused(self):
        with self.assertRaises(ValueError) as caught:
            read_slots(_write("Plates=a+b\nProtocols=Standard_Vac\n"
                              "Channels=" + "1" * 96 + "\n"))
        self.assertIn("different lengths", str(caught.exception))

    def test_a_missing_field_is_refused(self):
        with self.assertRaises(ValueError):
            read_slots(_write("Plates=a\nProtocols=Standard_Vac\n"))

    def test_more_than_four_positions_is_refused(self):
        body = ("Plates=" + "+".join("p" * 1 for _ in range(5)) + "\n"
                "Protocols=" + "+".join(["Standard_Vac"] * 5) + "\n"
                "Channels=" + "+".join(["1" * 96] * 5) + "\n")
        with self.assertRaises(ValueError) as caught:
            read_slots(_write(body))
        self.assertIn("4 slots", str(caught.exception))

    def test_an_unknown_protocol_is_refused(self):
        slot = Slot(index=0, plate="p", protocol="Vac", channels="")
        with self.assertRaises(ValueError):
            _ = slot.submethod


class ASlotHoldsUpOnlyItself(unittest.TestCase):
    """The point of the whole design."""

    def setUp(self):
        self.slots = read_slots(_write(_GOOD))

    def test_with_nothing_running_the_first_slot_starts(self):
        self.assertEqual(next_slot(self.slots, {}).index, 0)

    def test_an_active_slot_is_SKIPPED_not_waited_for(self):
        chosen = next_slot(self.slots, {"VacStatus0": ACTIVE})
        self.assertEqual(chosen.index, 1)

    def test_it_keeps_skipping(self):
        status = {"VacStatus0": ACTIVE, "VacStatus1": ACTIVE}
        self.assertEqual(next_slot(self.slots, status).index, 2)

    def test_an_empty_slot_is_never_started(self):
        status = {f"VacStatus{i}": ACTIVE for i in range(3)}
        self.assertIsNone(next_slot(self.slots, status))

    def test_a_finished_slot_is_not_started_again(self):
        self.assertEqual(next_slot(self.slots, {}, done={0}).index, 1)

    def test_idle_is_startable(self):
        self.assertEqual(next_slot(self.slots, {"VacStatus0": IDLE}).index, 0)

    def test_waiting_happens_only_when_everything_outstanding_is_active(self):
        self.assertFalse(everything_waiting(self.slots, {}))
        busy = {f"VacStatus{i}": ACTIVE for i in range(3)}
        self.assertTrue(everything_waiting(self.slots, busy))

    def test_nothing_outstanding_is_not_waiting(self):
        self.assertFalse(everything_waiting(self.slots, {}, done={0, 1, 2}))


class TheNegativeControl(unittest.TestCase):
    """A run matching the serial schedule has parallelised nothing."""

    def test_the_serial_order_skips_the_empty_slot(self):
        self.assertEqual(schedule(read_slots(_write(_GOOD))), [0, 1, 2])

    def test_the_serial_order_is_what_a_failed_run_looks_like(self):
        # If the log shows each vacuum finishing before the next begins, in
        # exactly this order, the driver queued instead of overlapping.
        self.assertEqual(len(schedule(read_slots(_write(_GOOD)))), 3)


if __name__ == "__main__":
    unittest.main()
