# 14. Volumes bigger than one transfer, and keeping the tip

Two rules, both the method's and neither the worklist writer's. Written by
`tools/t14_native.py`, run once over a worklist that mixes ordinary rows with
oversized ones: `runs/T14_Native.json`.

## The rules, as an operator should read them

**Splitting.** A row asking for more than a tip holds becomes as many equal
aspirate-dispense cycles as it takes. The cycle volumes add back to the row's
figure, none is above `volTipMax` and none below `volMin`.

**Carry-over.** One tip serves consecutive transfers that draw from the same
source well. The tip changes when the source well changes, and once more at
the end of the worklist. Every cycle of a split row draws from the same well,
so a split never costs a tip.

The dispense is jet, so the tip never touches what is already in the target
well. That is what makes one tip safe across different targets from one
source. A contact dispense would need a different rule.

## What ran

`worklists/big-volumes.csv`, eight rows, `volTipMax` 900 uL, `volMin` 2 uL:

| Row | Asked for | Came out as | Tip |
|---|---|---|---|
| A1 to A1 | 50 | 50 | 1 |
| A1 to B1 | 60 | 60 | 1, kept |
| B1 to C1 | 1500 | 750, 750 | 2 |
| B1 to D1 | 2500 | 833.3, 833.3, 833.3 | 2, kept |
| C1 to E1 | 30 | 30 | 3 |
| C1 to E1 | 30 | 30 | 3, kept |
| D1 to F1 | 2 | 2 | 4 |
| D1 to G1 | 900 | 900 | 4, kept |

11 transfers on 4 tips, which is what the rule predicts: four runs of
consecutive rows sharing a source. Eight rows naively pipetted would have
cost eight tips, and the two oversized rows would have been wrong.

## What this taught

- **Equal cycles beat a full tip and a remainder.** 1500 uL as 750 + 750
  rather than 900 + 600: the same two cycles, both well inside the tip's
  range, and no cycle that could land under `volMin` on an awkward figure.
- **The split loop is the same shape as task 9's stroke loop.** Start at one
  cycle, and while the per-cycle volume is over capacity add a cycle and
  divide again. No ceiling function needed, and it holds whatever the
  settings are changed to.
- **Task 7's duplicate-target check had to go.** Two rows filling E1 is
  exactly what this worklist is for, and a split row fills one target several
  times over. A rule written for one task can be wrong for the next.
- **The last tip is the easy one to forget.** The eject inside the loop only
  fires when the source changes, so the worklist ends with a tip on unless
  there is one more eject after the loop. That eject is also what the abort
  handler calls, so an interrupted run drops it too.
