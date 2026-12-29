"""Task 4: twelve column transfers as a loop, and the same thing written out longhand.

Both methods move 50 uL from every column of PlateRear to the same column of
PlateFront, eight channels at a time, with fresh tips each column. T04_Loop writes
the body once; T04_Unrolled repeats it twelve times. Running both and comparing the
traces is the point of the task: same work, a tenth of the method.

    python t04_loop.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hslgen import METHOD_DIR, Method, first_n      # noqa: E402

ALL8 = first_n(8)
COLUMNS = 12
VOLUME = 50.0


def looped() -> Method:
    m = Method("T04_Loop")
    m.initialize()
    with m.loop("col", COLUMNS):
        m.tip_pickup("Tips1000_1", ALL8)
        m.aspirate("PlateRear", VOLUME, ALL8, position="col*8+1")
        m.dispense("PlateFront", VOLUME, ALL8, position="col*8+1")
        m.tip_eject(ALL8)
    return m


def unrolled() -> Method:
    m = Method("T04_Unrolled")
    m.initialize()
    for col in range(COLUMNS):
        m.tip_pickup("Tips1000_1", ALL8)
        m.aspirate("PlateRear", VOLUME, ALL8, position=col * 8 + 1)
        m.dispense("PlateFront", VOLUME, ALL8, position=col * 8 + 1)
        m.tip_eject(ALL8)
    return m


if __name__ == "__main__":
    for m in (looped(), unrolled()):
        path = m.write(METHOD_DIR)
        steps = len([l for l in m.lines if l.startswith("MlStar::")])
        print(f"{m.name}: {steps} instrument step calls in the method, "
              f"{len(m.expected)} passes expected -> {path}")
