"""EVOware worklists (.gwl): A, D and W records.

Format: EVOware 2.8 help, 15.27.2. Positions count from 1, down each column.
"""
from __future__ import annotations

from .plan import Plan, Transfer, groups
from .worktable import EvoError


def num(value: float) -> str:
    return f"{round(value, 3):.3f}".rstrip("0").rstrip(".")


def write_gwl(plan: Plan) -> str:
    lines = []
    for n, group in enumerate(groups(plan.transfers)):       # one tip for a group: the W comes after its last pass
        tip = n % plan.channels
        for t, kind, label, pos in ((t, *x) for t in group for x in (("A", t.source, t.source_pos or tip + 1), ("D", t.dest, t.dest_pos))):
            rack = plan.placed[label].type
            for text in (label, rack, plan.liquid_class):
                if len(text) > 32 or ";" in text:
                    raise EvoError(f"{text!r} cannot go in a worklist: 32 characters at most, no semicolons.")
            lines.append(f"{kind};{label};;{rack};{pos};;{num(t.volume_ul)};{plan.liquid_class};;{1 << tip}")
        lines.append("W;")
    return "\r\n".join(lines) + "\r\n"


def read_gwl(text: str, plan: Plan) -> list[Transfer]:
    """Reads a worklist back into transfers, the way the format describes it."""
    out, held = [], None
    for n, line in enumerate(text.splitlines(), 1):
        f = line.split(";")
        if f[0] in ("C", "W", "B", "F", ""):
            if f[0] == "W":
                held = None
            continue
        if f[0] not in ("A", "D") or len(f) < 7:
            raise EvoError(f"Worklist line {n} is not a record this helper writes.")
        label, pos, volume = f[1], int(f[4]), float(f[6])
        if label not in plan.placed or plan.placed[label].type != f[3]:
            raise EvoError(f"Worklist line {n}: {label} is not a {f[3]} on this worktable.")
        if not 1 <= pos <= plan.kind(label).positions:
            raise EvoError(f"Worklist line {n}: {label} has no position {pos}.")
        if f[0] == "A":
            held = (label, 0 if plan.kind(label).is_trough else pos, volume)
        elif held is None or volume > held[2] + 1e-6:
            raise EvoError(f"Worklist line {n} dispenses more than the tip holds.")
        else:
            out.append(Transfer(held[0], held[1], label, pos, volume))
            held = (held[0], held[1], held[2] - volume)
    return out
