"""The VVP "Data In" worklist format, written and read back.

The format is Dynamic Devices', from "Method Manager 4: VVP Data In". In short:

* The file is comma delimited, and each channel's parameters are separated by
  semicolons.
* Cell A1 holds the input code and the pipette head's dimensions, as
  ``code;columns;rows`` -- ``VI;12;8`` for Aspirate, Dispense, Mix and LLD on a
  96 channel head, ``VMDI;12;8`` for Multi-Dispense. MM4 checks both the code
  and the dimensions at run time.
* The rest of row 1 and of column A are row and column labels for the person
  reading the file in a spreadsheet. MM4 ignores them and reads B2:M9.
* A channel's instruction is
  ``<destination well>;<volume>;<lead air gap>;<trail air gap>;<residual volume>``.
  The destination well is used only by Multi-Dispense. Volume is in microlitres
  and is always required; the rest are optional. For Multi-Dispense a channel
  may feed several destinations, separated by ``|``, and from MM4 1.4.7545 a
  destination may name its plate as ``Plate:Well;Volume``.
* The same instruction can be given as a method variable instead of a file:
  one line, the A1 code followed by the channels in row-major order, with none
  of the spreadsheet labels.

This module writes both forms and parses them back, so a worklist can be
checked as MM4 will read it rather than as we meant it.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field

#: A1 codes. Keyed by the kind of VVP command the worklist feeds.
CODES = {
    "aspirate": "VI",
    "dispense": "VI",
    "mix": "VI",
    "lld": "VI",
    "multi_dispense": "VMDI",
}

ROW_LETTERS = "ABCDEFGHIJKLMNOP"
WELL = re.compile(r"^([A-P])(\d{1,2})$")


class WorklistError(ValueError):
    """The worklist spec cannot be turned into a file MM4 would accept."""


@dataclass(frozen=True)
class Head:
    """A pipette head's channel grid. MM4 checks this against the hardware."""

    columns: int = 12
    rows: int = 8

    @property
    def channels(self) -> int:
        return self.columns * self.rows

    def names(self) -> list[str]:
        """Channel names in the order MM4 reads them: row major, A01, A02, ..."""
        return [f"{ROW_LETTERS[r]}{c + 1:02d}" for r in range(self.rows) for c in range(self.columns)]


@dataclass
class Dispense:
    """One destination of a Multi-Dispense channel."""

    well: str
    volume_ul: float
    plate: str | None = None

    def render(self) -> str:
        target = f"{self.plate}:{self.well}" if self.plate else self.well
        return f"{target};{_num(self.volume_ul)}"


@dataclass
class Channel:
    """One channel's instruction."""

    #: Channel name on the head (A01 .. H12), not a destination well.
    name: str
    volume_ul: float = 0.0
    lead_air_gap_ul: float = 0.0
    trail_air_gap_ul: float = 0.0
    #: None leaves it to MM4's internal tables.
    residual_ul: float | None = None
    #: Multi-Dispense only.
    dispenses: list[Dispense] = field(default_factory=list)

    def render(self, code: str) -> str:
        if code == "VMDI":
            return "|".join(d.render() for d in self.dispenses) if self.dispenses else ""
        parts = [_num(self.volume_ul)]
        tail = [self.lead_air_gap_ul, self.trail_air_gap_ul, self.residual_ul]
        # Optional fields default to 0 (residual: to MM4's tables), so only
        # write them when something after them needs a place.
        last = max((i for i, v in enumerate(tail) if v), default=-1)
        parts += [_num(v or 0) for v in tail[: last + 1]]
        return ";".join(parts)


@dataclass
class Worklist:
    """One VVP command's worth of channel instructions."""

    kind: str
    head: Head
    channels: list[Channel]
    #: The worktable plate the command runs on. Not part of the file: MM4 takes
    #: it from the step. Carried for the checks and for the person reading it.
    plate: str | None = None
    name: str = "worklist"

    @property
    def code(self) -> str:
        return CODES[self.kind]

    @property
    def a1(self) -> str:
        return f"{self.code};{self.head.columns};{self.head.rows}"

    def by_name(self) -> dict[str, Channel]:
        return {c.name: c for c in self.channels}

    # -------------------------------------------------------------- rendering
    def to_csv(self) -> str:
        """The spreadsheet form: A1 code, labels in row 1 and column A."""
        found = self.by_name()
        rows = [[self.a1] + [str(c + 1) for c in range(self.head.columns)]]
        for r in range(self.head.rows):
            letter = ROW_LETTERS[r]
            line = [letter]
            for c in range(self.head.columns):
                channel = found.get(f"{letter}{c + 1:02d}")
                line.append(channel.render(self.code) if channel else _empty(self.code))
            rows.append(line)
        out = io.StringIO(newline="")
        # MM4 reads a plain comma-delimited file; CRLF keeps it readable in
        # Notepad, which the vendor document asks people to edit it with.
        csv.writer(out, lineterminator="\r\n").writerows(rows)
        return out.getvalue()

    def to_method_variable(self) -> str:
        """The one-line form, for a method variable instead of a file."""
        found = self.by_name()
        cells = [
            (found[name].render(self.code) if name in found else _empty(self.code))
            for name in self.head.names()
        ]
        return ",".join([self.a1] + cells)

    # -------------------------------------------------------------- the spec
    @classmethod
    def from_spec(cls, spec: dict) -> "Worklist":
        if not isinstance(spec, dict):
            raise WorklistError("A worklist must be an object.")
        kind = str(spec.get("kind") or "").strip().lower()
        if kind not in CODES:
            raise WorklistError(f"kind must be one of: {', '.join(sorted(CODES))}.")

        head_spec = spec.get("head") or {}
        try:
            head = Head(int(head_spec.get("columns", 12)), int(head_spec.get("rows", 8)))
        except (TypeError, ValueError):
            raise WorklistError("head.columns and head.rows must be whole numbers.") from None
        if not (0 < head.columns <= 24 and 0 < head.rows <= len(ROW_LETTERS)):
            raise WorklistError(f"A head of {head.columns}x{head.rows} channels is not a shape MM4 uses.")

        raw = spec.get("channels")
        if not isinstance(raw, list) or not raw:
            raise WorklistError("channels must be a non-empty list.")

        valid = set(head.names())
        seen: set[str] = set()
        channels: list[Channel] = []
        for entry in raw:
            if not isinstance(entry, dict):
                raise WorklistError("Every channel must be an object.")
            name = _channel_name(entry.get("channel") or entry.get("name"))
            if name not in valid:
                raise WorklistError(f"{name} is not a channel on a {head.columns}x{head.rows} head.")
            if name in seen:
                raise WorklistError(f"Channel {name} is given twice.")
            seen.add(name)
            channels.append(_channel(entry, name, kind))

        return cls(
            kind=kind,
            head=head,
            channels=channels,
            plate=_text(spec.get("plate")),
            name=_text(spec.get("name")) or f"{kind}-worklist",
        )

    # -------------------------------------------------------------- parsing
    @classmethod
    def parse_csv(cls, text: str, kind: str | None = None) -> "Worklist":
        """Read a worklist back the way MM4 does: A1, then the grid."""
        rows = list(csv.reader(io.StringIO(text, newline="")))
        rows = [r for r in rows if any(cell.strip() for cell in r)]
        if not rows or not rows[0]:
            raise WorklistError("The worklist is empty.")
        code, columns, grid_rows = _parse_a1(rows[0][0])
        head = Head(columns, grid_rows)
        if len(rows) < head.rows + 1:
            raise WorklistError(f"{head.rows} rows of channels were expected, {len(rows) - 1} are present.")

        kind = kind or ("multi_dispense" if code == "VMDI" else "aspirate")
        if CODES[kind] != code:
            raise WorklistError(f"The file says {code}, which is not what a {kind} command reads.")

        channels = []
        for r in range(head.rows):
            line = rows[r + 1]
            for c in range(head.columns):
                cell = line[c + 1].strip() if len(line) > c + 1 else ""
                name = f"{ROW_LETTERS[r]}{c + 1:02d}"
                channel = _parse_cell(cell, name, code)
                if channel:
                    channels.append(channel)
        return cls(kind=kind, head=head, channels=channels, name="parsed")


# --------------------------------------------------------------------- bits
def _num(value: float) -> str:
    """Numbers the way the vendor's own examples write them: 20, 26.3, 0."""
    number = float(value)
    return str(int(number)) if number == int(number) else f"{number:g}"


def _empty(code: str) -> str:
    return "" if code == "VMDI" else "0"


def _text(value: object) -> str:
    return str(value).strip() if isinstance(value, (str, int, float)) else ""


def _channel_name(value: object) -> str:
    """A01, a1 and A1 all mean the same channel; MM4 writes A01."""
    match = WELL.match(_text(value).upper())
    if not match:
        raise WorklistError(f"{value!r} is not a channel name such as A01.")
    return f"{match.group(1)}{int(match.group(2)):02d}"


def _volume(value: object, what: str) -> float:
    try:
        volume = float(value)
    except (TypeError, ValueError):
        raise WorklistError(f"{what} must be a number of microlitres, not {value!r}.") from None
    if volume != volume or volume in (float("inf"), float("-inf")):
        raise WorklistError(f"{what} must be a real number.")
    if volume < 0:
        raise WorklistError(f"{what} cannot be negative.")
    return volume


def _channel(entry: dict, name: str, kind: str) -> Channel:
    if kind == "multi_dispense":
        raw = entry.get("dispenses")
        if not isinstance(raw, list) or not raw:
            raise WorklistError(f"Channel {name} needs at least one dispense.")
        dispenses = []
        for d in raw:
            if not isinstance(d, dict):
                raise WorklistError(f"Every dispense of channel {name} must be an object.")
            well = _channel_name(d.get("well"))
            plate = _text(d.get("plate")) or None
            if plate and (":" in plate or "|" in plate or ";" in plate or "," in plate):
                raise WorklistError(f"Plate name {plate!r} contains a character the format uses as a separator.")
            dispenses.append(Dispense(well, _volume(d.get("volume_ul"), f"{name} -> {well} volume"), plate))
        return Channel(name=name, dispenses=dispenses)

    return Channel(
        name=name,
        volume_ul=_volume(entry.get("volume_ul"), f"Channel {name} volume"),
        lead_air_gap_ul=_volume(entry.get("lead_air_gap_ul", 0) or 0, f"Channel {name} lead air gap"),
        trail_air_gap_ul=_volume(entry.get("trail_air_gap_ul", 0) or 0, f"Channel {name} trail air gap"),
        residual_ul=(
            None if entry.get("residual_ul") in (None, "")
            else _volume(entry.get("residual_ul"), f"Channel {name} residual volume")
        ),
    )


def _parse_a1(cell: str) -> tuple[str, int, int]:
    parts = [p.strip() for p in cell.strip().split(";")]
    if len(parts) != 3 or parts[0].upper() not in {"VI", "VMDI"}:
        raise WorklistError(f"Cell A1 should be a code and head size, such as VI;12;8, not {cell!r}.")
    try:
        return parts[0].upper(), int(parts[1]), int(parts[2])
    except ValueError:
        raise WorklistError(f"Cell A1 has a head size that is not whole numbers: {cell!r}.") from None


def _parse_cell(cell: str, name: str, code: str) -> Channel | None:
    if not cell or cell in {"0", "0.0"}:
        return None
    if code == "VMDI":
        dispenses = []
        for part in cell.split("|"):
            target, _, volume = part.strip().partition(";")
            if not volume:
                raise WorklistError(f"Channel {name} has a dispense with no volume: {part!r}.")
            plate, _, well = target.rpartition(":")
            dispenses.append(Dispense(_channel_name(well), _volume(volume, f"{name} volume"), plate or None))
        return Channel(name=name, dispenses=dispenses)

    fields = [f.strip() for f in cell.split(";")]
    return Channel(
        name=name,
        volume_ul=_volume(fields[0], f"Channel {name} volume"),
        lead_air_gap_ul=_volume(fields[1], f"Channel {name} lead air gap") if len(fields) > 1 and fields[1] else 0.0,
        trail_air_gap_ul=_volume(fields[2], f"Channel {name} trail air gap") if len(fields) > 2 and fields[2] else 0.0,
        residual_ul=_volume(fields[3], f"Channel {name} residual volume") if len(fields) > 3 and fields[3] else None,
    )
