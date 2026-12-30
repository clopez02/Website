"""Cyrus's list convention, in one place.

Entries are delimited with ``+``, because it is the least common character in
the files these lists get parsed out of, and ``&`` means "skip this slot" --
so a list keeps its positions even when one of them has nothing in it:

    reqReagents = 02+&+03+02

means slot 2 has nothing to do while slots 1, 3 and 4 do.

AGENT_Init.cs reads a list in this form from AGENT_Init.txt, so the same
convention has to be written the same way on both sides.
"""
from __future__ import annotations

DELIMITER = "+"
SKIP = "&"


def format_list(entries) -> str:
    """Join entries, with None or "" becoming a skip marker.

    An entry may not itself contain the delimiter, since nothing would be able
    to tell the two apart afterwards.
    """
    out = []
    for entry in entries:
        text = "" if entry is None else str(entry).strip()
        if not text:
            out.append(SKIP)
            continue
        if DELIMITER in text:
            raise ValueError(
                f"entry {text!r} contains {DELIMITER!r}, which separates entries")
        out.append(text)
    return DELIMITER.join(out)


def parse_list(text: str) -> list[str | None]:
    """The entries, with each skip marker read back as None.

    Positions are kept, so entry 3 stays entry 3 whatever came before it.
    """
    if not text.strip():
        return []
    entries: list[str | None] = []
    for raw in text.split(DELIMITER):
        item = raw.strip()
        entries.append(None if item == SKIP or item == "" else item)
    return entries


def write_init_list(names, path: str) -> str:
    """Write the list AGENT_Init.cs reads, and return what was written."""
    text = format_list(names)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return text
