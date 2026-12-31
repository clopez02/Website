# 12. A library of callable modules

Five modules, each able to run on its own, each handing the next one a file
with a named format rather than a global:

| # | Module | State |
|---|---|---|
| 1 | prepare a UV plate | task 8's method, not yet packaged as a module |
| 2 | read the plate (off deck) | not started |
| 3 | work out normalization volumes | **done**, `tools/t12_normalize.py` |
| 4 | normalize the plate | not started |
| 5 | UV on the daughter plate | not started |

## Module 3, readings in and volumes out

`readings.csv` in, `normalization.csv` out:

| well | od | dilutionFactor | | well | volSample | volBuffer | conc | status |
|---|---|---|---|---|---|---|---|---|

Run once over eight wells chosen to hit every branch, and every row matched
`tools/normalize.py` to within 0.001 uL: `runs/T12_Normalize.json`.

| Well | OD | Concentration | Sample + buffer | Status |
|---|---|---|---|---|
| A1 | 0.400 | 800 ng/uL | 2.5 + 97.5 | ok |
| B1 | 0.250 | 500 | 4 + 96 | ok |
| C1 | 2.000 | 4000 | - | below the minimum |
| D1 | 0.020 | 1 | - | too dilute |
| E1 | 0.100 | 200 | 10 + 90 | ok |
| F1 | 0.080 | 160 | 12.5 + 87.5 | ok |
| G1 | 0.300 | 600 | 3.33 + 96.67 | ok |
| H1 | 0.500 | 1000 | 2 + 98 | ok |

A well that cannot reach the target is reported, not forced: too concentrated
and the sample would be under `volMin`, too dilute and it would be more than
the well holds. The plate is not abandoned for one bad well.

## What this taught

- **A method can write a file as well as read one.** File: Open takes a mode;
  `12037` is write, and the step writes the header row itself. `file_write`
  is `{B31F3537-...}`, the same shape as File: Read.
- **Floats come out at full precision**: `1.25000000000000`. Anything a human
  reads wants rounding on the way out.
- **Two files can be open at once**, as long as each column binds to its own
  variable. Sharing one between the read file and the write file would copy a
  value across by accident.
- **`return;` works inside a submethod**, which is what lets the maths read as
  a series of guards rather than nested ifs.

## Next

Modules 1 and 4 pipette, so the open question is what a pipetting module is:
a library function that calls `MlStar::` steps, which any method can include,
or a method of its own that the workcell scheduler chains. The first is one
file and reads as a single step in the caller; the second is what the
workcell already does.
