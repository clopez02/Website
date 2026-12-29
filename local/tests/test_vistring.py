"""The VI string format, against the vendor's own documented example."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..",
                                "mm4-agent", "tools"))

import vistring  # noqa: E402
from vistring import vi_string, check_capacity, check_order, WELLS_96  # noqa: E402


class TheWellOrder(unittest.TestCase):
    def test_it_is_row_major_as_the_deck_shows(self):
        """Slide 23 labels successive groups A01, A02, A03, A04."""
        self.assertEqual(WELLS_96[:4], ["A01", "A02", "A03", "A04"])

    def test_it_is_not_the_order_the_log_prints(self):
        """The log prints A01, B01, C01 ... Confusing the two silently
        misplaces 88 of 96 volumes, so this difference is load-bearing."""
        self.assertNotEqual(WELLS_96[1], "B01")

    def test_all_96_wells_once(self):
        self.assertEqual(len(WELLS_96), 96)
        self.assertEqual(len(set(WELLS_96)), 96)
        self.assertEqual(WELLS_96[-1], "H12")


class BuildingAViString(unittest.TestCase):
    def test_it_matches_the_decks_example(self):
        got = vi_string({"A01": 20.0, "A02": 25.4, "A03": 36.7, "A04": 46.7},
                        airgap_or_blowout=10, trailing_airgap=5)
        self.assertEqual(",".join(got.split(",")[:5]),
                         "VI;12;8,20;10;5,25.4;10;5,36.7;10;5,46.7;10;5")

    def test_the_header_is_columns_then_rows(self):
        self.assertEqual(vi_string({}).split(",")[0], "VI;12;8")

    def test_every_well_is_carried_even_when_not_asked_for(self):
        """A VI string has no way to leave a well out; absent means zero."""
        got = vi_string({"H12": 5.0})
        self.assertEqual(len(got.split(",")), 97)
        self.assertEqual(got.split(",")[-1], "5;0;0")
        self.assertEqual(got.split(",")[1], "0;0;0")

    def test_the_residual_field_is_left_out_by_default(self):
        self.assertEqual(vi_string({"A01": 1.0}).split(",")[1].count(";"), 2)

    def test_but_can_be_added(self):
        self.assertEqual(vi_string({"A01": 1.0}, residual=1.25).split(",")[1],
                         "1;0;0;1.25")

    def test_a_well_that_is_not_on_a_96_plate_is_refused(self):
        with self.assertRaises(KeyError) as e:
            vi_string({"A1": 10.0})
        self.assertIn("A01", str(e.exception))


class TipCapacity(unittest.TestCase):
    """MM4 counts the air gaps toward the tip's maximum."""

    def test_a_full_tip_plus_air_gaps_is_refused(self):
        with self.assertRaises(ValueError) as e:
            check_capacity({"A07": 100.0}, tip_max_ul=100.0,
                           airgap_or_blowout=10, trailing_airgap=5)
        self.assertIn("A07", str(e.exception))
        self.assertIn("85", str(e.exception))

    def test_what_is_left_after_the_air_gaps_is_allowed(self):
        check_capacity({"A07": 85.0}, tip_max_ul=100.0,
                       airgap_or_blowout=10, trailing_airgap=5)

    def test_it_names_the_worst_offenders(self):
        with self.assertRaises(ValueError) as e:
            check_capacity({"A01": 90.0, "B01": 200.0}, tip_max_ul=100.0)
        self.assertIn("B01 200 uL", str(e.exception))


class ComparingARunWithAWorklist(unittest.TestCase):
    def test_a_match_is_silent(self):
        self.assertEqual(check_order({"A01": 7.6}, {"A01": 7.6}), [])

    def test_a_wrong_volume_names_the_well(self):
        self.assertEqual(check_order({"A01": 7.5}, {"A01": 7.6}),
                         ["A01: asked 7.6 uL, the run moved 7.5 uL"])

    def test_a_well_that_did_not_move_is_caught(self):
        self.assertIn("did not move", check_order({}, {"C04": 3.0})[0])

    def test_a_well_asked_for_zero_and_not_moved_is_fine(self):
        self.assertEqual(check_order({}, {"C04": 0.0}), [])

    def test_a_swapped_order_shows_as_many_wrong_wells(self):
        asked = {w: float(i) for i, w in enumerate(WELLS_96)}
        shifted = {w: float(i + 1) for i, w in enumerate(WELLS_96)}
        self.assertEqual(len(check_order(shifted, asked)), 96)


class FromAPlatePickersBits(unittest.TestCase):
    """The plate picker returns one character per well. Getting the order
    wrong here is the silent 88-of-96 error from lesson 06."""

    def test_the_second_character_is_a02_not_b01(self):
        # Landscape: A01, A02 ... A12, B01. Cyrus's example, "0100...0" for A2.
        self.assertEqual(vistring.bits_for(["A02"])[:3], "010")

    def test_b01_is_the_thirteenth_character(self):
        bits = vistring.bits_for(["B01"])
        self.assertEqual(bits.index("1"), 12)

    def test_bits_and_names_round_trip(self):
        picked = ["A01", "A12", "B01", "H12"]
        bits = vistring.bits_for(picked)
        back = [w for w, b in zip(vistring.WELLS_96, bits) if b == "1"]
        self.assertEqual(back, picked)

    def test_an_unknown_well_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            vistring.bits_for(["A13"])
        self.assertIn("A13", str(caught.exception))

    def test_a_picked_well_carries_the_volume_and_the_rest_are_zero(self):
        bits = vistring.bits_for(["A02"])
        vi = vistring.from_bits(bits, 40, airgap_or_blowout=10,
                                trailing_airgap=5)
        groups = vi.split(",")
        self.assertEqual(groups[0], "VI;12;8")
        self.assertEqual(groups[2], "40;10;5")      # A02
        self.assertEqual(groups[1], "0;10;5")       # A01
        self.assertEqual(len(groups), 97)

    def test_the_wrong_number_of_characters_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            vistring.from_bits("101", 40, airgap_or_blowout=10,
                               trailing_airgap=5)
        self.assertIn("3 characters for 96 wells", str(caught.exception))

    def test_a_character_that_is_not_0_or_1_is_refused(self):
        with self.assertRaises(ValueError):
            vistring.from_bits("x" + "0" * 95, 40, airgap_or_blowout=10,
                               trailing_airgap=5)

    def test_it_agrees_with_building_the_volumes_by_hand(self):
        picked = ["A01", "C05", "H12"]
        by_hand = {w: (25.0 if w in picked else 0.0) for w in vistring.WELLS_96}
        self.assertEqual(
            vistring.from_bits(vistring.bits_for(picked), 25,
                               airgap_or_blowout=10, trailing_airgap=5),
            vistring.vi_string(by_hand, airgap_or_blowout=10,
                               trailing_airgap=5))


class PortraitAndLandscape(unittest.TestCase):
    """MM4 assigns landscape; most scientists assign portrait. A portrait
    string handed to MM4 unchanged pipettes the wrong wells without erroring."""

    def test_portrait_counts_down_the_column_first(self):
        self.assertEqual(vistring.WELLS_96_PORTRAIT[:3], ["A01", "B01", "C01"])

    def test_landscape_counts_across_the_row_first(self):
        self.assertEqual(vistring.WELLS_96[:3], ["A01", "A02", "A03"])

    def test_the_second_well_differs_between_the_two(self):
        # Exactly the confusion: position 2 is B01 to a scientist, A02 to MM4.
        self.assertNotEqual(vistring.WELLS_96[1], vistring.WELLS_96_PORTRAIT[1])

    def test_a_portrait_pick_becomes_the_right_landscape_pick(self):
        portrait = "".join("1" if w == "B01" else "0"
                           for w in vistring.WELLS_96_PORTRAIT)
        landscape = vistring.portrait_to_landscape(portrait)
        picked = [w for w, b in zip(vistring.WELLS_96, landscape) if b == "1"]
        self.assertEqual(picked, ["B01"])

    def test_reading_a_portrait_string_as_landscape_moves_the_wrong_well(self):
        # Not an error, just wrong: this is why the conversion has to be named.
        portrait = "".join("1" if w == "B01" else "0"
                           for w in vistring.WELLS_96_PORTRAIT)
        wrong = [w for w, b in zip(vistring.WELLS_96, portrait) if b == "1"]
        self.assertEqual(wrong, ["A02"])

    def test_the_corners_are_the_same_in_both(self):
        for well in ("A01", "H12"):
            self.assertEqual(vistring.WELLS_96.index(well) == 0,
                             vistring.WELLS_96_PORTRAIT.index(well) == 0)

    def test_it_round_trips(self):
        bits = vistring.bits_for(["A02", "B01", "H12"])
        self.assertEqual(
            vistring.portrait_to_landscape(vistring.landscape_to_portrait(bits)),
            bits)

    def test_a_short_string_is_refused_both_ways(self):
        for convert in (vistring.portrait_to_landscape,
                        vistring.landscape_to_portrait):
            with self.assertRaises(ValueError):
                convert("101")
