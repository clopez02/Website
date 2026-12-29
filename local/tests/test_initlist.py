"""Cyrus's '+' delimited, '&' for skip list convention."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..",
                                "mm4-agent", "tools"))

from initlist import format_list, parse_list, write_init_list  # noqa: E402


class WritingAList(unittest.TestCase):
    def test_entries_are_joined_with_a_plus(self):
        self.assertEqual(format_list(["AgentDone", "AgentVolume"]),
                         "AgentDone+AgentVolume")

    def test_an_empty_slot_becomes_the_skip_marker(self):
        # Slot 2 has nothing to do, but slots 1, 3 and 4 still know their place.
        self.assertEqual(format_list(["02", None, "03", "02"]), "02+&+03+02")

    def test_whitespace_only_is_also_a_skip(self):
        self.assertEqual(format_list(["a", "   ", "b"]), "a+&+b")

    def test_an_entry_holding_the_delimiter_is_refused(self):
        # Nothing downstream could tell one entry from two.
        with self.assertRaises(ValueError) as caught:
            format_list(["fine", "not+fine"])
        self.assertIn("separates entries", str(caught.exception))


class ReadingAList(unittest.TestCase):
    def test_a_skip_comes_back_as_none(self):
        self.assertEqual(parse_list("02+&+03+02"), ["02", None, "03", "02"])

    def test_positions_survive_a_round_trip(self):
        original = ["AgentDone", None, "AgentVolume", "AgentCol"]
        self.assertEqual(parse_list(format_list(original)), original)

    def test_an_empty_list_is_no_entries_not_one_blank(self):
        self.assertEqual(parse_list("   "), [])

    def test_surrounding_spaces_are_ignored(self):
        self.assertEqual(parse_list(" a + b "), ["a", "b"])


class WritingTheFileTheScriptReads(unittest.TestCase):
    def test_the_file_holds_exactly_the_list_and_no_newline(self):
        # AGENT_Init.cs trims, but a file that says what it means is better.
        path = os.path.join(tempfile.mkdtemp(), "AGENT_Init.txt")
        written = write_init_list(["AgentDone", None, "AgentVolume"], path)
        self.assertEqual(written, "AgentDone+&+AgentVolume")
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "AgentDone+&+AgentVolume")
