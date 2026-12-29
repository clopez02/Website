# Worked examples

One folder per task. Each holds what the task produced and what was checked, and points at
the generator in `tools/` that writes the method. The methods themselves are written into
`C:\Program Files (x86)\Hamilton\Methods\VenusAgent\`, which is the agent's own folder;
nothing under `Hamilton\` outside it is ever changed.

| Task | Method | Generator | What the run showed |
|---|---|---|---|
| 0 | T00_ReachMap | `tools/t00_reach_map.py` | 36 probes; every addressable channel/well reached |
| 2 | T02_OneChannel | `tools/t02_one_channel.py` | 50 µL, PlateRear A1 → PlateFront A1 |
| 3 | T03_OneColumn | `tools/t03_one_column.py` | 8 channels, 20–90 µL, one aspirate and one dispense |
| 4 | T04_Loop / T04_Unrolled | `tools/t04_loop.py` | 5 step calls vs 49, same 48 passes in the trace |
| 5 | T05_Plate | `tools/t05_plate.py` | 8, 20 and 96 samples; last column uses only the channels it needs |
| 6 | T06_Menus | `tools/t06_menus.py` | plates/samples/volume/mix, with limits, by menu or by input |

Every one of these was run in simulation and reconciled against its expected results with
`tools/check_trace.py`; the expected results are in `../expected/`, written before the run.
