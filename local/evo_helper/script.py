"""EVOware script steps, for a script an operator opens in the Script Editor.

Step syntax: EVOware 2.8 help A.15.4, and the step templates in Evoware.exe for
the ones the help leaves out (GetDITI2, BeginLoop, EndLoop, Group). Repeated
passes become a loop, because a person has to read and change this.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pathlib import Path

from .plan import Plan, Transfer
from .worklist import num
from .worktable import EvoError, LabwareType, well_name

#: From the help's own examples: 10 uL of air at 70 uL/s after a tip change.
AIR_GAP, AIR_SPEED = "10", "70"


@dataclass(frozen=True)
class Pass:
    """One trip of the arm: tips 1..n, neighbouring wells in one column."""
    source: str
    source_at: int                 # first position, 0 for a trough
    dest: str
    dest_at: int
    volumes: tuple[float, ...]


def selection(kind: LabwareType, positions: list[int]) -> str:
    """The wellSelection string, help A.15.3: 7 wells to a character."""
    bits = [0] * -(-kind.positions // 7)
    for p in positions:
        bits[(p - 1) // 7] |= 1 << ((p - 1) % 7)
    return f"{kind.columns:02X}{kind.rows:02X}" + "".join(chr(48 + b) for b in bits)


def read_selection(text: str, kind: LabwareType) -> list[int]:
    if text[:4] != f"{kind.columns:02X}{kind.rows:02X}" or len(text) != 4 + -(-kind.positions // 7):
        raise EvoError(f"Well selection {text!r} does not fit {kind.name}.")
    found = [i * 7 + b + 1 for i, c in enumerate(text[4:]) for b in range(7) if (ord(c) - 48) >> b & 1]
    if found and found[-1] > kind.positions:
        raise EvoError(f"Well selection {text!r} goes past the last well of {kind.name}.")
    return found


def passes(plan: Plan) -> list[Pass]:
    """Group transfers, in the order given, into as few passes as line up."""
    out: list[Pass] = []
    for t in plan.transfers:
        last = out[-1] if out else None
        if last and _extends(last, t, plan):
            out[-1] = Pass(last.source, last.source_at, last.dest, last.dest_at,
                           last.volumes + (t.volume_ul,))
        else:
            out.append(Pass(t.source, t.source_pos, t.dest, t.dest_pos, (t.volume_ul,)))
    return out


def _extends(p: Pass, t: Transfer, plan: Plan) -> bool:
    n = len(p.volumes)

    def next_in_column(label: str, first: int, pos: int) -> bool:
        rows = plan.kind(label).rows
        return pos == first + n and (first - 1) // rows == (pos - 1) // rows

    return (n < plan.channels and (t.source, t.dest) == (p.source, p.dest)
            and next_in_column(p.dest, p.dest_at, t.dest_pos)
            and (t.source_pos == 0 or next_in_column(p.source, p.source_at, t.source_pos)))


def _column_step(a: Pass, b: Pass, plan: Plan) -> tuple[int, int] | None:
    """Columns moved from a to b, or None if b is not the same pass moved along."""
    if (a.source, a.dest, a.volumes) != (b.source, b.dest, b.volumes):
        return None
    s, sr = divmod(b.source_at - a.source_at, plan.kind(a.source).rows) if a.source_at else (0, 0)
    d, dr = divmod(b.dest_at - a.dest_at, plan.kind(a.dest).rows)
    return (s, d) if not sr and not dr and s >= 0 and d >= 0 and s + d > 0 else None


def write_steps(plan: Plan) -> list[str]:
    todo = passes(plan)
    waste = plan.placed[plan.waste]
    # EVOware drops characters it cannot show, so names are kept plain.
    title = re.sub(r"[^A-Za-z0-9 ._-]", " ", plan.name)[:60]
    lines = [f'Comment("{title}: {len(plan.transfers)} transfers");']
    at = loops = 0
    while at < len(todo):
        first, count = todo[at], 1
        step = _column_step(first, todo[at + 1], plan) if at + 1 < len(todo) else None
        while step and at + count < len(todo) \
                and _column_step(todo[at + count - 1], todo[at + count], plan) == step:
            count += 1
        loop = ""
        lines.append(f'Comment("{_describe(first, count, plan)}");')
        if count > 1:
            loops += 1
            loop = f"columns{loops}"
            lines.append(f'BeginLoop("{count}","{loop}");')
        mask = (1 << len(first.volumes)) - 1
        lines += [
            f'GetDITI2({mask},"{plan.tip_type}",0,0,{AIR_GAP},{AIR_SPEED});',
            _move("Aspirate", plan, mask, first.source, first.source_at, first.volumes, loop, step and step[0]),
            _move("Dispense", plan, mask, first.dest, first.dest_at, first.volumes, loop, step and step[1]),
            f"DropDITI({mask},{waste.grid},{waste.site},{AIR_GAP},{AIR_SPEED},0);",
        ]
        if loop:
            lines.append("EndLoop();")
        at += count
    return lines


def _describe(p: Pass, count: int, plan: Plan) -> str:
    n = len(p.volumes)
    source = p.source if not p.source_at else f"{p.source} {well_name(p.source_at, plan.kind(p.source))}"
    volume = num(p.volumes[0]) if len(set(p.volumes)) == 1 else f"{num(min(p.volumes))} to {num(max(p.volumes))}"
    text = f"{volume} uL, {source} to {p.dest} {well_name(p.dest_at, plan.kind(p.dest))}, {n} tips"
    return text + (f", {count} columns" if count > 1 else "")


def _move(command: str, plan: Plan, mask: int, label: str, at: int, volumes, loop: str, step) -> str:
    place, kind = plan.placed[label], plan.kind(label)
    wells = list(range(at or 1, (at or 1) + len(volumes)))
    amounts = ",".join(f'"{num(v)}"' for v in volumes) + ",0" * (12 - len(volumes))
    options = f'1,"{loop}",0,{step}' if loop and step else "0"
    return (f'{command}({mask},"{plan.liquid_class}",{amounts},{place.grid},{place.site},1,'
            f'"{selection(kind, wells)}",{options},0);')


# ---------------------------------------------------------------- reading back
def _args(line: str) -> tuple[str, list[str]]:
    m = re.fullmatch(r"(\w+)\((.*)\);", line, re.S)
    if not m:
        raise EvoError(f"Not a script step: {line[:60]!r}")
    return m[1], [a.strip('"') for a in re.findall(r'"[^"]*"|[^,]+', m[2])]


def read_steps_back(lines: list[str], plan: Plan, turn: dict[str, int] | None = None) -> tuple[list[Transfer], int]:
    """Plays the steps through, loops and all. Returns transfers and tips used.

    This is our reading of the steps, not EVOware's. `turn` places steps taken out
    of a loop. A channel given 0 uL moves nothing.
    """
    at_place = {(p.grid, p.site): p.label for p in plan.placed.values()}
    out: list[Transfer] = []
    held: dict[int, tuple[str, int, float] | None] = {}      # tip -> what is in it
    types: dict[int, str] = {}                               # tip -> its type
    used = 0

    def play(block: list[str], loops: dict[str, int]) -> None:
        nonlocal used
        i = 0
        while i < len(block):
            name, a = _args(block[i])
            if name == "BeginLoop":
                depth, end = 1, i
                while depth:
                    end += 1
                    if end == len(block):
                        raise EvoError(f"Loop {a[1]} never ends.")
                    depth += block[end].startswith("BeginLoop(") - block[end].startswith("EndLoop(")
                for turn in range(int(a[0])):
                    play(block[i + 1:end], {**loops, a[1]: turn})
                i = end
            elif name == "GetDITI2":
                for tip in _tips(a[0]):
                    if tip in held:
                        raise EvoError(f"Tip {tip + 1} is picked up twice.")
                    held[tip], types[tip], used = None, a[1], used + 1
            elif name == "DropDITI":
                for tip in _tips(a[0]):
                    if tip not in held:
                        raise EvoError(f"Tip {tip + 1} is dropped but was never picked up.")
                    del held[tip]
            elif name in ("Aspirate", "Dispense"):
                move(name, a, loops)
            elif name == "Mix":                    # moves nothing to another well
                if any(tip not in held for tip in _tips(a[0])):
                    raise EvoError("Mix with no tip on.")
            elif name != "Comment":
                raise EvoError(f"{name} is not a step this helper writes.")
            i += 1

    def move(name: str, a: list[str], loops: dict[str, int]) -> None:
        label = at_place[(int(a[14]), int(a[15]))]
        kind, tips = plan.kind(label), _tips(a[0])
        if a[1] not in plan.tools or any(types.get(t, plan.tools[a[1]].tip_type) != plan.tools[a[1]].tip_type for t in tips):
            raise EvoError(f"{name} on {label} uses {a[1]!r} with the wrong tip.")
        wells = read_selection(a[17], kind)
        shift = 0
        for k in range(int(a[18])):
            loop, action, by = a[19 + 3 * k:22 + 3 * k]
            if action != "0":
                raise EvoError("Only loops along columns are written here.")
            shift += loops[loop] * int(by) * kind.rows
        if len(wells) != len(tips):
            raise EvoError(f"{name} on {label} uses {len(tips)} tips for {len(wells)} wells.")
        for tip, well in zip(tips, wells):
            well, volume = well + shift, float(a[2 + tip])
            if well > kind.positions:
                raise EvoError(f"{name} runs off the end of {label}.")
            if tip not in held:
                raise EvoError(f"{name} on {label} with no tip on channel {tip + 1}.")
            if name == "Aspirate":
                held[tip] = (label, 0 if kind.is_trough else well, volume)
            elif volume:
                have = held[tip]
                if have is None or volume > have[2] + 1e-6:
                    raise EvoError(f"Channel {tip + 1} dispenses more than it holds.")
                out.append(Transfer(have[0], have[1], label, well, volume, a[1]))
                held[tip] = (have[0], have[1], have[2] - volume)

    play(lines, turn or {})
    if held:
        raise EvoError("The script ends with tips still on.")
    return out, used


def _tips(mask: str) -> list[int]:
    return [i for i in range(8) if int(mask) >> i & 1]


def loader_steps(plan: Plan, gwl: Path) -> list[str]:
    """Two Worklist steps, as the Script Editor writes them: load the file, then run it.

    The path is not in quotes in EVOware's own line, so a comma would split it."""
    if any(c in str(gwl) for c in ',;"~') or not str(gwl).isascii():
        raise EvoError(f"EVOware could misread this path, so use a plainer one: {gwl}")
    waste, mask = plan.placed[plan.waste], (1 << plan.channels) - 1
    tips = (f'GetDITI2({mask},"{plan.tip_type}",0,0,{AIR_GAP},{AIR_SPEED});'
            f"DropDITI({mask},{waste.grid},{waste.site},{AIR_GAP},{AIR_SPEED},0);")
    return [f'Comment("Run {gwl.name}: {len(plan.transfers)} transfers");',
            f'Worklist(0,{gwl},{mask},"{plan.liquid_class}",0,0);{tips}',
            f'Worklist(1,,0,"",0,0);{tips}']
