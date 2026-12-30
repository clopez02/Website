# 11. Submethods that take parameters

Task 8's method reads as fifteen assignment steps before the first tip is
picked up. This is the same method with the arithmetic moved into a function
of its own, called in one line.

Written by `tools/t11_native.py`, judged by `tools/t11_check.py`. Seven runs:
`runs/T11_Native_f*.json`.

## What ran

Every factor of task 8's table, each compared with task 8's stored trace:

| Factor | Transfers | Same as task 8 |
|---|---|---|
| 10 | 4 | yes |
| 100 | 4 | yes |
| 101 | 8 | yes |
| 200 | 8 | yes |
| 1000 | 8 | yes |
| 50000 | 12 | yes |
| 200000 | none | refused before Initialize, same message |

Not "close": the same labware, the same wells and the same volumes in the
same order, compared line for line out of the two runs' traces.

And it is smaller:

| | Steps in main | Variables |
|---|---|---|
| Task 8 | 102 | 14 |
| Task 11 | 88 | 13 |

## What this taught

- **A submethod lives in the `.sub`, and the method calls it like any other
  step.** The file wants a forward declaration, then a `Begin` / `InitLocals`
  / `End` block with the same marker shape the editor writes.
  `NativeMethod.submethod` writes both, and `NativeMethod.call` adds the
  Submethod Call step, `{7C4EF7A7-39BE-406a-897F-71F3A35B4093}`.
- **Results come back through `variable&`.** Every parameter here is by
  reference, which is how Hamilton's own libraries do it, and what lets one
  call set the stage count, four volumes and the error message at once.
- **Locals declared in `InitLocals` stay out of the method's variable list.**
  `factorLimit` is working-out, not a setting, and now a scientist opening
  the method does not see it.
- **An output has to exist before the call.** The caller still assigns each
  output once, so the saving is in the arithmetic, not in the declarations.
- The same submethod file also holds `OnAbort` from task 10, so one `.sub`
  carries both the method's own functions and its abort handling.

## Still open

- The pipetting is still steps in main. Moving a whole transfer into a
  submethod means instrument steps inside the `.sub`, with their own marker
  blocks, which has not been tried.
- T11 has not been opened in the Method Editor, so how it draws a Submethod
  Call step is unverified. The run is.
