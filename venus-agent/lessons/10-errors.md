# 10. What three failures do to a run

Written by `tools/t10_native.py`. Three runs, all in simulation, each one a
real failure rather than a description of one: `runs/T10_Native_s*.json`.

| Forced | What VENUS did | Ended |
|---|---|---|
| The tip rack is empty (sequence wound past its last position) | `No more positions available in sequence ML_STAR.Tips384_1 (0x28 - 0x2 - 0x80d)` | Aborted, 3 error lines, nothing picked up |
| The plate is sent somewhere it does not belong | `Labware held 'UV_OD_01' doesn't match the target labware type 'Phosphate_Trough' (0x28 - 0x1 - 0x3)` | Aborted, 2 error lines, the plate stayed put |
| The operator aborts, 8 s in | `Method has been aborted by the user`, then the abort handler | Aborted after 9 of 60 strokes |

## What this taught

- **With nobody at the PC, an error aborts the run.** No prompt, no wait: the
  error goes in the trace and the method stops where it stood. Everything the
  earlier tasks do, refusing a bad input before Initialize, is the only kind
  of recovery a headless run gets for free.
- **VENUS checks labware type before it checks reach.** The out-of-reach site
  on this deck holds a trough, and the type check fired first, so this run
  does not prove anything about the gripper's reach. Task 9's refusal still
  stands on task 0's probing, not on this.
- **An aborted run keeps its tips on.** VENUS's own "Clean up instrument"
  block moves the arms up and the lights off; it does not eject. The first
  abort run finished with one pickup and no eject.
- **The abort handler is where the tips come off.** VENUS calls `OnAbort` on
  every abort, and the handler it generates is empty. Put the eject in it and
  the trace shows "Start Method Abort Handler command" followed by the eject:
  one pickup, one eject, 9 strokes. `NativeMethod.on_abort` writes it, and a
  step's own guid can be called from the handler because its parameters are
  already in the `.stp`.

## Open, and a question for Cyrus

The task asks for a *planned recovery* as well, and that half is not done.
Two ways in, neither reachable in this session:

- Each step carries an `(Errors` group with a list of recoveries and a
  default. Changing which recovery is the default would let a step retry or
  skip without anyone there, but the recoveries are string-table ids in a
  DLL, so picking the right one by hand is guesswork. The Method Editor shows
  them by name.
- The WebAPI has `error/register-runtime-error-handler/{deviceId}` and
  `error/end-device-error-recovery`, which take a selected action id. There
  is no endpoint that reports the pending error, so the error arrives over
  SignalR, which the bridge client does not speak yet.

**Which do you want?** Recoveries chosen in the method, which an operator can
read in the editor, or recoveries decided by the software over the API, which
suits a workcell with nobody in front of it.
