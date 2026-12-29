"""Task 2: one channel, one well. 50 uL from PlateRear A1 to PlateFront A1."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hslgen import HAM, Method, pattern            # noqa: E402

OUT = Path(HAM / "Methods" / "VenusAgent")
LAY = OUT / "VenusAgentPractice.lay"
CH1 = pattern(1)

m = Method("T02_OneChannel", LAY)
m.initialize()
m.tip_pickup("Tips1000_1", CH1, position=1)
m.aspirate("PlateRear", 50.0, CH1, position=1)       # A1 is sequence position 1
m.dispense("PlateFront", 50.0, CH1, position=1)
m.tip_eject(CH1)
print(m.write(OUT))
