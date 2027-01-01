"""Build the pooling worktable: VenusAgentPooling.lay + PoolingDeckMap.csv.

Task 16 pools 1,200 uL into one well, and the practice deck's plates are
1 mL deep-well, so the pool would not fit. This deck is the practice deck
with the plates swapped for a 2.2 mL deep-well block on a deep-well carrier:

* `SourcePlate` - the wells the picks come from,
* `PoolPlate`   - the new plate whose A1 is the pool vessel,
* `Tips1000_1..5` and Hamilton's Vantage waste block, unchanged.

Reads only stock Hamilton files; writes only into the agent's own folder.

    python build_pooling_deck.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_practice_deck as deck                  # noqa: E402

#: Qiagen's 96 deep-well block: square wells 41.5 mm deep, about 2.7 mL to the
#: brim, sold as the 2.2 mL plate. `tools/t16_pooling.py` takes the pool
#: vessel's working volume from POOL_VESSEL_UL below, not from this file.
PLATE_DW = r"QIAGEN\Qia_96_DW.rck"
#: The deep-well plate carrier, so a 41.5 mm block sits at a height the
#: channels can reach.
PLATE_CAR_DW = r"ML_STAR\PLT_CAR_L5_DWP.tml"
#: What one well of that plate is allowed to hold, in uL. Under the brim on
#: purpose: a pool filled to the rim cannot be mixed.
POOL_VESSEL_UL = 2000.0


def main() -> Path:
    deck.OUT_NAME = "VenusAgentPooling"
    deck.MAP_NAME = "PoolingDeckMap"
    deck.CARRIERS = [
        {"id": "TIP_CAR_1", "file": deck.TIP_CAR, "track": 15, "role": "tips",
         "sites": {s: f"Tips1000_{s}" for s in range(1, 6)},
         "racks": {s: deck.TIPS_1000 for s in range(1, 6)}},
        {"id": "PLT_CAR_DW", "file": PLATE_CAR_DW, "track": 22, "role": "plate",
         "sites": {1: "SourcePlate", 3: "PoolPlate"},
         "racks": {1: PLATE_DW, 3: PLATE_DW},
         "roles": {1: "picks come from here", 3: "A1 is the pool"}},
    ]
    return deck.build()


if __name__ == "__main__":
    main()
