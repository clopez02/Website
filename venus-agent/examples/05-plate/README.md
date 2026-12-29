# Task 5 - a whole plate from a sample count

`tools/t05_plate.py` writes T05_Plate, which works out its own column count and builds the
channel pattern for the last column while it runs. `samples` is an HSL global, so one
method file serves any count; the runner sets it before the start.

| samples | columns | last column |
|---|---|---|
| 8 | 1 | all 8 channels |
| 20 | 3 | 4 channels (A3-D3) |
| 96 | 12 | all 8 channels |

All three ran and passed. As a control, the 20-sample run checked against the 96-sample
expectations fails immediately ("the method took 13 steps, 49 were expected").
