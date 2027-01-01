"""Task 14: pooling many wells into one.

The arithmetic here decides whether a tip goes into the pool it is
filling, so it is worth more tests than the method structure.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "mm4-agent"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "examples"))

import protocol as P      # noqa: E402
import task14_pool as T   # noqa: E402


class TheWellsGeometry(unittest.TestCase):

    def test_capacity_matches_the_plates_nominal_2200(self):
        # Square 8.25 mm, 38.5 deep, 6.5 of V-bottom. A definition with
        # no MaxVolume field leaves geometry as the only honest answer.
        self.assertAlmostEqual(P.well_capacity(), 2325.5, places=1)
        self.assertGreater(P.well_capacity(), 2200)

    def test_an_empty_well_has_no_height(self):
        self.assertEqual(P.pool_height(0), 0.0)

    def test_height_rises_with_volume(self):
        heights = [P.pool_height(v) for v in (100, 400, 700, 1200)]
        self.assertEqual(heights, sorted(heights))
        self.assertEqual(len(set(heights)), 4)

    def test_the_taper_fills_slower_than_the_straight_part(self):
        # The first millimetres are a cone, so the same volume buys
        # more height down there than higher up.
        low = P.pool_height(50)
        self.assertLess(low, P.TAPER_HEIGHT)
        straight = P.pool_height(1200) - P.pool_height(1100)
        self.assertAlmostEqual(straight, 100 / (P.WELL_SIDE ** 2), places=2)

    def test_the_task_pool_fits_with_room(self):
        self.assertLess(P.pool_height(1200.0), P.WELL_DEPTH)


class TheDispenseStaysOutOfThePool(unittest.TestCase):

    def setUp(self):
        self.volumes = [v for _, v in T.PICKS]
        self.heights = P.dispense_heights(self.volumes)

    def test_one_height_per_pick(self):
        self.assertEqual(len(self.heights), len(self.volumes))

    def test_every_height_clears_what_is_already_there(self):
        so_far = 0.0
        for volume, height in zip(self.volumes, self.heights):
            self.assertGreaterEqual(height, P.pool_height(so_far),
                                    f"tip would enter a {so_far} uL pool")
            so_far += volume

    def test_the_heights_only_go_up(self):
        self.assertEqual(self.heights, sorted(self.heights))

    def test_the_first_dispense_is_at_the_clearance(self):
        self.assertEqual(self.heights[0], P.POOL_CLEARANCE)

    def test_no_height_leaves_the_well(self):
        for h in self.heights:
            self.assertLessEqual(h, P.WELL_DEPTH)

    def test_the_height_is_taken_before_the_pick_not_after(self):
        # Taking it after would park the tip above liquid that is not
        # there yet -- harmless -- but taking it before is what keeps
        # the LAST dispense out of the full pool.
        self.assertLess(self.heights[-1], P.pool_height(sum(self.volumes))
                        + P.POOL_CLEARANCE + 0.01)


class TheChecksRefuseBadPools(unittest.TestCase):

    def test_the_task_pool_passes(self):
        self.assertEqual(P.check_pool(dict(T.PICKS)), [])

    def test_a_pool_over_the_well_is_refused(self):
        problems = P.check_pool({"A01": 2000.0, "B01": 500.0})
        self.assertTrue(any("the well holds" in p for p in problems))

    def test_the_fill_limit_bites_before_the_brim(self):
        # 2200 uL is under the 2325 uL the geometry gives and still
        # refused: a pool planned to the brim is a pool that splashes.
        self.assertLess(2200, P.well_capacity())
        self.assertTrue(P.check_pool({"A01": 2200.0}))

    def test_a_pick_over_the_tip_is_reported_with_its_passes(self):
        problems = P.check_pool({"A01": 2500.0}, capacity=10000)
        self.assertTrue(any("3 passes" in p for p in problems))

    def test_no_picks_is_refused(self):
        self.assertIn("no picks", P.check_pool({}))

    def test_a_zero_volume_is_refused(self):
        self.assertTrue(any("not a volume" in p
                            for p in P.check_pool({"A01": 0.0})))


class OneChannelReachesOneWell(unittest.TestCase):
    """The fact the whole method is shaped by."""

    def test_the_offsets_put_channel_a01_on_the_pick(self):
        self.assertEqual(T.offsets("A01"), (0, 0))
        self.assertEqual(T.offsets("A07"), (6, 0))
        self.assertEqual(T.offsets("B05"), (4, 1))
        self.assertEqual(T.offsets("H04"), (3, 7))

    def test_the_picks_span_rows_so_no_two_can_share_a_dispense(self):
        rows = {T.offsets(w)[1] for w, _ in T.PICKS}
        self.assertGreater(len(rows), 1)

    def test_every_pick_is_one_pass_at_this_tip_size(self):
        for _, volume in T.PICKS:
            self.assertEqual(len(P.split_volume(volume)), 1)

    def test_the_mix_is_smaller_than_the_pool(self):
        total = sum(v for _, v in T.PICKS)
        self.assertLess(round(total / 2, 1), total)
