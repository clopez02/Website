# 9. The workcell's own movements, as native steps

The DNA formulation workcell carries a UV plate with the iSWAP and fills it
with the CO-RE 384 head. This is that, written as a method the editor opens,
on the workcell's own layout rather than the practice deck.

Written by `tools/t09_native.py`, judged by `tools/t09_check.py`. Four runs,
all in simulation: `runs/T09_Native_*.json`.

## What ran

| Volume | Strokes | Picked and placed | Verdict |
|---|---|---|---|
| 120 uL | 40, 40, 40 | UV_OD_01 to OD_Active, then to Handoff_Read | pass |
| 50 uL | 50 | the same | pass |
| 20 uL | 20 | the same | pass |
| target at deck Y 71.5 | none | nothing moved | refused before Initialize |

The refusal is the method's own:

> The iSWAP cannot reach a site at deck Y 71.50000 mm. The lowest it reaches
> on this deck is 115.0000 mm.

Every run ends with the 384 head's tips in the slide waste, the plate on the
reader handoff where the next instrument collects it, and the iSWAP parked.

## What this taught

- **The SmartStep library has no block for either device.** It covers the
  1000 uL channels and nothing else. The blocks for the 384 head and the
  iSWAP come from `Demo_Movements`, the method VENUS wrote itself, where the
  values are already literals rather than SmartStep bindings. `hslnative.
  step_demo` clones one and swaps its labware; `STEP_DEMO` holds the five
  guids.
- **VENUS reads an iSWAP's target out of the Variables group, not out of
  TargetData.** In that group the labware is the group's own name, written
  `(ML_STAR.OD_Active`. Swap `TargetData` alone and the step still goes to the
  old site, with nothing in the trace to say why. Both forms have to change.
- **A 384 head step walks its sequence on by 384.** A second stroke on the
  same plate then fails with "No more positions available in sequence
  ML_STAR.MP01". Put the position back to 1 before each aspirate and each
  dispense.
- **A volume tied to a variable needs its own binding.** The head's volume
  lives in group `-534183935` under the same ids the channels use
  (`-534183924` aspirate, `-534183908` dispense). Left with the float tag and
  a variable's name in it, the run completes and pipettes 0.00 uL without a
  word of complaint. The entry is `(0 30 -534183935 31 -534183924)` under
  `-534118398`, and the key is retagged from `5` to `1`.
- **The reach limit belongs to the deck, so read it from the deck.**
  `t09_native.deck_y()` pulls every labware's Y out of the `.lay`, and the
  generator writes those numbers into the method's settings. The 115 mm floor
  itself is from task 0's probing.
- `3ParkISwapAfterUse` on the last transport is what leaves the gripper home,
  which is what playbook rule 10 asks for.

## Still open

- **Task 0's iSWAP reach column is still not probed.** The 115 mm floor comes
  from one earlier run, not from a sweep of the deck. Nothing on this layout
  puts a plate below 167.5 mm, so the out-of-reach case had to use the site a
  trough sits on.
- The method carries the sites' Y in its settings. Reading them at run time
  with `Util2::GetLabwarePosXYZ` would be better, and needs a library-call
  step, which the generator does not have yet.
- T09 has not been opened in the Method Editor. The grant for it timed out.
