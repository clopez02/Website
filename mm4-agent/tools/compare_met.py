"""Compare two ``.met`` files by what they mean, not by their bytes.

Byte comparison is the wrong tool here, twice over.  MM4's save rewrites a
method's list ``Capacity`` hints and its own indentation, and so does
``met.py`` -- see ``lessons/02-what-mm4-changes-on-save.md``.  Neither
changes what the method does.  What matters is the steps, their parameters,
the properties and the worktable maps, which is what this compares.

    python tools/compare_met.py a.met b.met

Prints each difference and exits 1 if there are any, 0 if the two files mean
the same thing.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from met import Method  # noqa: E402


def differences(a: Method, b: Method) -> list[str]:
    """Every way the two methods differ, in the order a reader wants them."""
    out: list[str] = []

    for name in sorted(set(a.properties) | set(b.properties)):
        left, right = a.properties.get(name), b.properties.get(name)
        if left != right:
            out.append(f"property {name}: {left!r} vs {right!r}")

    if len(a.steps) != len(b.steps):
        out.append(f"step count: {len(a.steps)} vs {len(b.steps)}")

    for i, (x, y) in enumerate(zip(a.steps, b.steps)):
        for field in ("command_name", "command_id", "device_id", "enabled", "estimate_time"):
            left, right = getattr(x, field), getattr(y, field)
            if left != right:
                out.append(f"step {i} {field}: {left!r} vs {right!r}")
        for name in sorted(set(x.parameters) | set(y.parameters)):
            left, right = x.parameters.get(name), y.parameters.get(name)
            if left != right:
                out.append(f"step {i} ({x.command_name}) {name}: {left!r} vs {right!r}")

    if len(a.worktable_maps) != len(b.worktable_maps):
        out.append(f"worktable maps: {len(a.worktable_maps)} vs {len(b.worktable_maps)}")

    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    found = differences(Method.read(argv[1]), Method.read(argv[2]))
    for line in found:
        print(line)
    print(f"{len(found)} difference(s)")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
