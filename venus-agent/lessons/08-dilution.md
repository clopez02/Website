# 8. A UV plate from a dilution factor

The operator gives one number. The method decides how many serial dilutions
that number needs, works out every volume from three settings, and refuses a
factor those settings cannot reach before it initializes anything.

Written by `tools/t08_native.py`, judged by `tools/t08_check.py`, maths in
`tools/dilution.py`. Seven runs, all in simulation: `runs/T08_Native_f*.json`.

## The rule

Three settings at the top, and nothing below them is written into a step:

| Setting | Value | What it is |
|---|---|---|
| `volTotalUV` | 200 uL | what ends up in a UV well |
| `baseDF` | 40 | the factor one intermediate stage carries |
| `volMin` | 2 uL | the smallest transfer these tips should make |

One stage while `volTotalUV / factor` is at least `volMin`, so a single step
tops out at a factor of 100. Above that, every stage but the last is a
straight 1 in `baseDF` and the last one carries the rest, which is what makes
the stages multiply back to exactly the factor asked for. Three stages is the
ceiling, so the highest factor these settings reach is
`volTotalUV / volMin * baseDF ^ 2` = 160000.

Change any of the three and the ceiling, the stage count and every volume
move with it. The same names and the same numbers as the EVO agent's
`dilution.py`, so a method reads the same whichever platform wrote it.

## What ran

| Factor | Stages | Aspirated, in order | Verdict |
|---|---|---|---|
| 10 | 1 | Trough 180, PlateRear 20 | pass |
| 100 | 1 | Trough 198, PlateRear 2 | pass, exactly on the floor |
| 101 | 2 | Trough 195, PlateRear 5, Trough 120.8, PlateFront 79.2 | pass |
| 200 | 2 | Trough 195, PlateRear 5, Trough 160, PlateFront 40 | pass |
| 1000 | 2 | Trough 195, PlateRear 5, Trough 192, PlateFront 8 | pass |
| 50000 | 3 | Trough 195, PlateRear 5, Trough 195, PlateFront 5, Trough 193.6, PlateRear2 6.4 | pass |
| 200000 | - | nothing | refused before Initialize |

The refusal is the method's own message, not VENUS's:

> A factor of 200000.0 needs 1.600000 uL of sample in its last step. The
> smallest is 2.000000 uL, so in 3 steps with baseDF 40.00000 the highest
> factor is 160000.0.

Every run ends with its tips in the waste: six pickups and six ejects on the
three-stage run, nothing mounted at the end.

## What this taught

- **A whole number turns the whole calculation into integer division.** A
  factor typed as `101` makes `dilutionFactor / baseDF` come out as `2`, not
  `2.525`, and the method then pipettes a 1 in 100 and calls it a 1 in 101.
  One `dblFactor = dilutionFactor * 1.0;` before the maths is the whole fix,
  and it has to come before the first division, not after.
- **A variable the WebAPI sets must not be assigned by a step.** The default
  for `dilutionFactor` sits inside `if (automated != 1)`, with the dialog, so
  a value passed in as an input survives. `NativeMethod.declare()` was added
  for exactly this: it puts the variable in the editor's list without writing
  an Assignment step for it.
- **The trace resolves a volume to 0.1 uL, and so does the pump.** A factor of
  101 wants 79.2079 uL and gets 79.2, so the stages multiply back to 101.01,
  not 101. That is a 0.01% error and it is the instrument, not the arithmetic.
  `t08_check.py` allows half a tenth of a microlitre on the smallest transfer
  the floor permits, and nothing looser.
- **A sequence cannot be chosen by a variable in an editor step.** The last
  stage draws from a different plate depending on how many stages came before
  it, so it is three `if (nSteps == n)` blocks around three Aspirate steps
  that share one tip cycle, not one step with a computed source.
- **Buffer goes in before sample.** Each stage is two tip cycles: the trough
  into the destination wells, then the sample on top.

## Still open

- `FStr` prints six significant figures, so the refusal message reads
  "40.00000" where a scientist would write "40". Worth a rounding helper
  before any of this is shown to an operator.
- Only one column of 8 is pipetted. The plate coverage is task 5's problem and
  is not repeated here; a real UV method would set the sample count too.
