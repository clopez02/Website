"""A native script that takes its volumes from a CSV file when it runs.

The operator is asked for the number of samples. EVOware runs csv_volumes.vbs,
which hands over eight volumes at a time, and the pipetting steps stay visible
and editable in the Script Editor.
"""
from __future__ import annotations

import csv
import math
import os
import subprocess
from pathlib import Path

from .plan import Plan
from .script import AIR_GAP, AIR_SPEED, selection
from .worktable import EvoError, LabwareType, well_index, well_name

VBS = Path(__file__).with_name("csv_volumes.vbs")
HARNESS = Path(__file__).with_name("csv_harness.vbs")
CSCRIPT = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "SysWOW64/cscript.exe"      # 32-bit, like EVOware


def read_csv(path: Path, samples: int | None, plate: LabwareType) -> tuple[int, list[dict]]:
    """Our own reading of the file, to hold the VBScript's reading against."""
    if (plate.columns, plate.rows) != (12, 8):
        raise EvoError("A CSV script fills a 96 well plate, 12 columns by 8 rows.")
    try:
        with path.open(encoding="ascii", newline="") as f:
            rows = [[c.strip() for c in r] for r in csv.reader(f) if any(c.strip() for c in r)]
    except (OSError, UnicodeDecodeError) as exc:
        raise EvoError(f"The volume file cannot be read: {exc}") from None
    if not rows or [c.lower() for c in rows[0]] != ["well", "volume_ul"]:
        raise EvoError("The volume file must start with the line: well,volume_ul")
    volumes: dict[int, float] = {}
    for n, row in enumerate(rows[1:], 2):
        try:
            well, volume = well_index(row[0], plate), float(row[1])
        except (IndexError, ValueError) as exc:
            raise EvoError(f"Volume file, row {n}: {exc}") from None
        if well in volumes:
            raise EvoError(f"Volume file, row {n} repeats {row[0]}.")
        volumes[well] = volume
    samples = samples or len(volumes)
    if not 1 <= samples <= 96:
        raise EvoError("The number of samples must be 1 to 96.")
    gaps = [well_name(p, plate) for p in range(1, samples + 1) if p not in volumes]
    if gaps:
        raise EvoError(f"The volume file has no volume for {', '.join(gaps[:8])}.")
    return samples, [{"dest_well": p, "volume_ul": volumes[p]} for p in range(1, samples + 1) if volumes[p] > 0]


def limits(plan: Plan) -> tuple[float, float]:
    """Smallest and largest volume the liquid class and the tip both allow."""
    ranges = [(lo, hi) for kind, lo, hi in plan.liquid_ranges if kind == "DiTi"]
    if not ranges:
        raise EvoError(f"{plan.liquid_class} has no settings for disposable tips.")
    capacity = plan.types[plan.tip_type].tip_capacity_ul
    top = min(capacity, max(hi for _, hi in ranges) - 0.01)
    for lo, hi, offset, factor, air in sorted(plan.tip_loads, reverse=True):
        fits = min((capacity - air - offset) / factor, hi - 0.01)
        if fits >= lo:
            top = min(top, fits)
            break
    return min(lo for lo, _ in ranges), math.floor(top * 100 + 1e-6) / 100


def run_vbs(csv_path: Path, samples: int, low: float, high: float, vbs: Path = VBS) -> list[list[float]]:
    """Eight volumes per column, as the VBScript would hand them to EVOware."""
    done = subprocess.run([str(CSCRIPT), "//nologo", "//T:20", str(HARNESS), str(vbs), str(csv_path),
                           str(samples), str(low), str(high)], capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise EvoError(done.stderr.strip() or "The VBScript did not run.")
    return [[float(v) for v in line.split()] for line in done.stdout.splitlines()]


def write_csv_steps(plan: Plan, source: str, dest: str, csv_path: Path, vbs_path: Path, samples: int) -> list[str]:
    if plan.channels != 8:
        raise EvoError("A CSV script needs 8 channels.")
    if not plan.kind(source).is_trough:
        raise EvoError(f"{source!r} is not a trough. A CSV script adds one liquid to many wells.")
    low, high = limits(plan)
    waste = plan.placed[plan.waste]
    for path in (csv_path, vbs_path):
        if '"' in str(path) or "~" in str(path) or not str(path).isascii():
            raise EvoError(f"EVOware could misread this path, so use a plainer one: {path}")

    def number(name: str, value: object) -> str:
        return f'Variable({name},"{value}",0,"",0,1.000000,10.000000,0,2,0,0);'

    def move(command: str, label: str, options: str) -> str:
        place = plan.placed[label]
        tips = ",".join(f'"v{n}"' for n in range(1, 9)) + ",0" * 4
        return (f'{command}(255,"{plan.liquid_class}",{tips},{place.grid},{place.site},1,'
                f'"{selection(plan.kind(label), list(range(1, 9)))}",{options},0);')

    # EVOware carries on after a VBScript error, so the script has to stop itself.
    check = [
        f'Execute_VBscript("{vbs_path}",0);',
        'IfThen("csvOk",0,"1");',
        "Else();",
        'Comment("Stopped: the volume file was refused");',
        "EndScript(3);",            # shown as "Loss of Peripheral", so the run ends with an error
        "EndIf();",
    ]
    return [
        'Comment("Settings: volumes come from the CSV file, one line per well");',
        f'Variable(csvPath,"{csv_path}",0,"",0,1.000000,10.000000,1,2,0,0);',
        f'Variable(nSamples,"{samples}",1,"How many samples (1 to 96)?",1,1.000000,96.000000,0,2,1,0);',
        number("minUl", low), number("maxUl", high), number("column", 0), number("nCols", 1), number("csvOk", 0),
        *(number(f"v{n}", 0) for n in range(1, 9)),
        'Comment("Check the whole file before a tip is picked up");',
        *check,
        f'Comment("Add {source} to {dest}, one column at a time");',
        'BeginLoop("nCols","columns1");',
        number("column", "column+1"),
        *check,
        f'GetDITI2(255,"{plan.tip_type}",0,0,{AIR_GAP},{AIR_SPEED});',
        move("Aspirate", source, "0"),
        move("Dispense", dest, '1,"columns1",0,1'),
        f"DropDITI(255,{waste.grid},{waste.site},{AIR_GAP},{AIR_SPEED},0);",
        "EndLoop();",
    ]


def play(steps: list[str], volumes: list[float]) -> list[str]:
    """The pipetting steps of one turn of the loop, with that column's volumes put in."""
    start = next(i for i, s in enumerate(steps) if s.startswith("BeginLoop("))
    end = steps.index("EndLoop();")
    out = []
    for step in steps[start + 1:end]:
        if not step.startswith(("Variable(", "Execute_VBscript(", "IfThen(", "Else(", "Comment(",
                                "EndScript(", "EndIf(")):
            for n, v in enumerate(volumes, 1):
                step = step.replace(f'"v{n}"', f'"{v:g}"')
            out.append(step)
    return out
