"""Tests for the MM4 helper. No MM4 install needed: nothing here talks to it.

    python -m unittest discover -s local/tests

The worklist tests check our writer and reader against the examples printed in
Dynamic Devices' own "Method Manager 4: VVP Data In", so the format is pinned
to the vendor's document rather than to what we assumed it meant.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mm4_helper import mm4state                                      # noqa: E402
from mm4_helper.actions import ACTIONS, ActionError, Helper          # noqa: E402
from mm4_helper.checks import GAP, OK, PROBLEM, run_checks           # noqa: E402
from mm4_helper.config import Config                                 # noqa: E402
from mm4_helper.readiness import readiness                           # noqa: E402
from mm4_helper.worklist import Head, Worklist, WorklistError        # noqa: E402

# The Aspirate/Dispense input file printed in the vendor document, as its own
# screenshot of Notepad shows it (trailing commas and all: Excel wrote a 14th,
# empty column, which MM4 ignores).
VENDOR_VI_CSV = (
    "VI;12;8,1,2,3,4,5,6,7,8,9,10,11,12,\r\n"
    "A,20,25,0,0,0,0,0,0,0,0,0,0,\r\n"
    "B,20,25,0,0,0,0,0,0,0,0,0,0,\r\n"
    "C,20,25,0,0,0,0,0,0,0,0,0,0,\r\n"
    "D,18,25,0,0,0,54,0,0,0,0,0,0,\r\n"
    "E,20,25,0,0,0,0,0,78,5,5,5,0,\r\n"
    "F,18,25,0,0,0,0,0,0,0,0,0,0,\r\n"
    "G,20,25,0,0,0,0,0,0,0,0,0,0,\r\n"
    "H,20,25,0,0,0,0,0,0,0,0,0,0,\r\n"
)

# The multi-destination, multi-plate Multi-Dispense example from the same
# document (MM4 1.4.7545 and later).
VENDOR_VMDI_A01 = "dst_01:A01;20|A02;25|dst_02:A01;30|dst_03:A01;25"


def simple_spec(**over):
    spec = {
        "kind": "aspirate",
        "name": "water into column 1",
        "plate": "src_plate",
        "head": {"columns": 12, "rows": 8},
        "channels": [{"channel": f"{row}01", "volume_ul": 20} for row in "ABCDEFGH"],
    }
    spec.update(over)
    return spec


LIMITS = {
    "tip_capacity_ul": 50,
    "plates": {"src_plate": {"rows": 8, "columns": 12, "well_volume_ul": 300}},
}


class WorklistFormat(unittest.TestCase):
    def test_reads_the_vendor_example(self):
        """The grid in the vendor's own file comes back as the channels it shows."""
        worklist = Worklist.parse_csv(VENDOR_VI_CSV, "aspirate")
        volumes = {c.name: c.volume_ul for c in worklist.channels}
        self.assertEqual(worklist.head, Head(12, 8))
        self.assertEqual(volumes["A01"], 20)
        self.assertEqual(volumes["D01"], 18)
        self.assertEqual(volumes["D06"], 54)
        self.assertEqual(volumes["E08"], 78)
        self.assertEqual([volumes[f"E{c:02d}"] for c in (9, 10, 11)], [5, 5, 5])
        # Zeros are channels that do nothing, so they are not instructions.
        self.assertNotIn("A03", volumes)
        # Columns 1 and 2 of all eight rows, plus D06, E08, E09, E10 and E11.
        self.assertEqual(len(worklist.channels), 8 * 2 + 5)

    def test_writes_what_the_vendor_example_says(self):
        """Our file and the vendor's read back the same, ignoring their spare column."""
        theirs = Worklist.parse_csv(VENDOR_VI_CSV, "aspirate")
        ours = Worklist(kind="aspirate", head=theirs.head, channels=theirs.channels)
        text = ours.to_csv()
        self.assertTrue(text.startswith("VI;12;8,1,2,3,4,5,6,7,8,9,10,11,12\r\n"))
        self.assertIn("D,18,25,0,0,0,54,0,0,0,0,0,0\r\n", text)
        self.assertEqual(
            {(c.name, c.volume_ul) for c in Worklist.parse_csv(text, "aspirate").channels},
            {(c.name, c.volume_ul) for c in theirs.channels})

    def test_method_variable_is_one_row_major_line(self):
        worklist = Worklist.from_spec(simple_spec())
        line = worklist.to_method_variable()
        self.assertEqual(len(line.split(",")), 1 + 96)
        self.assertTrue(line.startswith("VI;12;8,20,0,"))      # A01 then A02
        self.assertNotIn("\n", line)

    def test_air_gaps_are_written_only_when_set(self):
        plain = Worklist.from_spec(simple_spec(
            channels=[{"channel": "A01", "volume_ul": 20}]))
        self.assertIn(",20,", plain.to_method_variable())

        gaps = Worklist.from_spec(simple_spec(
            channels=[{"channel": "A01", "volume_ul": 20, "trail_air_gap_ul": 5}]))
        # Lead air gap keeps its place so the trailing one lands in its own field.
        self.assertIn("20;0;5", gaps.to_method_variable())

    def test_multi_dispense_destinations_and_plates(self):
        worklist = Worklist.from_spec({
            "kind": "multi_dispense",
            "head": {"columns": 12, "rows": 8},
            "channels": [{"channel": "A01", "dispenses": [
                {"plate": "dst_01", "well": "A01", "volume_ul": 20},
                {"well": "A02", "volume_ul": 25},
                {"plate": "dst_02", "well": "A01", "volume_ul": 30},
                {"plate": "dst_03", "well": "A01", "volume_ul": 25},
            ]}],
        })
        self.assertEqual(worklist.channels[0].render("VMDI"), VENDOR_VMDI_A01)
        self.assertTrue(worklist.to_csv().startswith("VMDI;12;8,"))

    def test_reads_the_vendor_multi_dispense_cell(self):
        """Including the spaces the vendor's own screenshots show."""
        row = ["A", "A01; 10.0 |B01;5.0"] + [""] * 11
        csv = "\r\n".join([",".join(["VMDI;12;8"] + [str(i) for i in range(1, 13)]),
                           ",".join(row)] + [",".join([r] + [""] * 12) for r in "BCDEFGH"])
        channel = Worklist.parse_csv(csv, "multi_dispense").channels[0]
        self.assertEqual(channel.name, "A01")
        self.assertEqual([(d.well, d.volume_ul, d.plate) for d in channel.dispenses],
                         [("A01", 10.0, None), ("B01", 5.0, None)])

    def test_channel_names_are_normalised(self):
        worklist = Worklist.from_spec(simple_spec(channels=[{"channel": "a1", "volume_ul": 5}]))
        self.assertEqual(worklist.channels[0].name, "A01")

    def test_rejects_what_mm4_would_reject(self):
        for bad, why in [
            ({"kind": "teleport"}, "unknown command"),
            (simple_spec(channels=[{"channel": "Z09", "volume_ul": 5}]), "channel off the head"),
            (simple_spec(channels=[{"channel": "A01", "volume_ul": -5}]), "negative volume"),
            (simple_spec(channels=[{"channel": "A01", "volume_ul": "soon"}]), "volume that is not a number"),
            (simple_spec(channels=[{"channel": "A01", "volume_ul": 5},
                                   {"channel": "A01", "volume_ul": 6}]), "channel twice"),
            (simple_spec(channels=[]), "no channels"),
            ({"kind": "multi_dispense", "head": {"columns": 12, "rows": 8},
              "channels": [{"channel": "A01", "dispenses": [
                  {"well": "A01", "volume_ul": 5, "plate": "a:b"}]}]}, "separator in a plate name"),
        ]:
            with self.subTest(why=why):
                with self.assertRaises(WorklistError):
                    Worklist.from_spec(bad)

    def test_a_384_head_works_too(self):
        worklist = Worklist.from_spec(simple_spec(
            head={"columns": 24, "rows": 16},
            channels=[{"channel": "P24", "volume_ul": 9}]))
        self.assertEqual(worklist.a1, "VI;24;16")
        self.assertEqual(len(worklist.to_method_variable().split(",")), 1 + 384)
        self.assertEqual(Worklist.parse_csv(worklist.to_csv(), "aspirate").channels[0].name, "P24")


class Checks(unittest.TestCase):
    def check(self, spec, limits=LIMITS, name=None):
        worklist = Worklist.from_spec(spec)
        checks = run_checks(worklist, worklist.to_csv(), limits)
        return {c.name: c for c in checks} if name is None else {c.name: c for c in checks}[name]

    def test_a_sound_worklist_passes(self):
        results = self.check(simple_spec())
        self.assertEqual([c.status for c in results.values()], [OK] * len(results))
        self.assertEqual(results["round_trip"].data["channels"], 8)

    def test_over_tip_capacity_is_a_problem(self):
        result = self.check(
            simple_spec(channels=[{"channel": "A01", "volume_ul": 45, "trail_air_gap_ul": 10}]),
            name="tip_capacity")
        self.assertEqual(result.status, PROBLEM)
        self.assertEqual(result.data["channels"], [("A01", 55.0)])

    def test_unknown_tip_is_a_gap_not_a_pass(self):
        result = self.check(simple_spec(), limits={}, name="tip_capacity")
        self.assertEqual(result.status, GAP)

    def test_overfilled_well_is_a_problem(self):
        result = self.check(
            simple_spec(channels=[{"channel": "A01", "volume_ul": 400}]),
            limits={"tip_capacity_ul": 1000,
                    "plates": {"src_plate": {"rows": 8, "columns": 12, "well_volume_ul": 300}}},
            name="well_volumes")
        self.assertEqual(result.status, PROBLEM)

    def test_offsets_are_counted_the_way_mm4_moves_the_head(self):
        """A01 reaching B02 is one column and one row of head movement."""
        result = self.check({
            "kind": "multi_dispense",
            "plate": "dst",
            "head": {"columns": 12, "rows": 8},
            "channels": [
                {"channel": "A01", "dispenses": [{"well": "B02", "volume_ul": 5}]},
                {"channel": "C03", "dispenses": [{"well": "D04", "volume_ul": 5}]},   # same offset
                {"channel": "H12", "dispenses": [{"well": "A01", "volume_ul": 5}]},   # another
            ]},
            limits={"tip_capacity_ul": 50,
                    "plates": {"dst": {"rows": 8, "columns": 12, "well_volume_ul": 300}}},
            name="head_offsets")
        self.assertEqual(result.status, OK)
        self.assertEqual(result.data, {"offsets": 2, "dispenses": 3, "busiest_offset": (1, 1)})

    def test_destination_off_the_plate_is_a_problem(self):
        result = self.check({
            "kind": "multi_dispense",
            "plate": "dst",
            "head": {"columns": 12, "rows": 8},
            "channels": [{"channel": "A01", "dispenses": [{"well": "A12", "volume_ul": 5}]}]},
            limits={"plates": {"dst": {"rows": 4, "columns": 6, "well_volume_ul": 300}}},
            name="destinations")
        self.assertEqual(result.status, PROBLEM)

    def test_round_trip_catches_a_mangled_file(self):
        worklist = Worklist.from_spec(simple_spec())
        broken = worklist.to_csv().replace("D,20", "D,2O")      # a letter O, as a person might type
        checks = {c.name: c for c in run_checks(worklist, broken, LIMITS)}
        self.assertEqual(checks["round_trip"].status, PROBLEM)


class Readiness(unittest.TestCase):
    def test_a_complete_spec_is_ready(self):
        state = readiness(simple_spec(), LIMITS)
        self.assertTrue(state["ready"])
        self.assertEqual(state["missing"], [])
        self.assertEqual(state["worklist"]["channels_instructed"], 8)

    def test_missing_tip_blocks_the_check_but_not_the_file(self):
        state = readiness(simple_spec(), {})
        self.assertFalse(state["ready"])
        self.assertTrue(state["can_write"])
        fields = {m["field"]: m for m in state["missing"]}
        self.assertEqual(fields["tip_capacity_ul"]["kind"], "for_checks")
        self.assertTrue(fields["tip_capacity_ul"]["suggestions"])
        self.assertIn("plates.src_plate", fields)

    def test_missing_command_and_head_block_the_file(self):
        """Both decide cell A1, and MM4 rejects a file whose A1 is wrong."""
        state = readiness({"channels": [{"channel": "A01", "volume_ul": 5}]}, LIMITS)
        self.assertFalse(state["can_write"])
        self.assertEqual([m["field"] for m in state["missing"] if m["kind"] == "required"],
                         ["kind", "head"])

    def test_several_destination_plates_mention_the_mm4_build(self):
        state = readiness({
            "kind": "multi_dispense",
            "head": {"columns": 12, "rows": 8},
            "channels": [{"channel": "A01", "dispenses": [
                {"plate": "dst_01", "well": "A01", "volume_ul": 5},
                {"plate": "dst_02", "well": "A01", "volume_ul": 5}]}]}, LIMITS)
        self.assertTrue(any("1.4.7545" in note for note in state["notes"]))


class Actions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        work = Path(self.tmp.name)
        self.helper = Helper(Config(
            mm4_exe=work / "nowhere" / "MethodManager.DX.exe",
            mm4_data=work / "nowhere",
            worklist_out=work / "out",
            work_dir=work))
        self.addCleanup(self.tmp.cleanup)

    def test_health_says_mm4_is_absent_without_pretending_otherwise(self):
        health = self.helper.health()
        self.assertFalse(health["installed"])
        self.assertIn("No MM4 at", health["reason"])
        self.assertFalse(health["mm4"]["reachable"])
        self.assertEqual(health["workspaces"], [])
        self.assertEqual(set(health["actions"]), set(ACTIONS))

    def test_create_writes_one_file_in_its_own_folder(self):
        record = self.helper.create_worklist(simple_spec(), LIMITS)
        path = Path(record["path"])
        self.assertEqual(path.parent, self.helper.config.worklist_out)
        with path.open(encoding="utf-8", newline="") as handle:
            self.assertEqual(handle.read(), record["csv"])
        self.assertIn("\r\n", record["csv"])      # Notepad, which the vendor asks people to edit it in
        self.assertEqual(record["problems"], 0)
        self.assertEqual(record["code"], "VI;12;8")
        self.assertIn("this helper does not start anything", record["how_to_load"])
        self.assertEqual(self.helper.get_worklist(record["worklist_id"])["name"], record["name"])
        self.assertEqual(len(self.helper.list_worklists()["worklists"]), 1)

    def test_a_name_cannot_escape_the_output_folder(self):
        record = self.helper.create_worklist(simple_spec(name=r"../../etc/passwd"), LIMITS)
        self.assertEqual(Path(record["path"]).parent, self.helper.config.worklist_out)

    def test_create_refuses_a_spec_that_is_missing_the_command(self):
        with self.assertRaises(ActionError):
            self.helper.create_worklist({"channels": [{"channel": "A01", "volume_ul": 5}]}, LIMITS)

    def test_create_still_writes_when_only_the_checks_lack_information(self):
        record = self.helper.create_worklist(simple_spec(), {})
        self.assertEqual(record["problems"], 0)
        self.assertGreater(record["gaps"], 0)
        self.assertIn("not an MM4 simulation", record["checked_by"])

    def test_unknown_worklist_id(self):
        with self.assertRaises(ActionError):
            self.helper.get_worklist("nope")


class State(unittest.TestCase):
    def test_flags_are_read_the_way_the_vendor_document_defines_them(self):
        # Workspace loaded + Test mode + devices ready.
        self.assertEqual(mm4state.describe(0x0001 | 0x0002 | 0x0080),
                         ["workspace loaded", "Test mode, not execute mode", "devices ready"])

    def test_nothing_there_is_reported_as_nothing_there(self):
        state = mm4state.application_state("127.0.0.1", 9, timeout=0.3)
        self.assertFalse(state["reachable"])
        self.assertIn("No MM4 TCP server", state["reason"])


class Server(unittest.TestCase):
    """The routes, over a real socket on the loopback interface."""

    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer                 # noqa: PLC0415
        from mm4_helper.server import HelperHandler                 # noqa: PLC0415

        cls.tmp = tempfile.TemporaryDirectory()
        work = Path(cls.tmp.name)
        HelperHandler.helper = Helper(Config(
            mm4_exe=work / "nowhere.exe", mm4_data=work / "nowhere",
            worklist_out=work / "out", work_dir=work))
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), HelperHandler)
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]
        Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def get(self, path, headers=None):
        request = urllib.request.Request(self.base + path, headers=headers or {})
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.load(response)

    def post(self, path, payload):
        request = urllib.request.Request(
            self.base + path, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.load(response)

    def test_health_and_actions(self):
        self.assertEqual(self.get("/health")[1]["helper"], "mm4-helper")
        self.assertEqual(set(self.get("/actions")[1]["actions"]), set(ACTIONS))

    def test_check_then_create_then_read_back(self):
        self.assertTrue(self.post("/actions/check_spec", {"spec": simple_spec(), "limits": LIMITS})[1]["ready"])
        record = self.post("/actions/create_worklist", {"spec": simple_spec(), "limits": LIMITS})[1]
        self.assertEqual(self.get("/worklists/" + record["worklist_id"])[1]["code"], "VI;12;8")
        self.assertEqual(len(self.get("/worklists")[1]["worklists"]), 1)

    def test_there_is_no_action_that_runs_anything(self):
        for name in ("start_method", "run", "stop_method", "set_variable"):
            with self.subTest(action=name), self.assertRaises(urllib.error.HTTPError) as caught:
                self.post("/actions/" + name, {"spec": simple_spec()})
            self.assertEqual(caught.exception.code, 404)

    def test_another_site_is_refused(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get("/health", {"Origin": "https://example.com"})
        self.assertEqual(caught.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
