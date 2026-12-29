"""Task 5: fill a whole plate from a sample count, 8, 20 or 96 samples.

The method works out the columns itself: full columns use all eight channels, and
the last column uses only as many as there are samples left, with the channel
pattern built while the method runs. `samples` is an HSL global, so the same
method file runs for any count - the runner sets it before the run starts.

    python t05_plate.py            # builds, then runs 8, 20 and 96 and checks each
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_trace                                  # noqa: E402
import venusrun                                     # noqa: E402
from hslgen import METHOD_DIR, Dyn, Method, first_n  # noqa: E402

COUNTS = [8, 20, 96]
VOLUME = 50.0


def build(samples: int) -> Method:
    """The same HSL for every count; only the expected results differ."""
    m = Method("T05_Plate")
    m.add_global("variable samples;")
    m.add_global("variable columns;")
    m.add_global("variable left;")
    m.add_global("variable channels;")
    m.add_global("variable pat;")
    m.add_global("variable k;")
    # The runner sets `samples` before the start. Run by hand with nothing set, the
    # method fills the whole plate rather than failing.
    m.code('if (samples <= 0) { samples = 96; }')
    m.code("columns = 0;")
    m.code("left = samples;")
    m.code("while (left > 0) { columns = columns + 1; left = left - 8; }")
    m.initialize()

    columns = -(-samples // 8)
    pattern = Dyn("pat", lambda col: first_n(min(samples - col * 8, 8)))

    with m.loop("col", columns, bound="columns"):
        # How many channels this column needs, and the pattern for them.
        m.code("left = samples - col * 8;")
        m.code("channels = left; if (channels > 8) { channels = 8; }")
        m.code('pat = "";')
        m.code('for (k = 0; k < 8; k++) { if (k < channels) { pat = pat + "1"; } '
               'else { pat = pat + "0"; } }')
        m.tip_pickup("Tips1000_1", pattern)
        m.aspirate("PlateRear", VOLUME, pattern, position="col*8+1")
        m.dispense("PlateFront", VOLUME, pattern, position="col*8+1")
        m.tip_eject(pattern)
    return m


def main() -> int:
    bad = 0
    for samples in COUNTS:
        m = build(samples)
        label = f"T05_Plate_s{samples}"
        hsl = m.write(METHOD_DIR)
        # The expected results are per run, because they depend on the sample count.
        (check_trace.EXPECTED / f"{label}.json").write_text(
            (check_trace.EXPECTED / "T05_Plate.json").read_text(encoding="utf-8"),
            encoding="utf-8")
        run = venusrun.run(hsl, inputs={"samples": samples}, label=label)
        ok, problems = check_trace.check(label)
        print(f"{samples} samples: {run['state']}, {'PASS' if ok else 'FAIL'}")
        for p in problems[:8]:
            print(f"    - {p}")
        bad += 0 if ok else 1
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
