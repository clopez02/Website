"""Read Hamilton HxCfgFile key/value files, text or binary.

Layouts (.lay), decks (.dck), carriers (.tml) and labware (.rck) are all the
same thing: a list of key/value pairs. The text form is
`Key, "Value",` lines; the binary form is a run of length-prefixed strings.
Hamilton's Bin\\HxCfgFilConverter.exe /t converts some files to text, but not
the Vantage deck or the Vantage waste labware, so this reads the binary too.

Read-only: nothing here writes a vendor file.
"""
from __future__ import annotations

import re
from pathlib import Path

_TEXT_KV = re.compile(r'(?m)^([^,\r\n]+), "([^"]*)"')


def _tokens(data: bytes) -> list[str]:
    """Length-prefixed strings, in order."""
    out: list[str] = []
    i = 0
    while i < len(data):
        n = data[i]
        if n == 0:
            out.append("")
            i += 1
            continue
        if n <= 60 and i + 1 + n <= len(data):
            chunk = data[i + 1: i + 1 + n]
            if all(32 <= c < 127 for c in chunk):
                out.append(chunk.decode("cp1252"))
                i += 1 + n
                continue
        i += 1
    return out


def read(path: str | Path) -> dict[str, str]:
    """key -> value. Keys are as Hamilton writes them, e.g. `Labware.3.Id`."""
    path = Path(path)
    data = path.read_bytes()
    if data[:9] == b"HxCfgFile":
        return dict(_TEXT_KV.findall(data.decode("cp1252", "replace")))
    toks = _tokens(data)
    kv: dict[str, str] = {}
    for a, b in zip(toks, toks[1:]):
        if a and (("." in a) or a in {"Deck", "Instrument", "DefaultWash", "ActiveLayer",
                                      "Rows", "Columns", "Description"}):
            kv.setdefault(a, b)
    return kv


def labware(kv: dict[str, str]) -> list[dict[str, str]]:
    """Each labware entry of a layout, as its own key/value dict (keys unprefixed)."""
    out = []
    for i in range(1, int(kv.get("Labware.Cnt", "0")) + 1):
        pre = f"Labware.{i}."
        out.append({k[len(pre):]: v for k, v in kv.items() if k.startswith(pre)})
    return out


def sites(kv: dict[str, str]) -> dict[str, dict[str, float]]:
    """Site id -> x/y/z, for a deck or carrier."""
    out = {}
    for i in range(1, int(kv.get("Site.Cnt", "0")) + 1):
        out[kv[f"Site.{i}.Id"]] = {ax: float(kv[f"Site.{i}.{ax}"]) for ax in "XYZ"}
    return out


def positions(rck: str | Path) -> list[str]:
    """Default sequence positions of a rack, in the order VENUS numbers them."""
    kv = read(rck)
    rows, cols = int(kv["Rows"]), int(kv["Columns"])
    alpha = kv.get("IX.Index") == "1"
    return [f"{chr(64 + r)}{c}" if alpha else str((c - 1) * rows + r)
            for c in range(1, cols + 1) for r in range(1, rows + 1)]
