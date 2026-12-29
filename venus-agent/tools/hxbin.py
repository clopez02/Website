"""Read and patch Hamilton's binary HxCfgFile tables: a method's .stp and .med.

A VENUS editor-native method is three files that have to agree:

* ``.hsl``  the code, and the order of the steps; one marker block per step
* ``.stp``  the parameters of every *instrument* step, keyed by the step's guid
* ``.med``  the diagram picture, plus the parameters of every *general* step
            (set variable, loop, sequence position, dialog), keyed the same way

Both binaries hold the same thing: length-prefixed strings, key then value.
A length is one byte, or 0xFF followed by a little-endian uint16. A key starts
with a type tag: ``1`` text, ``3`` number, ``(`` opens a group, and a lone
``)`` closes one. Each step is a top-level key ``HxPars,<guid>`` whose value is
``\\x03\\x00`` + a uint32 count of the tokens under it.

Nothing here invents a section: a new step is a copy of one that VENUS wrote,
with its guid and a few values replaced. That keeps the token count right.
"""
from __future__ import annotations

FOOTER = b"\r\n* $$author="
MARK = b"\x2aHxPars,"
GUID_LEN = 35


def body(data: bytes) -> bytes:
    """The file without its signed footer."""
    return data.split(FOOTER)[0]


def enc(s: bytes) -> bytes:
    """One length-prefixed string, as the file stores it."""
    if len(s) > 254:
        return b"\xff" + len(s).to_bytes(2, "little") + s
    return bytes([len(s)]) + s


def tokens(data: bytes, start: int = 0, end: int | None = None):
    """Walk the length-prefixed strings in a slice: (offset, whole bytes, text)."""
    i, end = start, len(data) if end is None else end
    while i < end:
        n, head = data[i], 1
        if n == 0xFF:
            n, head = int.from_bytes(data[i + 1:i + 3], "little"), 3
        yield i, data[i:i + head + n], data[i + head:i + head + n]
        i += head + n


def sections(data: bytes) -> dict[str, tuple[int, int]]:
    """Every top-level ``HxPars,<guid>`` step section, by guid: (start, end)."""
    at = [i for i in range(len(data)) if data.startswith(MARK, i)]
    return {data[i + len(MARK): i + len(MARK) + GUID_LEN].decode(): (i, at[n + 1] if n + 1 < len(at) else len(data))
            for n, i in enumerate(at)}


def section(data: bytes, guid: str) -> bytes:
    """One step section, ending where its own token count says it does.

    The next ``HxPars,`` is not the end: a method file also holds sections
    whose key is shorter than a guid (``HxPars,HxMetEdData`` and friends), and
    a copy that swallowed those would plant a second copy of them.
    """
    start = sections(data)[guid][0]
    head = start + 1 + len(MARK) - 1 + GUID_LEN        # length byte, key, guid
    n = int.from_bytes(data[head + 2:head + 6], "little")
    toks = list(tokens(data, head + 6))[:n]
    if len(toks) < n:
        raise ValueError(f"{guid} is cut short")
    return data[start:toks[-1][0] + len(toks[-1][1])]


def set_value(sec: bytes, key: str, value: str) -> bytes:
    """Replace the value that follows ``key`` in one section. Token count is kept."""
    want, out, hit = key.encode("cp1252"), bytearray(), False
    toks = list(tokens(sec))
    for n, (off, raw, text) in enumerate(toks):
        if hit:
            hit = False
            out += enc(value.encode("cp1252"))
            continue
        out += raw
        if text == want:
            hit = True
    if not any(t[2] == want for t in toks):
        raise KeyError(f"{key} is not in this section")
    return bytes(out)


def count_at(data: bytes, off: int) -> int:
    return int.from_bytes(data[off:off + 4], "little")


def bump(data: bytes, off: int, by: int = 1) -> bytes:
    return data[:off] + (count_at(data, off) + by).to_bytes(4, "little") + data[off + 4:]


def add_section(data: bytes, sec: bytes) -> bytes:
    """Add a step section beside the others, and count it in their group.

    It goes in front of the last section rather than at the end of the file:
    the group closes with its own tokens, and anything after those is outside
    it, where the editor does not look.
    """
    at = [i for i in range(len(data)) if data.startswith(MARK, i)]
    if not at:
        raise ValueError("no step sections in this file")
    data = bump(data, at[0] - 4)
    return data[:at[-1]] + sec + data[at[-1]:]
