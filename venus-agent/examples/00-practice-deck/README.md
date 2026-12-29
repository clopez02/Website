# The practice worktable

Built by `tools/build_practice_deck.py` into
`C:\Program Files (x86)\Hamilton\Methods\VenusAgent\VenusAgentPractice.lay`,
with `DeckMap.csv` and `DeckMap.json` beside it listing every labware, its carrier,
track, site and position in mm.

| What | Where | Sequence |
|---|---|---|
| Vantage universal waste block (incl. CO-RE 384 head waste) | deck site `UniversalWaste` | `Waste` (16 positions, 1000 µL tips) |
| 5 racks of 96 high-volume (1000 µL) tips | TIP_CAR_1, track 15 | `Tips1000_1` … `Tips1000_5` |
| 96 deep-well plate, rear site | PLT_CAR_1, track 22, site 1 | `PlateRear` |
| 100 mL 8-channel reagent trough | PLT_CAR_1, track 22, site 3 | `Trough` |
| 96 deep-well plate, front site | PLT_CAR_1, track 22, site 5 | `PlateFront` |
| Second plate pair | PLT_CAR_2, track 29, sites 1 and 5 | `PlateRear2`, `PlateFront2` |

`reach-map.csv` holds the task 0 probe results: 36 probes, each channel/well combination
tried in simulation rather than assumed. See `lessons/00-practice-deck.md`.
