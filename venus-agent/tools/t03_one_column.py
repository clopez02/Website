"""Task 3: one column, eight channels, a different volume in each, fresh tips.

Column 1 moves 20 to 90 uL from PlateRear A1-H1 into PlateFront A1-H1; column 2 moves
the same volumes the other way round, with a second set of tips, so sixteen tip
positions are used. The volumes go in an HSL array, so each column is one aspirate and
one dispense rather than eight of each.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hslgen import METHOD_DIR, Method, first_n      # noqa: E402

ALL8 = first_n(8)
VOLUMES = [20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0]

m = Method("T03_OneColumn")
m.initialize()
# Column 1, then column 2 with a second set of tips: sixteen tip positions in all.
for col, volumes in ((1, VOLUMES), (2, list(reversed(VOLUMES)))):
    m.tip_pickup("Tips1000_1", ALL8)                 # eight fresh tips each time
    m.aspirate_each("PlateRear", volumes, ALL8, position=(col - 1) * 8 + 1)
    m.dispense_each("PlateFront", volumes, ALL8, position=(col - 1) * 8 + 1)
    m.tip_eject(ALL8)
print(m.write(METHOD_DIR))
