"""Tests for the local helper. No VENUS install needed: the StepMethod that
talks to the vendor software is replaced by a recorder.

    python -m unittest discover -s local/tests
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

from venus_helper.actions import ACTIONS, ActionError, Helper, _platform  # noqa: E402
from venus_helper.config import Config                              # noqa: E402
from venus_helper.methodbuild import SpecError, build               # noqa: E402
from venus_helper.publish import SCHEMA, publish, sanitize, summary  # noqa: E402


class FakeStepMethod:
    """Stands in for PyBridge's StepMethod: records calls instead of writing VENUS files."""

    TIP_MAX_UL = 50.0

    def __init__(self, name):
        self.name, self.steps, self.notes, self.calls = name, [], [], []

    def _rec(self, *call):
        self.calls.append(call)
        self.steps.append(call)

    def initialize(self):
        self._rec("initialize")

    def tip_pickup(self, rack):
        self._rec("tip_pickup", rack)

    def tip_eject(self):
        self._rec("tip_eject")

    def aspirate(self, labware, volume_ul, liquid_class=None):
        if not 0 < volume_ul <= self.TIP_MAX_UL:
            raise ValueError(f"{volume_ul} uL is outside the tip range")
        self._rec("aspirate", labware, volume_ul)

    def dispense(self, labware, volume_ul):
        self._rec("dispense", labware, volume_ul)

    def iswap(self, plate, target):
        self._rec("iswap", plate, target)

    def transfer(self, source, target, volume_ul, rack):
        self.tip_pickup(rack)
        strokes = max(1, int(-(-volume_ul // self.TIP_MAX_UL)))
        if strokes > 1:
            self.notes.append(f"{source}->{target} {volume_ul:g} uL split into {strokes} strokes")
        for _ in range(strokes):
            self.aspirate(source, volume_ul / strokes)
            self.dispense(target, volume_ul / strokes)
        self.tip_eject()

    def mix(self, labware, volume_ul, cycles, rack):
        self.tip_pickup(rack)
        for _ in range(cycles):
            self.aspirate(labware, min(volume_ul, self.TIP_MAX_UL))
            self.dispense(labware, min(volume_ul, self.TIP_MAX_UL))
        self.tip_eject()

    def write(self, out_dir):
        path = Path(out_dir) / f"{self.name}.hsl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fake method", encoding="utf-8")
        return path


DECK = {"MP01": "mother", "DP01": "daughter", "Handoff": "handoff", "Tips384_1": "tips"}


def spec(steps, **extra):
    return {"schema": "lab-automation/workflow-spec@1", "id": "abcdef12",
            "title": "Dilute and transfer", "steps": steps, **extra}


class BuildTests(unittest.TestCase):
    def build(self, steps, deck=DECK):
        return build(spec(steps), FakeStepMethod, deck)

    def test_transfer_becomes_instrument_steps(self):
        method, report = self.build([
            {"id": "s1", "action": "transfer", "source": "MP01 A1:P24",
             "destination": "DP01", "volume_ul": 20},
        ])
        self.assertIn(("aspirate", "MP01", 20.0), method.calls)
        self.assertIn(("dispense", "DP01", 20.0), method.calls)
        self.assertEqual(report.gaps, [])
        self.assertTrue(report.method_name.startswith("Site_Dilute_and_transfer"))

    def test_volume_over_tip_size_is_split_and_noted(self):
        method, report = self.build([
            {"id": "s1", "action": "transfer", "source": "MP01", "destination": "DP01",
             "volume_ul": 120},
        ])
        self.assertEqual(sum(1 for c in method.calls if c[0] == "aspirate"), 3)
        self.assertTrue(any("split into 3 strokes" in n for n in report.notes))

    def test_off_deck_steps_are_noted_not_run(self):
        method, report = self.build([
            {"id": "s1", "action": "transfer", "source": "MP01", "destination": "DP01",
             "volume_ul": 10},
            {"id": "s2", "action": "incubate", "source": None, "destination": None,
             "volume_ul": None, "description": "37C for 30 min"},
        ])
        self.assertTrue(any("off the STAR deck" in n for n in report.notes))
        self.assertFalse(any("incubate" in str(c) for c in method.calls))
        self.assertFalse(next(s for s in report.steps if s["id"] == "s2")["on_deck"])

    def test_labware_not_on_the_deck_is_a_gap(self):
        _, report = self.build([
            {"id": "s1", "action": "transfer", "source": "MP01", "destination": "mystery_plate",
             "volume_ul": 10},
            {"id": "s2", "action": "transfer", "source": "MP01", "destination": "DP01",
             "volume_ul": 10},
        ])
        self.assertTrue(any("mystery_plate" in g for g in report.gaps))
        self.assertEqual(report.steps[1]["skipped"], "missing source, destination or volume")

    def test_missing_volume_is_a_gap(self):
        _, report = self.build([
            {"id": "s1", "action": "mix", "source": "MP01", "destination": None, "volume_ul": None},
            {"id": "s2", "action": "transfer", "source": "MP01", "destination": "DP01",
             "volume_ul": 10},
        ])
        self.assertTrue(any("no volume" in g for g in report.gaps))

    def test_mix_cycle_count_read_from_the_step(self):
        method, _ = self.build([
            {"id": "s1", "action": "mix", "source": "MP01", "destination": None,
             "volume_ul": 30, "notes": "mix 5 times"},
        ])
        self.assertEqual(sum(1 for c in method.calls if c[0] == "aspirate"), 5)

    def test_spec_with_nothing_runnable_is_refused(self):
        with self.assertRaises(SpecError):
            self.build([{"id": "s1", "action": "read", "source": None, "destination": None,
                         "volume_ul": None}])

    def test_empty_spec_is_refused(self):
        with self.assertRaises(SpecError):
            build({"steps": []}, FakeStepMethod, DECK)

    def test_unknown_action_is_reported(self):
        _, report = self.build([
            {"id": "s1", "action": "other", "source": None, "destination": None, "volume_ul": None},
            {"id": "s2", "action": "transfer", "source": "MP01", "destination": "DP01",
             "volume_ul": 10},
        ])
        self.assertTrue(any("not an action this helper can run" in g for g in report.gaps))


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.config = Config(pybridge_dir=root / "no-venus-here",
                             method_out=root / "methods", work_dir=root / "work")
        self.helper = Helper(self.config)
        self.addCleanup(self.tmp.cleanup)

    def test_health_says_why_venus_is_unavailable(self):
        state = self.helper.health()
        self.assertFalse(state["available"])
        self.assertIn("no VENUS 6 install", state["reason"])
        self.assertEqual(list(ACTIONS), state["actions"])

    def test_create_method_without_venus_is_503(self):
        with self.assertRaises(ActionError) as caught:
            self.helper.create_method(spec([]))
        self.assertEqual(caught.exception.status, 503)

    def test_run_simulation_only_for_a_method_it_made(self):
        with self.assertRaises(ActionError) as caught:
            self.helper.run_simulation("made-up-id")
        self.assertEqual(caught.exception.status, 404)

    def test_get_run_rejects_a_path(self):
        with self.assertRaises(ActionError) as caught:
            self.helper.get_run("../../secrets")
        self.assertEqual(caught.exception.status, 400)

    def test_list_runs_reads_the_working_folder(self):
        self.config.runs_dir.mkdir(parents=True, exist_ok=True)
        (self.config.runs_dir / "aa11.json").write_text(json.dumps(
            {"id": "aa11", "recorded_at": "2026-12-28T10:00:00+00:00",
             "spec": {"title": "T"}, "method": {"name": "M"}, "run": {"state": "Finished"}}),
            encoding="utf-8")
        self.assertEqual(self.helper.list_runs()["runs"][0]["id"], "aa11")


RECORDING = {
    "schema": "lab-automation/method-run@1", "id": "ff00ee11",
    "recorded_at": "2026-12-28T12:00:00+00:00", "simulation": True,
    "venus_version": "6.4.0.1914",
    "method": {"name": "Site_Demo", "path": r"C:\Program Files (x86)\Hamilton\Methods\x\Site_Demo.hsl",
               "instrument_steps": 12},
    "spec": {"title": "Demo", "platform": {"id": "hamilton-venus6", "name": "Hamilton VENUS 6"},
             "request": {"prompt": "Dilute the mother plate 20x and transfer it.",
                         "clarifications": [{"question": "Which tips?", "answer": "50 uL"}]}},
    "run": {"run_guid": "g", "state": "Finished", "ok": True},
    "trace": [
        {"t": None, "source": "USER", "step": "Trace", "status": "complete", "details": "x"},
        {"t": None, "source": "SYSTEM", "step": "Analyze method", "status": "progress",
         "details": r"Method file C:\Program Files (x86)\Hamilton\Methods\x\Site_Demo.hsl"},
    ],
    "failed_movements": 0,
}


class PublishTests(unittest.TestCase):
    def test_local_paths_are_removed(self):
        clean = sanitize(RECORDING)
        self.assertNotIn("path", clean["method"])
        self.assertEqual(clean["method"]["file"], "Site_Demo.hsl")
        self.assertIn("path", RECORDING["method"])          # original untouched

    def test_paths_in_trace_lines_are_shortened(self):
        details = sanitize(RECORDING)["trace"][1]["details"]
        self.assertNotIn("Program Files", details)
        self.assertIn("Site_Demo.hsl", details)

    def test_publish_writes_the_run_and_the_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            publish(RECORDING, out)
            self.assertTrue((out / "ff00ee11.json").is_file())
            index = json.loads((out / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(index["runs"][0]["title"], "Demo")
            self.assertEqual(index["runs"][0]["state"], "Finished")

    def test_summary_keeps_the_run_outcome(self):
        self.assertEqual(summary(RECORDING)["instrument_steps"], 12)

    def test_summary_carries_the_prompt_the_run_came_from(self):
        self.assertEqual(summary(RECORDING)["prompt"],
                         "Dilute the mother plate 20x and transfer it.")

    def test_summary_names_the_platform_and_its_version(self):
        entry = summary(RECORDING)
        self.assertEqual(entry["platform"], "Hamilton VENUS 6")
        self.assertEqual(entry["software_version"], "6.4.0.1914")

    def test_a_version_one_recording_is_upgraded_to_a_platform_block(self):
        clean = sanitize(RECORDING)
        self.assertEqual(clean["schema"], SCHEMA)
        self.assertNotIn("venus_version", clean)
        self.assertEqual(clean["platform"],
                         {"id": "hamilton-venus6", "name": "Hamilton VENUS 6",
                          "software_version": "6.4.0.1914"})

    def test_the_published_run_keeps_the_prompt_and_the_whole_spec(self):
        clean = sanitize(RECORDING)
        self.assertEqual(clean["spec"]["request"]["prompt"],
                         "Dilute the mother plate 20x and transfer it.")
        self.assertEqual(clean["spec"]["request"]["clarifications"][0]["answer"], "50 uL")


class PlatformBlockTests(unittest.TestCase):
    def test_the_spec_names_the_platform_and_the_helper_adds_the_version(self):
        block = _platform({"platform": {"id": "tecan-evo", "name": "Tecan Freedom EVO"}}, "2.8")
        self.assertEqual(block, {"id": "tecan-evo", "name": "Tecan Freedom EVO",
                                 "software_version": "2.8"})

    def test_a_spec_with_no_platform_falls_back_to_this_helper(self):
        self.assertEqual(_platform({}, "6.4.0.1914")["id"], "hamilton-venus6")


class ServerTests(unittest.TestCase):
    """The HTTP front door, against a helper with no VENUS behind it."""

    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer

        from venus_helper.server import HelperHandler

        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        HelperHandler.helper = Helper(Config(pybridge_dir=root / "none",
                                             method_out=root / "m", work_dir=root / "w"))
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), HelperHandler)
        cls.port = cls.httpd.server_address[1]
        Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def get(self, path, data=None, origin=None, method=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})},
            method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_health_and_actions(self):
        status, body = self.get("/health")
        self.assertEqual(status, 200)
        self.assertFalse(body["available"])
        self.assertEqual(self.get("/actions")[1]["actions"].keys(), ACTIONS.keys())

    def test_unknown_action_is_404(self):
        status, body = self.get("/actions/run_shell", {"cmd": "whoami"})
        self.assertEqual(status, 404)
        self.assertIn("This helper does", body["error"])

    def test_unknown_route_is_404(self):
        self.assertEqual(self.get("/../../etc/passwd")[0], 404)

    def test_create_method_needs_a_spec(self):
        status, body = self.get("/actions/create_method", {})
        self.assertEqual(status, 400)
        self.assertIn("spec", body["error"])

    def test_a_page_from_another_site_is_refused(self):
        status, body = self.get("/health", origin="https://example.com")
        self.assertEqual(status, 403)
        self.assertIn("local site", body["error"])

    def test_the_local_site_is_allowed(self):
        self.assertEqual(self.get("/health", origin="http://localhost:8787")[0], 200)


if __name__ == "__main__":
    unittest.main()
