"""Static checks that catch, before a run, what task 7 only learned from one."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..",
                                "mm4-agent", "tools"))

from met import Method, Step, METHOD_DEFAULTS, TYPE_STRING, TYPE_BOOL  # noqa: E402
from methodcheck import (  # noqa: E402
    check_inherited_worktable, check_pipetting_steps, plates_named,
    plates_placed, sub_calls)
from worktable import Workspace, Placement  # noqa: E402

WS = r"C:\MethodManager4\Workspaces\LO5042"
LOGIC = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
ASP = "453a73f0-be3e-0038-26c9-a717cfa4bcfb"
RUNSUB = "4a90f3a3-434f-492a-84b6-c7ef0d34b1e4"


def aspirate(plate, wells=("A01",), key="plate"):
    """A pipetting step shaped the way the real ones are."""
    params = {key: (TYPE_STRING, plate)}
    for well in wells:
        params[well + ".volume"] = (TYPE_STRING, "1.0")
        params[well + ".enable"] = (TYPE_BOOL, "True")
    return Step("Aspirate(VVP96)", ASP, LOGIC, params)


def run_sub(filename, inherit=True):
    return Step("Run Sub", RUNSUB, LOGIC, {
        "Filename": (TYPE_STRING, filename),
        "InheritWorktable": (TYPE_BOOL, "True" if inherit else "False")})


def method(steps, placements=()):
    m = Method(steps=list(steps), properties=dict(METHOD_DEFAULTS))
    if placements:
        m.worktable_maps = [Workspace(WS).resource_map(list(placements))]
    m.settle()
    return m


class ReadingWhatAMethodNeeds(unittest.TestCase):
    def test_plate_names_are_collected(self):
        m = method([aspirate("Source_Res"), aspirate("Dest_Plate")])
        self.assertEqual(plates_named(m), {"Source_Res", "Dest_Plate"})

    def test_a_plate_named_by_a_variable_is_skipped(self):
        # What #PlateVar# will hold is not knowable without running.
        m = method([aspirate("#PlateVar#")])
        self.assertEqual(plates_named(m), set())

    def test_an_empty_plate_name_is_not_a_plate(self):
        self.assertEqual(plates_named(method([aspirate("   ")])), set())

    def test_placed_plates_come_from_the_worktable_map(self):
        m = method([], [Placement("Loc_01", "Source_Res", "Reservoir")])
        self.assertIn("Source_Res", plates_placed(m))

    def test_a_barcode_counts_as_placed(self):
        m = method([], [Placement("Loc_01", "Source_Plate", "96 Well Plate",
                                  barcode="LJ40003456")])
        self.assertIn("LJ40003456", plates_placed(m))


class ReadingRunSubCalls(unittest.TestCase):
    def test_a_call_is_its_filename_and_whether_it_inherits(self):
        m = method([run_sub(r"Submethods\A.met"),
                    run_sub(r"Submethods\B.met", inherit=False)])
        self.assertEqual(sub_calls(m),
                         [(r"Submethods\A.met", True),
                          (r"Submethods\B.met", False)])

    def test_steps_that_are_not_run_sub_are_ignored(self):
        self.assertEqual(sub_calls(method([aspirate("Source_Res")])), [])


class CheckingAnInheritedWorktable(unittest.TestCase):
    """The parent must place every plate a child that inherits it names."""

    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "Submethods"))

    def write(self, relative, m):
        path = os.path.join(self.dir, relative)
        m.write(path)
        return path

    def test_a_covered_child_is_no_problem(self):
        self.write(r"Submethods\Child.met", method([aspirate("Source_Res")]))
        parent = self.write("Parent.met", method(
            [run_sub(r"Submethods\Child.met")],
            [Placement("Loc_01", "Source_Res", "Reservoir")]))
        self.assertEqual(check_inherited_worktable(parent), [])

    def test_a_plate_the_parent_does_not_place_is_reported(self):
        # Exactly the failure task 7 hit, caught without starting MM4.
        self.write(r"Submethods\Child.met", method([aspirate("Source_Res")]))
        parent = self.write("Parent.met", method([run_sub(r"Submethods\Child.met")]))
        problems = check_inherited_worktable(parent)
        self.assertEqual(len(problems), 1)
        self.assertIn("Source_Res", problems[0])
        self.assertIn("Can not locate a top-most plate", problems[0])

    def test_a_child_with_its_own_worktable_is_not_checked(self):
        # InheritWorktable False means the child brings its own deck.
        self.write(r"Submethods\Child.met", method([aspirate("Source_Res")]))
        parent = self.write("Parent.met",
                            method([run_sub(r"Submethods\Child.met", inherit=False)]))
        self.assertEqual(check_inherited_worktable(parent), [])

    def test_a_missing_child_is_reported(self):
        parent = self.write("Parent.met", method([run_sub(r"Submethods\Gone.met")]))
        problems = check_inherited_worktable(parent)
        self.assertEqual(len(problems), 1)
        self.assertIn("no such method", problems[0])

    def test_every_uncovered_plate_is_named_not_just_the_first(self):
        self.write(r"Submethods\Child.met",
                   method([aspirate("Source_Res"), aspirate("Dest_Plate")]))
        parent = self.write("Parent.met", method([run_sub(r"Submethods\Child.met")]))
        problems = check_inherited_worktable(parent)
        self.assertEqual(len(problems), 2)


if __name__ == "__main__":
    unittest.main()


class CheckingAPipettingStepsShape(unittest.TestCase):
    """MM4 refuses to LOAD a badly shaped pipetting step, and says so only in
    its Output pane -- never in the log, never through the remote API. From
    outside it looks exactly like a method that did not run."""

    def write(self, m):
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "m.met")
        m.write(path)
        return path

    def test_a_well_formed_step_is_no_problem(self):
        path = self.write(method([aspirate("Source_Res")]))
        self.assertEqual(check_pipetting_steps(path), [])

    def test_a_step_with_no_plate_is_caught(self):
        # 'plateName' was invented; no real step uses it.
        path = self.write(method([aspirate("Source_Res", key="plateName")]))
        problems = check_pipetting_steps(path)
        self.assertTrue(any("no 'plate' or 'plateVariable'" in p for p in problems))

    def test_a_step_with_no_per_well_blocks_is_caught(self):
        path = self.write(method([aspirate("Source_Res", wells=())]))
        self.assertTrue(any("no per-well blocks" in p
                            for p in check_pipetting_steps(path)))

    def test_eight_per_well_blocks_is_fine(self):
        # A native step that moves one column has 8, and runs perfectly.
        eight = tuple(f"{row}01" for row in "ABCDEFGH")
        path = self.write(method([aspirate("Source_Res", wells=eight)]))
        self.assertEqual(check_pipetting_steps(path), [])

    def test_a_plate_from_a_variable_counts(self):
        step = aspirate("", wells=("A01",))
        step.parameters["plateVariable"] = (TYPE_STRING, "PlateVar")
        path = self.write(method([step]))
        self.assertEqual(check_pipetting_steps(path), [])

    def test_steps_that_are_not_pipetting_are_left_alone(self):
        path = self.write(method([run_sub(r"Submethods\\A.met")]))
        self.assertEqual(check_pipetting_steps(path), [])
