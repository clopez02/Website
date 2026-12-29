"""Tests for the MM4 ``.met`` reader and writer. No MM4 install needed.

    python -m unittest discover -s local/tests

The fixture below is written out by hand rather than copied from the LO5042
workspace, so the suite carries no customer method with it. Its shape -- the root
``MethodDto``, the two collections, a step's ``Properties`` and its
``Parameters`` dictionary -- is the shape MM4 itself writes, checked against all
51 methods in that workspace on 2026-12-29.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mm4-agent" / "tools"))

from met import METHOD_DEFAULTS, Method, Step, TYPE_BOOL, TYPE_GUID, TYPE_STRING  # noqa: E402

LOGIC = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
BEGIN_LOOP = "565c02ef-0d8e-40bd-8906-4cc50e02fcb7"
LOOP_UNTIL = "a56d7718-7464-4af5-b9f7-3b50cbcefee0"
COMMENT = "a9dcb2b7-1234-4000-8000-000000000001"  # stand-in id, fixture only

FIXTURE = """\
<Complex name="Root" type="MethodManager.Data.Dto.MethodDto, MethodManager.Data">
  <Properties>
    <Simple name="Name" value="" />
    <Collection name="Steps">
      <Properties>
        <Simple name="Capacity" value="4" />
      </Properties>
      <Items>
        <Complex>
          <Properties>
            <Simple name="DeviceId" value="%(logic)s" />
            <Simple name="CommandId" value="%(begin)s" />
            <Simple name="CommandName" value="Begin Loop" />
            <Simple name="Enabled" value="True" />
            <Simple name="EstimateTime" value="0" />
            <Dictionary name="Parameters">
              <Items>
                <Item>
                  <Simple value="VariableName" />
                  <Simple type="System.String, mscorlib" value="col" />
                </Item>
                <Item>
                  <Simple value="VariableValue" />
                  <Simple type="System.String, mscorlib" value="1" />
                </Item>
              </Items>
            </Dictionary>
          </Properties>
        </Complex>
        <Complex>
          <Properties>
            <Simple name="DeviceId" value="%(logic)s" />
            <Simple name="CommandId" value="%(comment)s" />
            <Simple name="CommandName" value="Comment" />
            <Simple name="Enabled" value="False" />
            <Simple name="EstimateTime" value="0" />
            <Dictionary name="Parameters">
              <Items>
                <Item>
                  <Simple value="Comment" />
                  <Simple type="System.String, mscorlib" value="a &amp; b &lt; c" />
                </Item>
                <Item>
                  <Simple value="OutputLog" />
                  <Simple type="System.Boolean, mscorlib" value="True" />
                </Item>
              </Items>
            </Dictionary>
          </Properties>
        </Complex>
        <Complex>
          <Properties>
            <Simple name="DeviceId" value="%(logic)s" />
            <Simple name="CommandId" value="%(until)s" />
            <Simple name="CommandName" value="Loop Until" />
            <Simple name="Enabled" value="True" />
            <Simple name="EstimateTime" value="0" />
            <Dictionary name="Parameters">
              <Items>
                <Item>
                  <Simple value="VariableName" />
                  <Simple type="System.String, mscorlib" value="col" />
                </Item>
              </Items>
            </Dictionary>
          </Properties>
        </Complex>
      </Items>
    </Collection>
    <Collection name="WorktableResourceMaps">
      <Properties>
        <Simple name="Capacity" value="0" />
      </Properties>
      <Items />
    </Collection>
    <Simple name="UserPermission" value="False" />
    <Simple name="SubMethodOnly" value="False" />
    <Simple name="Description" value="" />
  </Properties>
</Complex>
""" % {"logic": LOGIC, "begin": BEGIN_LOOP, "until": LOOP_UNTIL, "comment": COMMENT}


def write_fixture(directory: Path, text: str = FIXTURE) -> Path:
    path = directory / "fixture.met"
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
    return path


class ReadingAMethod(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.method = Method.read(write_fixture(Path(self.tmp.name)))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_every_step_is_read_in_order(self) -> None:
        self.assertEqual(
            [s.command_name for s in self.method.steps],
            ["Begin Loop", "Comment", "Loop Until"],
        )

    def test_a_step_keeps_its_ids(self) -> None:
        step = self.method.steps[0]
        self.assertEqual(step.command_id, BEGIN_LOOP)
        self.assertEqual(step.device_id, LOGIC)

    def test_a_disabled_step_is_not_silently_enabled(self) -> None:
        self.assertTrue(self.method.steps[0].enabled)
        self.assertFalse(self.method.steps[1].enabled)

    def test_a_parameter_keeps_its_dotnet_type(self) -> None:
        comment = self.method.steps[1]
        self.assertEqual(comment.parameters["OutputLog"], (TYPE_BOOL, "True"))
        self.assertEqual(comment.parameters["Comment"][0], TYPE_STRING)

    def test_xml_entities_come_back_as_characters(self) -> None:
        self.assertEqual(self.method.steps[1].param("Comment"), "a & b < c")

    def test_a_missing_parameter_is_not_an_error(self) -> None:
        self.assertIsNone(self.method.steps[0].param("NotThere"))
        self.assertEqual(self.method.steps[0].param("NotThere", "fallback"), "fallback")

    def test_the_worktable_map_collection_is_kept_even_when_empty(self) -> None:
        self.assertEqual(self.method.worktable_maps, [])

    def test_the_summary_shows_the_loop_body_indented(self) -> None:
        lines = self.method.summary().splitlines()
        self.assertEqual(lines[0], "3 steps")
        self.assertIn("Begin Loop", lines[1])
        self.assertTrue(lines[2].startswith("   1   Comment"))
        self.assertIn("(disabled)", lines[2])


class WritingAMethod(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def round_trip(self, method: Method) -> Method:
        out = self.dir / "out.met"
        method.write(out)
        return Method.read(out)

    def test_a_method_read_from_a_file_comes_back_the_same(self) -> None:
        before = Method.read(write_fixture(self.dir))
        after = self.round_trip(before)
        self.assertEqual(before.properties, after.properties)
        self.assertEqual(len(before.steps), len(after.steps))
        for first, second in zip(before.steps, after.steps):
            self.assertEqual(first.command_id, second.command_id)
            self.assertEqual(first.device_id, second.device_id)
            self.assertEqual(first.parameters, second.parameters)
            self.assertEqual(first.enabled, second.enabled)

    def test_properties_the_file_did_not_have_are_not_invented(self) -> None:
        # Older LO5042 methods carry no UsesLinks or HasCompleteWT, and writing
        # them back with a False default was the one round-trip failure found on
        # 2026-12-29. MM4 may read an absent property differently from a False one.
        before = Method.read(write_fixture(self.dir))
        self.assertNotIn("UsesLinks", before.properties)
        self.assertNotIn("UsesLinks", self.round_trip(before).properties)

    def test_a_method_built_from_nothing_gets_every_default_property(self) -> None:
        fresh = Method(steps=[Step("Comment", COMMENT, LOGIC, {"Comment": (TYPE_STRING, "hi")})])
        written = self.round_trip(fresh)
        for name, _ in METHOD_DEFAULTS:
            self.assertIn(name, written.properties, name)

    def test_a_value_with_markup_in_it_survives(self) -> None:
        nasty = 'tips & "waste" <A01>'
        fresh = Method(steps=[Step("Comment", COMMENT, LOGIC, {"Comment": (TYPE_STRING, nasty)})])
        self.assertEqual(self.round_trip(fresh).steps[0].param("Comment"), nasty)

    def test_the_file_is_utf8_with_a_bom_and_crlf(self) -> None:
        out = self.dir / "out.met"
        Method(steps=[Step("Comment", COMMENT, LOGIC)]).write(out)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))

    def test_a_guid_parameter_keeps_its_type(self) -> None:
        fresh = Method(steps=[Step("Comment", COMMENT, LOGIC, {"VID": (TYPE_GUID, COMMENT)})])
        self.assertEqual(self.round_trip(fresh).steps[0].parameters["VID"], (TYPE_GUID, COMMENT))

    def test_a_method_with_no_name_property_is_refused(self) -> None:
        broken = Method(steps=[], properties={"Description": ""}, only_properties={"Description"})
        with self.assertRaises(ValueError):
            broken.to_xml()


class NothingHereRunsAnything(unittest.TestCase):
    def test_the_module_has_no_way_to_start_a_method(self) -> None:
        import met

        for forbidden in ("run", "start", "execute", "StartMethod"):
            self.assertFalse(
                [n for n in dir(met) if forbidden.lower() in n.lower()],
                f"met.py should not offer {forbidden!r}: it writes files, it does not run them",
            )


if __name__ == "__main__":
    unittest.main()
