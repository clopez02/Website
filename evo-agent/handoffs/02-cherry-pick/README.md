# Cherry pick six wells of cells

Built from the Logistics agent's handoff (`workflow-spec.json`, commit 3033b24). Written and tested, **not yet run in EVOware**.

`python local/cherry_pick.py build evo-agent/handoffs/02-cherry-pick` writes the script.
`... check evo-agent/handoffs/02-cherry-pick <log>` lists every transfer from EVOware's own log and compares it with the spec.

| Choice | Value | Why |
| --- | --- | --- |
| Output | Native script | One step can dispense all six tips. We have not shown that a worklist does |
| Source | `Mother Plate 1`, `96 Well DeepWell square` | Stands in for the 2.2 mL deep-well plate |
| Destination | `OD Read Plate 1`, `96 Well Microplate` | EVOware has no Costar plate in its labware list |
| Tips | 1000 uL filter, 6 new | 300 uL does not fit a 200 uL tip without a split |
| Liquid class | `Serum free dispense` | No class for cells is installed. It detects the liquid level before every aspirate |

Steps: 6 aspirates of one channel each, 1 dispense of 6 tips. Nothing is mixed.

Test wet before use: the Costar plate's real heights, 300 uL in a well of about 350 uL, and the dispense at 600 uL/s,
which may be hard on cells. In the stand-in plate 300 uL stands about 9.0 mm high and the listed dispense height is 7.6 mm,
so a tip may touch the liquid (worked out, not measured). Each tip is used once, so that cannot carry cells over.
Cells settle and are not mixed, so the counts may be uneven.
