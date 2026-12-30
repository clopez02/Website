"""Read and write the text form of a Hamilton HxCfgFile: a method's .stp and .med.

VENUS writes these two either as binary (see `hxbin.py`) or as text, and the
Method Editor reads both. The text form is the one to write:

    HxCfgFile,3;

    ConfigIsValid,Y;

    DataDef,ActivityData,1,ActivityData,
    {
    ActivityDocument, "AgAAAAAA..."
    };

    DataDef,HxPars,3,<step guid>,
    [
    "1SequenceObject",
    "PlateRear",
    ...
    ];
    * $$author=...$$valid=1$$time=...$$checksum=...$$length=...$$

Two rules, both learned the hard way:

* the file must keep CRLF. The same text with LF is refused as a failed
  checksum even when the CRC is right, so read and write bytes, never text.
* the footer's ``length`` is the footer line's own length here, where a binary
  file uses that plus two.

A block is kept as the bytes VENUS wrote. Nothing here invents a step: a new
one is a copy of a real block with its guid and a few values replaced, because
most parameter names in these files are numbers like ``-534183924`` and only a
real step knows its defaults.
"""
from __future__ import annotations

import getpass
import re
import zlib
from datetime import datetime
from pathlib import Path

HEAD = b"HxCfgFile,3;\r\n\r\nConfigIsValid,Y;\r\n"
FOOTER = re.compile(rb"\r\n\* \$\$author=.*$", re.S)
_DEF = re.compile(rb"(?m)^DataDef,([^,]+),(\d+),([^,]*),\r?$")


def body(data: bytes) -> bytes:
    return FOOTER.sub(b"", data)


def blocks(data: bytes) -> dict[str, bytes]:
    """Every DataDef in the file, by its name, as the bytes it was written in."""
    at = [(m.start(), m.group(3).decode("cp1252")) for m in _DEF.finditer(body(data))]
    d, out = body(data), {}
    for n, (start, name) in enumerate(at):
        end = at[n + 1][0] if n + 1 < len(at) else len(d)
        out[name] = d[start:end].rstrip(b"\r\n") + b"\r\n"
    return out


def read(path: str | Path) -> dict[str, bytes]:
    return blocks(Path(path).read_bytes())


def clone(block: bytes, guid: str, values: dict[str, str] | None = None) -> bytes:
    """A copy of one step's block under a new guid, with some values replaced.

    `values` is keyed by the parameter name as it appears in the file, tag and
    all, e.g. ``"1SequenceObject"``. Only the first value after each key is
    touched, so a name that also appears inside a nested group is left alone.
    """
    old = _DEF.search(block).group(3)
    out = block.replace(old, guid.encode("cp1252"))
    for key, value in (values or {}).items():
        pat = re.compile(b'(?m)^"' + re.escape(key.encode("cp1252")) + b'",\r\n"[^"]*",?\r\n')
        m = pat.search(out)
        if not m:
            raise KeyError(f"{key} is not in this block")
        tail = b",\r\n" if m.group().endswith(b",\r\n") else b"\r\n"
        out = out[:m.start()] + b'"' + key.encode("cp1252") + b'",\r\n"' \
            + value.encode("cp1252") + b'"' + tail + out[m.end():]
    return out


def sign(data: bytes, author: str | None = None) -> bytes:
    """The checksum footer a text HxCfgFile needs."""
    head = (f"* $$author={author or getpass.getuser()}$$valid=1"
            f"$$time={datetime.now():%Y-%m-%d %H:%M}$$checksum=").encode("cp1252")
    line = head + ("%08x$$length=" % (zlib.crc32(data + head) & 0xFFFFFFFF)).encode()
    return data + line + f"{len(line) + 5:03d}$$".encode()


def build(parts: list[bytes]) -> bytes:
    """A whole file: the header, the blocks in order, then the footer."""
    out = HEAD + b"".join(b"\r\n" + p for p in parts)
    return sign(out)


# --------------------------------------------------------------- token level
# A text block is a list of quoted strings, one per line, between [ and ];.
# A token "(name" opens a group and ")" closes it, so the list is a tree
# written flat. Working on the tokens is easier than on the bytes.

_TOK = re.compile(rb'(?m)^"((?:[^"\\]|\\.)*)",?\r?$')


def _unescape(t: str) -> str:
    """Take off the escaping these files use inside a quoted value."""
    out, i = [], 0
    while i < len(t):
        if t[i] == '\\' and i + 1 < len(t):
            out.append({'n': chr(10), 'r': chr(13), 't': chr(9)}.get(t[i + 1], t[i + 1]))
            i += 2
        else:
            out.append(t[i])
            i += 1
    return ''.join(out)


def _escape(t: str) -> str:
    """Put it back. A real newline would split the line and lose the value."""
    out = t.replace('\\', '\\\\').replace('"', '\\' + '"')
    return out.replace(chr(13), chr(92) + 'r').replace(chr(10), chr(92) + 'n')


def tokens(block: bytes) -> list[str]:
    """The block's values, with the file's own escaping taken off."""
    return [_unescape(m.group(1).decode('cp1252')) for m in _TOK.finditer(block)]


def emit(kind: str, version: int, name: str, toks: list[str]) -> bytes:
    # One token to a line, so a real newline inside a value would split it in
    # two and the value would be lost: VENUS then reports the whole file as a
    # failed checksum. These files spell a newline inside a value as \n.
    lines = ['"' + _escape(t) + '"' for t in toks]
    inner = ",\r\n".join(lines)
    return (f"DataDef,{kind},{version},{name},\r\n[\r\n{inner}\r\n];\r\n").encode("cp1252")


def group(toks: list[str], name: str) -> tuple[int, int]:
    """Where the group called `name` starts and ends, as a slice of `toks`.

    The slice covers the opening ``(name`` token and its matching ``)``.
    """
    start = toks.index("(" + name)
    depth = 0
    for i in range(start, len(toks)):
        if toks[i].startswith("("):
            depth += 1
        elif toks[i] == ")":
            depth -= 1
            if depth == 0:
                return start, i + 1
    raise ValueError(f"group {name} is never closed")


def set_first(toks: list[str], key: str, value: str) -> list[str]:
    i = toks.index(key)
    return toks[:i + 1] + [value] + toks[i + 2:]


def set_all(toks: list[str], key: str, value: str) -> list[str]:
    out, skip = [], False
    for t in toks:
        if skip:
            out.append(value)
            skip = False
            continue
        out.append(t)
        skip = t == key
    return out


def replace_token(toks: list[str], old: str, new: str) -> list[str]:
    """Replace the token itself wherever it stands, key or value."""
    return [new if t == old else t for t in toks]


def set_group(toks: list[str], name: str, body: list[str]) -> list[str]:
    start, end = group(toks, name)
    return toks[:start] + ["(" + name] + body + [")"] + toks[end:]


def subgroups(toks: list[str], name: str) -> dict[str, tuple[int, int]]:
    """The direct children of a group, by their own name: (start, end) slices."""
    start, end = group(toks, name)
    out, i = {}, start + 1
    while i < end - 1:
        if toks[i].startswith("("):
            s2, e2 = group(toks[i:end], toks[i][1:])
            out[toks[i][1:]] = (i, i + e2 - s2)
            i += e2 - s2
        else:
            i += 1
    return out


def variables_group(deck: dict[str, str],
                    bound: dict[str, list[list[str]]] | None = None) -> list[str]:
    """The Variables group of a step: what its values are tied to.

    `deck` maps a sequence, such as ``ML_STAR.PlateRear``, to the parameter
    that uses it. `bound` maps an HSL variable to the places in the step that
    read it, each a path of tokens; a value tied to a variable keeps the text
    tag and VENUS fills it in at run time. Without the entry it reads the
    variable's name as text and the run stops, or quietly pipettes 0 uL.
    """
    body: list[str] = []
    if bound:
        body.append("(-534118398")
        for var, paths in bound.items():
            body.append(f"({var}")
            for path in paths:
                body += ["(" + path[0]] + path[1:] + [")"]
            body.append(")")
        body.append(")")
    if deck:
        body.append("(-534118399")
        for seq, param in deck.items():
            body += [f"({seq}", "(0", "10", param, ")", ")"]
        body.append(")")
    return body


def deck_variables(bindings: dict[str, str]) -> list[str]:
    """The Variables group for a step whose values are all literals.

    `bindings` maps a deck sequence, such as ``ML_STAR.PlateRear``, to the
    parameter that uses it, such as ``SequenceObject``. VENUS keeps this map so
    that renaming labware can find the steps that point at it.
    """
    body: list[str] = ["(-534118399"]
    for seq, param in bindings.items():
        body += [f"({seq}", "(0", "10", param, ")", ")"]
    body.append(")")
    return body


# --- the binary form -------------------------------------------------------
# The Method Editor saves .med and .stp as binary HxCfgFile. It is the same
# token list as the text form, only packed: each DataDef is
#   pascal-string "Kind,Name" | u16 version | u32 token count | tokens
# and each token is a length byte followed by its bytes, where 0xff means the
# length is the next two bytes instead.

def is_binary(data: bytes) -> bool:
    return not data.startswith(b"HxCfgFile")


def _pstr(d, i):
    n = d[i]
    i += 1
    if n == 0xFF:
        n = int.from_bytes(d[i:i + 2], "little")
        i += 2
    return d[i:i + n].decode("cp1252"), i + n


def unpack(data: bytes) -> list[tuple[str, int, list[str]]]:
    """Every DataDef of a binary HxCfgFile, as (kind, name, version, tokens)."""
    d = FOOTER.sub(b"", data)
    out, i = [], 0
    # the first DataDef's name is the first pascal string that parses as
    # "<kind>,<name>"; walk forward until one does.
    while i < len(d):
        try:
            name, j = _pstr(d, i)
        except IndexError:
            break
        if "," in name and name.split(",")[0].isalnum() and j + 6 <= len(d):
            version = int.from_bytes(d[j:j + 2], "little")
            count = int.from_bytes(d[j + 2:j + 6], "little")
            if 0 < count < 100000:
                k, toks, ok = j + 6, [], True
                for _ in range(count):
                    try:
                        t, k = _pstr(d, k)
                    except IndexError:
                        ok = False
                        break
                    toks.append(t)
                if ok:
                    kind, _, nm = name.partition(",")
                    out.append((kind, nm, version, toks))
                    i = k
                    continue
        i += 1
    return out


def to_text(data: bytes, author: str | None = None) -> bytes:
    """A binary HxCfgFile rewritten in the text form these tools can edit."""
    parts = [emit(kind, version, name, toks) for kind, name, version, toks in unpack(data)]
    return build(parts, author)
