"""Turns a request into checked transfers. Both outputs start from this."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import groupby
from pathlib import Path

from .config import Config
from .worktable import (EvoError, LabwareType, Placed, read_labware, read_liquid_classes, read_syringe, read_tip_loads,
                        read_worktable, well_index)


@dataclass(frozen=True)
class Transfer:
    source: str
    source_pos: int      # 0 for a trough: any position is the same liquid
    dest: str
    dest_pos: int
    volume_ul: float
    liquid_class: str = field(default="", compare=False)     # empty: the plan's own


def groups(transfers: list[Transfer]) -> list[list[Transfer]]:
    """Transfers that follow each other between the same two wells. Each group is one tip."""
    return [list(g) for _, g in groupby(transfers, lambda t: (t.source, t.source_pos, t.dest, t.dest_pos))]


@dataclass
class Plan:
    name: str
    worktable: Path
    liquid_class: str
    tip_type: str
    channels: int
    waste: str
    transfers: list[Transfer]
    placed: dict[str, Placed]
    types: dict[str, LabwareType]
    liquid_ranges: list[tuple[str, float, float]]
    tip_loads: list[tuple[float, float, float, float, float]]
    syringe_ul: float = float("inf")
    second: Plan | None = None       # the same deck with another tip and liquid class, for some of the transfers

    @property
    def tools(self) -> dict[str, Plan]:
        """Liquid class -> the plan whose tip goes with it."""
        return {p.liquid_class: p for p in (self, self.second) if p}

    def tool(self, transfer: Transfer) -> Plan:
        return self.tools[transfer.liquid_class or self.liquid_class]

    @property
    def holds_ul(self) -> float:
        """What a channel can take up, extra liquid and air included: the tip or the syringe, whichever is less."""
        return min(self.types[self.tip_type].tip_capacity_ul, self.syringe_ul)

    def tips_there(self) -> int:
        return sum(p.type == self.tip_type for p in self.placed.values()) * self.types[self.tip_type].positions

    def tip_load(self, volume: float) -> float:
        """What is really in the tip, extra liquid and air gap included."""
        for low, high, offset, factor, air in self.tip_loads:
            if low <= volume < high:
                return volume * factor + offset + air
        return volume

    def kind(self, label: str) -> LabwareType:
        return self.types[self.placed[label].type]


def worktable_path(name: object, config: Config) -> Path:
    path = (config.scripts / str(name)).resolve()
    if config.scripts.resolve() not in path.parents or path.suffix.lower() != ".esc":
        raise EvoError("worktable must be the name of an .esc file in EVOware's scripts folder.")
    if not path.is_file():
        raise EvoError(f"There is no script called {name} in EVOware's scripts folder.")
    return path


def questions(spec: dict, config: Config) -> list[dict]:
    """What is still missing. Asked about, never filled in."""
    out = []

    def ask(field, question, why, suggestions=()):
        out.append({"field": field, "question": question, "why": why, "suggestions": list(suggestions)})

    placed: list[Placed] = []
    if not spec.get("worktable"):
        ask("worktable", "Which EVOware script has the worktable to use?",
            "Labware positions come from a worktable you built, not from a guess.",
            sorted(p.name for p in config.scripts.glob("*.esc")) if config.scripts.is_dir() else [])
    else:
        placed = read_worktable(worktable_path(spec["worktable"], config))
    tips = spec.get("tips") or {}
    types = read_labware(config.database) if placed else {}
    if not tips.get("type"):
        ask("tips.type", "Which disposable tip should it use?",
            "It decides what a channel can hold and which liquid classes fit.",
            sorted({p.type for p in placed if types.get(p.type) and types[p.type].tip_capacity_ul}))
    if not tips.get("channels"):
        ask("tips.channels", "How many channels does the LiHa have?",
            "It sets how many wells one pass can cover.", ["8", "4", "2"])
    if not spec.get("liquid_class"):
        ask("liquid_class", "Which liquid class?",
            "It sets speeds, heights and detection. A wrong one runs without an error and pipettes badly.",
            ["Water free dispense", "Water wet contact", "DMSO free dispense"])
    if not spec.get("waste"):
        ask("waste", "Where do used tips go? Give the label on the worktable.",
            "The drop position is written into the script.",
            [p.label for p in placed if "DiTi Waste" in p.type and p.label])
    rows = spec.get("transfers")
    if not isinstance(rows, list) or not rows:
        ask("transfers", "What goes from where to where, and how much?",
            "Each transfer needs a source, a destination and a volume in uL.")
    else:
        for n, row in enumerate(rows, 1):
            gaps = [k for k in ("source", "dest", "dest_well", "volume_ul")
                    if not isinstance(row, dict) or row.get(k) in (None, "")]
            if gaps:
                ask(f"transfers[{n}]", f"Transfer {n} is missing {', '.join(gaps)}.",
                    "A gap here would otherwise become a guess.")
                break
    return out


def add_tool(plan: Plan, tip: str, liquid_class: str, config: Config) -> Plan:
    """The plan with a second tip and liquid class beside its own."""
    if not plan.types.get(tip) or not plan.types[tip].tip_capacity_ul or not any(p.type == tip for p in plan.placed.values()):
        raise EvoError(f"There is no rack of {tip} on {plan.worktable.name}.")
    classes = read_liquid_classes(config.database)
    if liquid_class not in classes:
        raise EvoError(f"There is no liquid class called {liquid_class!r} on this PC.")
    if liquid_class == plan.liquid_class:
        raise EvoError("The two tips need two different liquid classes.")
    return replace(plan, second=replace(plan, tip_type=tip, liquid_class=liquid_class, liquid_ranges=classes[liquid_class],
                                        tip_loads=read_tip_loads(config.database, liquid_class), second=None))


def make_plan(spec: dict, config: Config) -> Plan:
    missing = questions(spec, config)
    if missing:
        raise EvoError("Still needed: " + " ".join(q["question"] for q in missing))
    path = worktable_path(spec["worktable"], config)
    types = read_labware(config.database)
    placed: dict[str, Placed] = {}
    repeated = set()
    for item in read_worktable(path):
        if item.label:
            repeated |= {item.label} & placed.keys()
            placed[item.label] = item

    def find(label: object) -> LabwareType:
        label = str(label)
        if label not in placed:
            raise EvoError(f"No labware is labelled {label!r} on {path.name}. "
                           f"Labels there: {', '.join(sorted(placed))}.")
        if label in repeated:
            raise EvoError(f"{label!r} is on the worktable more than once, so it does not name one place.")
        if placed[label].type not in types:
            raise EvoError(f"{placed[label].type} is not in this PC's labware list.")
        return types[placed[label].type]

    tip = str(spec["tips"]["type"])
    if tip not in types or not types[tip].tip_capacity_ul:
        raise EvoError(f"{tip!r} is not a disposable tip type on this PC.")
    if not any(p.type == tip for p in placed.values()):
        raise EvoError(f"There is no rack of {tip} on {path.name}.")
    try:
        channels = int(spec["tips"]["channels"])
    except (TypeError, ValueError):
        raise EvoError("tips.channels must be a number.") from None
    if not 1 <= channels <= 8:
        raise EvoError("tips.channels must be between 1 and 8.")
    classes = read_liquid_classes(config.database)
    if spec["liquid_class"] not in classes:
        raise EvoError(f"There is no liquid class called {spec['liquid_class']!r} on this PC.")
    if "DiTi Waste" not in find(spec["waste"]).name:
        raise EvoError(f"{spec['waste']!r} is not a tip waste position.")

    transfers = []
    for n, row in enumerate(spec["transfers"], 1):
        source, dest = find(row["source"]), find(row["dest"])
        if not source.is_trough and row.get("source_well") in (None, ""):
            raise EvoError(f"Transfer {n} needs a source well: {row['source']} is not a trough.")
        try:
            volume = float(row["volume_ul"])
        except (TypeError, ValueError):
            raise EvoError(f"Transfer {n}: {row['volume_ul']!r} is not a volume.") from None
        if not 0 < volume < float("inf"):
            raise EvoError(f"Transfer {n}: the volume must be more than zero.")
        transfers.append(Transfer(
            str(row["source"]), 0 if source.is_trough else well_index(row["source_well"], source),
            str(row["dest"]), well_index(row["dest_well"], dest), volume))
    return Plan(str(spec.get("name") or "evo"), path, spec["liquid_class"], tip, channels,
                str(spec["waste"]), transfers, placed, types, classes[spec["liquid_class"]],
                read_tip_loads(config.database, spec["liquid_class"]), read_syringe(config.database))
