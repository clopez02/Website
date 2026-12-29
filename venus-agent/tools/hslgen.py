"""Write VENUS HSL methods that call Hamilton's own step library.

The 1000 uL channel steps do not need hand-built .stp parameters: Hamilton
ships `HSLMlStarStepLib.hs_` (namespace `MlStar`), whose functions take the
sequence, volumes, channel pattern and liquid class as arguments and call the
step with parameter blocks Hamilton itself maintains. So a method here is an
.hsl that includes that library plus the empty .stp VENUS wants beside it.

Every step is wrapped in a Trace pair:

    AGENT|MOVE|seq=3|op=aspirate|labware=PlateRear|channels=10000000|volume_ul=50
    AGENT|DONE|seq=3

so a trace can be reconciled against what the method meant to do.
"""
from __future__ import annotations

import csv
import json
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

HAM = Path(r"C:\Program Files (x86)\Hamilton")
sys.path.insert(0, str(HAM / "PyBridge"))
from venus_bridge.hsl_sign import sign_bytes  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dilution                                 # noqa: E402
import hxcfg                                    # noqa: E402

#: VENUS wants an .stp beside every .hsl, even when no step keeps parameters here.
EXPECTED = Path(__file__).resolve().parent.parent / "expected"
#: Where generated methods and the practice layout live. The agent writes only here.
METHOD_DIR = HAM / "Methods" / "VenusAgent"
LAYOUT = METHOD_DIR / "VenusAgentPractice.lay"

EMPTY_STP = (b"\x02\x00\x01\x00\x01\x00\x00\x00\x11Method,Properties\x01\x00\x01\x00\x00\x00"
             b"\x08ReadOnly\x011\r\n")

#: Liquid class for 96 x 1000 uL high-volume tips with water. An empty string does NOT
#: mean "pick one automatically": VENUS aborts with "Definition for liquid class '' is
#: missing". Names come from environment/Liquids/HT.mdb.
WATER_JET = "HighVolume_Water_DispenseJet_Empty"
WATER_SURFACE = "HighVolume_Water_DispenseSurface_Empty"

#: Dispense mode must agree with the liquid class, or VENUS aborts with
#: "Different dispense mode used". 0 = Jet Part volume, 1 = Jet Empty tip,
#: 2 = Surface Part volume, 3 = Surface Empty tip. A *_DispenseJet_Empty class
#: needs mode 1; a *_DispenseSurface_Empty class needs mode 3.
JET_EMPTY, SURFACE_EMPTY = 1, 3

CHANNELS = 8
#: sequence counting: 0 the method sets the position, 1 the step advances it
MANUAL_COUNTING, AUTO_COUNTING = 0, 1

#: error handling: 1 abort method, 2 cancel step, 3 ignore and continue
ABORT, CANCEL, CONTINUE = 1, 2, 3
#: channel use: 1 = all sequence positions, 2 = channel pattern
ALL_POSITIONS, CHANNEL_PATTERN = 1, 2


def hsl(value) -> str:
    """How a value is written into a step call: a run-time one as its expression."""
    return value.hsl if isinstance(value, Dyn) else str(value)


def hsl_str(value) -> str:
    """The same, for a value the step wants as a string, such as a channel pattern."""
    return value.hsl if isinstance(value, Dyn) else f'"{value}"'


def pattern(*channels: int) -> str:
    """'1' for each channel named, '0' otherwise: pattern(1) -> '10000000'."""
    bits = ["0"] * CHANNELS
    for c in channels:
        if not 1 <= c <= CHANNELS:
            raise ValueError(f"channel {c} is outside 1..{CHANNELS}")
        bits[c - 1] = "1"
    return "".join(bits)


def first_n(n: int) -> str:
    return pattern(*range(1, n + 1))


@dataclass
class Dyn:
    """A value the method works out while it runs.

    `hsl` is the expression the method uses, e.g. a variable holding a channel
    pattern. `py` returns the same value for a given pass of the enclosing loop, so
    the expected results can be written out before the run even though the method
    decides them during it. If the two ever disagree, the trace check fails.
    """

    hsl: str
    py: object = None

    def value(self, i: int = 0):
        return self.py(i) if callable(self.py) else self.py


@dataclass
class _Loop:
    """Steps written inside an open `for` loop, waiting to be expanded."""

    var: str
    steps: list[dict]


@dataclass
class Method:
    """An HSL method built from library step calls."""

    name: str
    layout: Path = LAYOUT
    lines: list[str] = field(default_factory=list)
    globals_: list[str] = field(default_factory=list)
    decls: list[str] = field(default_factory=list)
    expected: list[dict] = field(default_factory=list)
    _seq: int = 0
    _seqs: set[str] = field(default_factory=set)
    _positions: dict[str, list[str]] = field(default_factory=dict)
    arrays: list[str] = field(default_factory=list)
    _loop: '_Loop | None' = None
    _skip: int = 0

    # ------------------------------------------------------------ settings
    def dilution_settings(self, wells: int = 96, factor: str = "dilutionFactor") -> None:
        """Put the shared dilution settings and math at the top of the method.

        Settings first, then the lines that follow from them, so a scientist
        changes a number and never the logic. Same names and same formulas as
        the EVO agent's `local/evo_helper/dilution.py`; see `tools/dilution.py`.
        `factor` is the variable the method fills from a menu, a file or an
        input, and it has to exist before this runs.
        """
        for name in dilution.NAMES:
            if name != factor and f"variable {name};" not in self.decls:
                self.decls.append(f"variable {name};")
        self.lines += dilution.settings_hsl(wells)
        self.lines.append(
            f'Trace("AGENT|SETTINGS|volTotalUV=", volTotalUV_, "|baseDF=", baseDF_, "|volMin=", volMin_);'
            .replace("volTotalUV_", "volTotalUV").replace("baseDF_", "baseDF").replace("volMin_", "volMin"))
        self.lines += dilution.math_hsl()
        self.lines.append(
            'Trace("AGENT|DILUTION|factor=", dilutionFactor, "|steps=", nSteps, '
            '"|sample=", volSampleR, "|buffer=", volBufferR);'.replace("dilutionFactor", factor))

    # ------------------------------------------------------------ plumbing
    def sequence(self, labware: str) -> str:
        """How a deck sequence is named in HSL: a member of the device.

        Sequences are not declared in the method. They come from the layout
        through `global device ML_STAR(...)` and are addressed as
        `ML_STAR.<sequence name>`, the same way the Method Editor writes them.
        Declaring `sequence seqX("layout.lay", "Name")` is a compile error
        ("too many arguments") -- see lessons/02-one-channel.md.
        """
        self._seqs.add(labware)
        return f"ML_STAR.{labware}"

    def add_global(self, decl: str) -> None:
        self.globals_.append(decl)

    def code(self, line: str) -> None:
        self.lines.append(line)

    def trace(self, text: str) -> None:
        self.lines.append(f'Trace("{text}");')

    def _move_trace(self, n: int, op: str, facts: dict) -> str:
        """The MOVE line for a step, reading any run-time value out of the method.

        Trace("AGENT|MOVE|seq=3|op=aspirate|labware=PlateRear|channels=", pat,
              "|position=", col*8+1);
        """
        literal: list[str] = [f"AGENT|MOVE|seq={n}|op={op}"]
        out: list[str] = []
        for k, v in facts.items():
            expr = v.hsl if isinstance(v, Dyn) else (
                v if k == "position" and isinstance(v, str) and v and not v.isdigit() else None)
            if expr is not None:
                literal.append(f"|{k}=")
                out += ['"' + "".join(literal) + '"', expr]
                literal = []
            elif v != "":
                literal.append(f"|{k}={v}")
        if literal:
            out.append('"' + "".join(literal) + '"')
        return f"Trace({', '.join(out)});"

    def layout_positions(self, labware: str) -> list[str]:
        """The position ids of a layout sequence, in order (A1, B1, ... or 1, 2, ...)."""
        if not self._positions:
            kv = hxcfg.read(self.layout)
            for i in range(1, int(kv.get("Seq.Cnt", "0")) + 1):
                self._positions[kv[f"Seq.{i}.Name"]] = [
                    kv[f"Seq.{i}.Item.{j}.PosId"] for j in range(1, int(kv[f"Seq.{i}.Cnt"]) + 1)]
        return self._positions.get(labware, [])

    def wells(self, labware: str, channels: str, start: int = 1) -> dict[int, str]:
        """channel -> position id, for a step in channel-pattern mode.

        Checked in simulation (lessons/00-practice-deck.md): the sequence position a
        channel visits is `current position + channel number - 1`, NOT the next free
        position. Channel 7 on a sequence sitting at position 1 goes to position 7,
        whether or not channels 2-6 are in the pattern. A channel whose position falls
        past the end of the sequence is skipped in silence, with no error, so the
        expected rows below are what catches it.
        """
        pos = self.layout_positions(labware)
        out: dict[int, str] = {}
        for ch, used in enumerate(channels, start=1):
            if used == "1":
                idx = start - 1 + (ch - 1)
                out[ch] = pos[idx] if idx < len(pos) else f"<past the end of {labware}>"
        return out

    def _step(self, op: str, body: list[str], **facts) -> int:
        self._seq += 1
        n = self._seq
        self.lines.append(self._move_trace(n, op, facts))
        self.lines.extend(body)
        self.trace(f"AGENT|DONE|seq={n}")
        entry = {"seq": n, "op": op, **facts}
        if self._skip:
            pass                                    # inside an `if` this run does not take
        elif self._loop is not None:
            self._loop.steps.append(entry)          # expanded when the loop closes
        else:
            self.expected.append(self.occurrence(entry))
        return n

    def occurrence(self, entry: dict, bindings: dict[str, int] | None = None) -> dict:
        """One expected pass through a step, with its position resolved to a number.

        A position may be an expression in the loop variable, e.g. `col*8+1`. The same
        expression drives the HSL and the expectation, so the two cannot drift.
        """
        i = next(iter(bindings.values())) if bindings else 0
        out = {k: (v.value(i) if isinstance(v, Dyn) else v) for k, v in entry.items()}
        labware, channels = out.get("labware"), out.get("channels")
        pos = out.get("position", "")
        if bindings and isinstance(pos, str) and pos != "":
            out["position"] = pos = int(eval(pos, {"__builtins__": {}}, dict(bindings)))  # noqa: S307
        if labware and channels and str(pos) != "":
            start = int(pos)
            out["per_channel"] = [
                {"channel": ch, "labware": labware, "position": well,
                 "volume_ul": out.get("volume_ul")}
                for ch, well in self.wells(labware, channels, start).items()]
        return out

    @contextmanager
    def when(self, condition: str, taken: bool):
        """An HSL `if`. The method always carries the block; the expectations carry it
        only when `taken`, which is what this run's inputs make of the condition."""
        self.code(f"if ({condition})")
        self.code("{")
        self._skip += 0 if taken else 1
        try:
            yield
        finally:
            self._skip -= 0 if taken else 1
        self.code("}")

    @contextmanager
    def loop(self, var: str, count: int, start: int = 0, bound: str | None = None):
        """An HSL `for` loop. The body is written once; the expectations are written
        once per pass, so a loop and the unrolled version of it compare as equal.

        `bound` is an HSL expression for a count the method works out while it runs,
        such as the number of columns for a sample count. `count` is then how many
        passes the expectations are written for, which is the same number worked out
        in Python for the inputs this run will use.
        """
        if self._loop is not None:
            raise RuntimeError("nested loops are not supported yet")
        self.add_global(f"variable {var};")
        self.trace(f"AGENT|LOOP|var={var}|count={count}|start={start}")
        self.code(f"for ({var} = {start}; {var} < {bound or start + count}; {var}++)")
        self.code("{")
        self._loop = _Loop(var, [])
        try:
            yield self._loop
        finally:
            body, self._loop = self._loop, None
        self.code("}")
        for i in range(start, start + count) if not self._skip else ():
            for entry in body.steps:
                occ = self.occurrence(entry, {var: i})
                occ[var] = i
                self.expected.append(occ)

    # --------------------------------------------------------------- steps
    def initialize(self) -> int:
        return self._step("initialize",
                          [f"MlStar::StepInitialize2(ML_STAR, 0, {ABORT}, 60);"],
                          what="instrument")

    def tip_pickup(self, rack: str, channels: str, position: int | str | None = None,
                   on_error: int = ABORT) -> int:
        var = self.sequence(rack)
        body = []
        if position is not None:
            body.append(f"{var}.SetCurrentPosition({position});")
        # Sequence counting 1 (automatic): the rack advances past the tips just taken.
        # With manual counting every pick-up comes back to position 1 and the method
        # keeps reaching for tips it has already used.
        body.append(f'MlStar::StepTipPickup(ML_STAR, {var}, {AUTO_COUNTING}, '
                    f"{hsl_str(channels)}, {CHANNEL_PATTERN}, {on_error}, 60);")
        return self._step("tip_pickup", body, labware=rack, channels=channels,
                          position=position if position is not None else "")

    def tip_eject(self, channels: str, on_error: int = ABORT) -> int:
        var = self.sequence("Waste")
        return self._step("tip_eject",
                          [f'MlStar::StepTipEject(ML_STAR, 1, {var}, 0, {hsl_str(channels)}, '
                           f"{CHANNEL_PATTERN}, {on_error}, 60);"],
                          channels=channels)

    def aspirate(self, labware: str, volume: float | str, channels: str,
                 position: int | str | None = None, liquid_class: str = WATER_JET,
                 fluid_height: float = 2.0, mix_cycles: int = 0,
                 mix_volume: float = 0.0, on_error: int = ABORT) -> int:
        var = self.sequence(labware)
        body = []
        if position is not None:
            body.append(f"{var}.SetCurrentPosition({position});")
        # cLLD off and a fixed fluid height: simulation has no real liquid level.
        body.append(f'MlStar::StepAspirate(ML_STAR, {var}, 0, {hsl(volume)}, 0, 0, 0, 0, '
                    f'{fluid_height}, 0, {hsl_str(channels)}, {CHANNEL_PATTERN}, 0, '
                    f'{mix_cycles}, 0, {mix_volume}, "{liquid_class}", {on_error}, 60);')
        return self._step("aspirate", body, labware=labware, channels=channels,
                          volume_ul=volume, position=position if position is not None else "")

    def dispense(self, labware: str, volume: float | str, channels: str,
                 position: int | str | None = None, liquid_class: str = WATER_JET,
                 fluid_height: float = 2.0, mix_cycles: int = 0,
                 mix_volume: float = 0.0, mode: int = JET_EMPTY, on_error: int = ABORT) -> int:
        var = self.sequence(labware)
        body = []
        if position is not None:
            body.append(f"{var}.SetCurrentPosition({position});")
        body.append(f'MlStar::StepDispense(ML_STAR, {var}, 0, {hsl(volume)}, {mode}, 0, 0, '
                    f'{fluid_height}, {hsl_str(channels)}, {CHANNEL_PATTERN}, 0, '
                    f'{mix_cycles}, 0, {mix_volume}, "{liquid_class}", {on_error}, 60);')
        return self._step("dispense", body, labware=labware, channels=channels,
                          volume_ul=volume, position=position if position is not None else "")

    def volume_array(self, volumes: list[float]) -> str:
        """Declare an HSL array holding one volume per channel, and return its name.

        Index 0 is channel 1. An array has to be sized before anything is put in it:
        SetAt on an unsized array aborts the run with "array reference out of bound".
        """
        name = f"vols{len(self.arrays) + 1}"
        self.arrays.append(name)
        self.add_global(f"variable {name}[];")
        self.code(f"{name}.SetSize({len(volumes)});")
        for i, v in enumerate(volumes):
            self.code(f"{name}.SetAt({i}, {v});")
        return name

    def _each(self, op: str, call: str, labware: str, volumes: list[float] | str,
              channels: str, position: int | str | None) -> int:
        var = self.sequence(labware)
        name = self.volume_array(volumes) if isinstance(volumes, list) else volumes
        body = []
        if position is not None:
            body.append(f"{var}.SetCurrentPosition({position});")
        body.append(call.format(seq=var, vols=name))
        n = self._step(op, body, labware=labware, channels=channels,
                       volume_ul="per_channel",
                       position=position if position is not None else "")
        if isinstance(volumes, list):
            for row in self.expected[-1].get("per_channel", []):
                row["volume_ul"] = volumes[row["channel"] - 1]
        return n

    def aspirate_each(self, labware: str, volumes: list[float] | str, channels: str,
                      position: int | str | None = None, liquid_class: str = WATER_JET,
                      fluid_height: float = 2.0, on_error: int = ABORT) -> int:
        """StepAspirateEx: one volume per channel, from an HSL array."""
        return self._each("aspirate",
                          'MlStar::StepAspirateEx(ML_STAR, {seq}, 0, {vols}, 0, 0, 0, 0, '
                          f'{fluid_height}, 0, {hsl_str(channels)}, {CHANNEL_PATTERN}, 0, 0, 0, 0, '
                          f'"{liquid_class}", {on_error}, 60);',
                          labware, volumes, channels, position)

    def dispense_each(self, labware: str, volumes: list[float] | str, channels: str,
                      position: int | str | None = None, liquid_class: str = WATER_JET,
                      fluid_height: float = 2.0, mode: int = JET_EMPTY,
                      on_error: int = ABORT) -> int:
        """StepDispenseEx: one volume per channel, from an HSL array."""
        return self._each("dispense",
                          'MlStar::StepDispenseEx(ML_STAR, {seq}, 0, {vols}, '
                          f'{mode}, 0, 0, {fluid_height}, {hsl_str(channels)}, {CHANNEL_PATTERN}, '
                          f'0, 0, 0, 0, "{liquid_class}", {on_error}, 60);',
                          labware, volumes, channels, position)

    # -------------------------------------------------------------- output
    def hsl(self) -> str:
        lay = str(self.layout).replace("\\", "\\\\")
        out = [
            f'global device ML_STAR ("{lay}", "ML_STAR", hslTrue);',
            'namespace _Method { #include "HSLMETEDLib.hs_" }',
            'namespace _Method { #include "HSLMlStarStepLib.hs_" }',
        ]
        out += self.globals_
        out += ["namespace _Method { method main( ) void {"]
        out += [f"  {d}" for d in self.decls]
        out.append(f'  Trace("AGENT|START|method={self.name}|steps={self._seq}");')
        out += [f"  {l}" for l in self.lines]
        out.append(f'  Trace("AGENT|END|method={self.name}|status=OK");')
        out.append("} }")
        return "\r\n".join(out) + "\r\n"

    def write(self, out_dir: Path, expected_dir: Path | None = None) -> Path:
        """Write the signed method, and the expected results beside it.

        The expected results are written before the run on purpose: they are what
        check_trace.py reconciles the trace against (check 1 in TASKS.md).
        """
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        hsl = out_dir / f"{self.name}.hsl"
        hsl.write_bytes(sign_bytes(self.hsl().encode("cp1252"), "//"))
        hsl.with_suffix(".stp").write_bytes(sign_bytes(EMPTY_STP, "*"))

        exp_dir = Path(expected_dir) if expected_dir else EXPECTED
        exp_dir.mkdir(parents=True, exist_ok=True)
        (exp_dir / f"{self.name}.json").write_text(
            json.dumps({"method": self.name, "layout": str(self.layout),
                        "steps": self.expected}, indent=2), encoding="utf-8")
        rows = [{"seq": s["seq"], "op": s["op"], **c}
                for s in self.expected for c in s.get("per_channel", [])]
        if rows:
            with (exp_dir / f"{self.name}.csv").open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
        return hsl
