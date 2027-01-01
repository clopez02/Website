# Cherry pick six wells of cells

Built from the Logistics agent's handoff (`workflow-spec.json`, commit 3033b24). Ran on EVOsim: `EVO_20261231_202547`, the log and
the plate report match the spec.

`python local/cherry_pick.py build evo-agent/handoffs/02-cherry-pick` writes the script.
`... check evo-agent/handoffs/02-cherry-pick <log>` lists every transfer from EVOware's own log and compares it with the spec.

| Choice | Value | Why |
| --- | --- | --- |
| Output | Native script | One step can dispense all six tips. The log shows one dispense. Not shown for a worklist |
| Source | `Mother Plate 1`, `96 Well DeepWell square` | Stands in for the 2.2 mL deep-well plate |
| Destination | `OD Read Plate 1`, `96 Well Microplate` | EVOware has no Costar plate in its labware list |
| Tips | 1000 uL filter, 6 new | 300 uL does not fit a 200 uL tip without a split |
| Liquid class | `Serum free dispense` | No class for cells is installed. It detects the liquid level before every aspirate |

| Source well | Tip | Destination well | Volume in the log |
| --- | --- | --- | --- |
| A1 | 1 | A1 | 200 uL |
| A7 | 2 | B1 | 200 uL |
| B5 | 3 | C1 | 300 uL |
| C6 | 4 | D1 | 300 uL |
| H2 | 5 | E1 | 100 uL |
| H4 | 6 | F1 | 100 uL |

Steps: 6 aspirates of one channel each, 1 dispense of 6 tips. Nothing is mixed.

Test wet before use: the Costar plate's real heights, 300 uL in a well of about 350 uL, and the dispense at 600 uL/s,
which may be hard on cells. In the stand-in plate 300 uL stands about 9.0 mm high and the listed dispense height is 7.6 mm,
so the last of the 300 uL goes in below the surface. The log confirms 7.6 mm; 9.0 mm is worked out. Each tip is used once, so that cannot carry cells over.
Cells settle and are not mixed, so the counts may be uneven.

## Known limits for a wet run

The simulation uses the installed `Serum free dispense` as it is: it dispenses at 600 uL/s, at the plate's listed height.
A gentler, higher dispense needs a new liquid class. That changes EVOware's own list, so it waits for Cyrus's OK.
Nothing installed fits: free dispense classes for this tip run at 600 uL/s or more, and the wet contact ones look for
liquid in an empty well. EVOware signs its list of custom classes, so a copy belongs in its own editor. The idea, if wanted:

- Name: `Cells free dispense slow`. Dispense speed 200 uL/s (from 600), breakoff 100 uL/s (from 400). Our choice.
- Dispense height 2.5 mm higher (offset -2.5), about 10.1 mm from the bottom, or 1.1 mm above 300 uL. Worked out; the
  direction of the offset is inferred, so check it in the editor and in the run's log.
- Everything else stays, level detection included. Then set `liquid_class` in `setup.json` and build again.
- Slow free dispensing can leave a drop hanging on the tip. That needs a wet test.
