"""Reads what EVOware already knows: worktables, labware and liquid classes.

Nothing here writes. The layouts were worked out from files on this PC and
from EVOware's own API, which reports the same labware for the same script.
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass
from pathlib import Path


class EvoError(ValueError):
    """Something in the request or in an EVOware file that we cannot use."""


@dataclass(frozen=True)
class LabwareType:
    name: str
    columns: int
    rows: int            # positions a tip can take in one column
    is_trough: bool      # one liquid, however many tips dip into it
    tip_capacity_ul: float | None

    @property
    def positions(self) -> int:
        return self.columns * self.rows


@dataclass(frozen=True)
class Placed:
    label: str
    type: str
    grid: int
    site: int            # counted from 0, the way script lines count


def checksum(body: bytes) -> str:
    """The first line of a script: CRC-32 of everything after it, not inverted.

    Used to check files, never to write one. EVOware's API signs what it saves.
    """
    return f"{zlib.crc32(body) ^ 0xFFFFFFFF:08X}"


def checksum_ok(data: bytes) -> bool:
    first, _, body = data.partition(b"\r\n")
    return first.decode("latin-1") == checksum(body)


def read_labware(database: Path) -> dict[str, LabwareType]:
    types = {}
    for line in (database / "Carrier.cfg").read_bytes().decode("latin-1").split("\r\n"):
        f = line.split(";")
        if f[0] != "15" or len(f) < 14:
            continue
        columns, rows, _ = (int(n) for n in f[3].split("/"))
        access = int(f[7])                     # tips that fit in one well
        trough = columns * rows == 1 and access > 1
        flags = int(f[11])
        capacity = float(f[13]) if flags == 8388608 else None      # DiTi racks
        types[f[1]] = LabwareType(f[1], columns, access if trough else rows, trough, capacity)
    return types


def read_worktable(script: Path) -> list[Placed]:
    """Labware on a script's worktable, from its CFG section."""
    lines = script.read_bytes().decode("latin-1").split("\r\n")
    try:
        at = lines.index("--{ CFG }--") + 2
    except ValueError:
        raise EvoError(f"{script.name} has no worktable section.") from None
    if not lines[at].startswith("14;"):
        raise EvoError(f"{script.name}: the worktable section is not laid out as expected.")
    grids = len(lines[at].rstrip(";").split(";")) - 1
    at += 1
    placed = []
    for grid in range(grids):
        kinds = lines[at].split(";")
        if kinds[0] != "998":
            raise EvoError(f"{script.name}: the worktable section ends early at grid {grid}.")
        at += 1
        count = int(kinds[1])
        if not count:
            continue
        labels = lines[at].split(";")
        at += 1
        for site in range(count):
            if kinds[2 + site]:
                placed.append(Placed(labels[1 + site], kinds[2 + site], grid, site))
    return placed


def read_steps(script: Path) -> list[str]:
    text = script.read_bytes().decode("latin-1")
    _, _, steps = text.partition("--{ RPG }--\r\n")
    return [s for s in steps.partition("--{ LAB }--")[0].split("\r\n") if s]


def read_liquid_classes(database: Path) -> dict[str, list[tuple[str, float, float]]]:
    """name -> (tip type, min uL, max uL). Read with a regex: Tecan's own file
    holds characters that are not legal XML."""
    classes: dict[str, list[tuple[str, float, float]]] = {}
    for file in ("DefaultLCs.XML", "CustomLCs.XML"):
        path = database / file
        if not path.is_file():
            continue
        current = None
        text = path.read_bytes().decode("utf-8-sig", "replace")
        for m in re.finditer(r'<LiquidClass name="([^"]+)"|<SubClass ([^>]*)>', text):
            if m[1]:
                current = classes.setdefault(m[1], [])
            elif current is not None:
                a = dict(re.findall(r'(\w+)="([^"]*)"', m[2]))
                if a.get("all") == "True":
                    current.append((a["tipType"], 0.0, float("inf")))
                else:
                    current.append((a["tipType"], float(a["min"]), float(a["max"])))
    return classes


def read_tip_loads(database: Path, name: str) -> list[tuple[float, float, float, float, float]]:
    """(min uL, max uL, offset, factor, air uL) for each DiTi range of a liquid class.

    EVOware takes up `volume * factor + offset`. It stops a run when that and the
    trailing air gap are more than the tip holds: with a 210 uL tip and this PC's
    "Water free dispense", 191.5 uL ran and 193.8 uL was refused as 1.29 uL over."""
    loads = []
    for file in ("DefaultLCs.XML", "CustomLCs.XML"):
        path = database / file
        if not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8-sig", "replace")
        for block in re.split(r'(?=<LiquidClass name=")', text):
            if not block.startswith(f'<LiquidClass name="{name}"'):
                continue
            for sub in re.split(r"(?=<SubClass )", block)[1:]:
                head = dict(re.findall(r'(\w+)="([^"]*)"', sub.partition(">")[0]))
                if head["tipType"] != "DiTi":
                    continue
                single = re.search(r"<Aspirate>\s*<Single.*?</Single>", sub, re.S)
                gaps = re.findall(r'<TAG volume="([\d.]+)"', single[0]) if single else []
                cal = re.search(r'<Calibration>\s*<Single offset="([-\d.]+)" factor="([\d.]+)"', sub)
                low, high = (0.0, float("inf")) if head.get("all") == "True" else (float(head["min"]), float(head["max"]))
                loads.append((low, high, *(map(float, cal.groups()) if cal else (0.0, 1.0)), sum(map(float, gaps))))
    return loads


def read_syringe(database: Path) -> float:
    """What the smallest LiHa syringe holds, less the 10 uL of air a script takes up with new tips.

    EVOware stopped a 1000 uL transfer with this PC's 1000 uL syringes: "27.12 uL too much in
    diluter". It allows a little more than this, but by how much is not documented."""
    path = database / "evoware.inf"
    text = path.read_text(encoding="cp1252") if path.is_file() else ""
    found = re.search(r"\[LihaMachine\][^\[]*?DilutorVolume=([\d.;]+)", text)
    return min(float(x) for x in found[1].split(";") if x) - 10 if found else float("inf")


def well_index(well: object, kind: LabwareType) -> int:
    """'B3' or 18 -> position counted from 1, down each column, as EVOware does."""
    text = str(well).strip().upper()
    if text.isdigit():
        position = int(text)
    else:
        m = re.fullmatch(r"([A-Z])0*(\d+)", text)
        if not m:
            raise EvoError(f"{well!r} is not a well. Use A1 style, or a position number.")
        row, column = ord(m[1]) - 64, int(m[2])
        if row > kind.rows or not 1 <= column <= kind.columns:
            raise EvoError(f"{kind.name} has no well {text}.")
        position = (column - 1) * kind.rows + row
    if not 1 <= position <= kind.positions:
        raise EvoError(f"{kind.name} has no well {text}; it has {kind.positions}.")
    return position


def well_name(position: int, kind: LabwareType) -> str:
    column, row = divmod(position - 1, kind.rows)
    return f"{chr(65 + row)}{column + 1}"
