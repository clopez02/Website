"""Turn a workflow spec into VENUS steps.

The spec comes from the planner on the site (`lab-automation/workflow-spec@1`,
see src/workflow.ts). Only the step actions listed in SUPPORTED become real
instrument steps; anything else is recorded as a trace marker so the run still
shows where it belongs, and is reported back as a gap.

The actual step parameters come from Hamilton's PyBridge `StepMethod`, which
clones steps that were built and accepted in the VENUS Method Editor. This
module only decides which steps to emit and with what labware and volumes.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: Spec step actions this helper can turn into VENUS steps.
SUPPORTED = {"tip_pickup", "tip_eject", "aspirate", "dispense", "transfer", "mix", "move_labware"}

#: Actions that are real steps elsewhere in the workflow but not on the STAR
#: deck (a reader, an incubator, an operator prompt). Noted, not performed.
OFF_DECK = {"incubate", "shake", "read", "wait", "user_prompt"}

SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]{1,48}$")


class SpecError(ValueError):
    """The spec cannot be turned into a method, with the reason."""


@dataclass
class BuildReport:
    method_name: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def deck_labware(deck_map_csv: Path) -> dict[str, str]:
    """LabwareId -> role, from the workcell's DeckMap.csv."""
    if not deck_map_csv.exists():
        return {}
    with deck_map_csv.open(encoding="utf-8-sig", newline="") as fh:
        return {r["LabwareId"]: r.get("Role", "") for r in csv.DictReader(fh)}


def _labware(value: str | None, deck: dict[str, str], gaps: list[str], what: str) -> str | None:
    """Resolve a spec labware reference to a deck labware name."""
    if not value:
        return None
    name = str(value).split()[0].strip()          # "src_plate A1:H12" -> "src_plate"
    if deck and name not in deck:
        gaps.append(f"{what} {name!r} is not on the workcell deck layout")
        return None
    return name


def _volume(step: dict, gaps: list[str], tip_max: float) -> float | None:
    v = step.get("volume_ul")
    if v is None:
        gaps.append(f"step {step.get('id')} ({step.get('action')}) has no volume")
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        gaps.append(f"step {step.get('id')} has a volume that is not a number: {v!r}")
        return None
    if v <= 0:
        gaps.append(f"step {step.get('id')} has volume {v} uL")
        return None
    return v


def build(spec: dict, step_method_cls, deck: dict[str, str], tips: list[str] | None = None,
          name: str | None = None) -> tuple[Any, BuildReport]:
    """Build a StepMethod from a spec. Returns (method, report).

    `step_method_cls` is PyBridge's StepMethod class, passed in so this module
    can be imported and tested without VENUS installed.
    """
    steps = spec.get("steps")
    if not isinstance(steps, list) or not steps:
        raise SpecError("the spec has no steps")

    method_name = name or _method_name(spec)
    if not SAFE_NAME.match(method_name):
        raise SpecError(f"method name {method_name!r} must be letters, digits, _ or -")

    tips = tips or [f"Tips384_{i}" for i in range(1, 6)]
    tip_cycle = iter(tips * 40)
    tip_max = float(getattr(step_method_cls, "TIP_MAX_UL", 50.0))

    m = step_method_cls(method_name)
    report = BuildReport(method_name)
    m.initialize()
    report.steps.append({"id": "init", "action": "initialize", "on_deck": True})

    for step in steps:
        action = str(step.get("action", "other"))
        sid = str(step.get("id", "?"))
        src = _labware(step.get("source"), deck, report.gaps, f"step {sid} source")
        dst = _labware(step.get("destination"), deck, report.gaps, f"step {sid} destination")
        entry = {"id": sid, "action": action, "on_deck": action in SUPPORTED,
                 "description": step.get("description"), "source": src, "destination": dst,
                 "volume_ul": step.get("volume_ul")}

        try:
            if action == "transfer":
                vol = _volume(step, report.gaps, tip_max)
                if vol is None or not src or not dst:
                    entry["skipped"] = "missing source, destination or volume"
                else:
                    m.transfer(src, dst, vol, next(tip_cycle))
            elif action == "mix":
                vol = _volume(step, report.gaps, tip_max)
                target = dst or src
                if vol is None or not target:
                    entry["skipped"] = "missing labware or volume"
                else:
                    cycles = _cycles(step)
                    m.mix(target, vol, cycles, next(tip_cycle))
                    entry["cycles"] = cycles
            elif action == "aspirate":
                vol = _volume(step, report.gaps, tip_max)
                if vol is None or not src:
                    entry["skipped"] = "missing source or volume"
                else:
                    m.aspirate(src, min(vol, tip_max))
            elif action == "dispense":
                vol = _volume(step, report.gaps, tip_max)
                if vol is None or not dst:
                    entry["skipped"] = "missing destination or volume"
                else:
                    m.dispense(dst, min(vol, tip_max))
            elif action == "tip_pickup":
                m.tip_pickup(_labware(step.get("tips"), deck, [], "tips") or next(tip_cycle))
            elif action == "tip_eject":
                m.tip_eject()
            elif action == "move_labware":
                if not src or not dst:
                    entry["skipped"] = "a plate move needs both positions"
                else:
                    m.iswap(src, dst)
            elif action in OFF_DECK:
                report.notes.append(f"step {sid}: {action} happens off the STAR deck")
            elif action in ("loop_start", "loop_end"):
                report.notes.append(f"step {sid}: {action} — the method runs the block once")
            else:
                report.gaps.append(f"step {sid}: '{action}' is not an action this helper can run")
        except ValueError as exc:                 # e.g. volume outside the tip range
            entry["skipped"] = str(exc)
            report.gaps.append(f"step {sid}: {exc}")

        report.steps.append(entry)

    report.notes.extend(getattr(m, "notes", []))
    if not any(s.get("on_deck") and not s.get("skipped") for s in report.steps[1:]):
        raise SpecError("none of the spec's steps could be turned into instrument steps")
    return m, report


def _cycles(step: dict) -> int:
    text = f"{step.get('repeat') or ''} {step.get('notes') or ''} {step.get('description') or ''}"
    match = re.search(r"(\d+)\s*(?:x|times|cycles)", text, re.I)
    n = int(match.group(1)) if match else 3
    return max(1, min(n, 10))


def _method_name(spec: dict) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "_", str(spec.get("title") or "workflow")).strip("_")[:28]
    sid = re.sub(r"[^A-Za-z0-9]+", "", str(spec.get("id") or ""))[:8] or "nospecid"
    return f"Site_{base or 'workflow'}_{sid}".replace("__", "_").strip("_")
