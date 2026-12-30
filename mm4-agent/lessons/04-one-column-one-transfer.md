# Lesson 04 -- task 3: one column, one transfer

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument. Tags
are the playbook's: **Ran**, **Read**, **Untested**.

**Task 3 passes.** The first method with liquid in it. One aspirate and one
dispense, 100 uL, channels A01-H01 and no others:

```
[Lynx.Aspirate(VVP96).VVP96] Plate 'Source_Res', column/row offset (0, 0), X/Y offset (0.00 mm,0.00 mm), height: 2.00 mm.
[Lynx.Aspirate(VVP96).VVP96] Current tip 'Teach96_DDX'.
[Lynx.Aspirate(VVP96).VVP96] Plate is at location 'Loc_01' (16.96 mm, -8.91 mm, -220.72 mm) with a stack index of 1.
[Lynx.Aspirate(VVP96).VVP96] VVP Pressure 'Mid-Range Volumes': Pressure 85 mbar, Residual vol. 1.25 uL, Pre/Post delay 0.00/1.00
[Lynx.Aspirate(VVP96).VVP96] Aspirate parameters (8): Ch:A01 100.0uL/1.2uL; Ch:B01 100.0uL/1.2uL; ... Ch:H01 100.0uL/1.2uL
```

It took two failed attempts to get there, and the failures taught more than the
success.

## The log does report per-channel volumes

**Ran.** This answers the question left open in lesson 00. The form is:

```
<Action> parameters (<n>): Ch:<well> <volume>uL/<residual>uL; ...
```

MM4 **states the count itself**, and lists **only the channels that were on**.
`tools/runlog.py` parses this and refuses to guess if the stated count and the
channels named disagree. The second number is the residual MM4 worked out, not
part of what was asked for.

So a check can assert the exact set of channels and their volumes, which is
what task 3 needed and what tasks 4-9 will need.

## Writing the worktable map ourselves

**Ran.** This settles open question 10. A pipetting step names a plate by the
name it has **on the worktable** (`plate="Source_Res"`), so unlike task 2 a
pipetting method does need a map with labware in it. `tools/worktable.py`
writes one, and MM4 accepted it: *"Plate is at location 'Loc_01'"*.

A placement is five fields inside a `LabwareStackElems` item -- `Name`,
`BarcodeId`, `LabwareName`, `LabwareId`, `Category` -- under a `LocationName`.

The rule the module enforces is that **every Id is read from the workspace's own
`User.*.config` files, never invented**. An Id the workspace cannot resolve makes
MM4 refuse the whole method, which is exactly how the NGS method broke. Asking
for labware the workspace does not define raises a `KeyError` that lists what it
does define, long before MM4 sees anything.

**Ran.** A map need not list every location. MM4's own save lists all 66, empty;
ours listed the 3 we used and ran fine.

This method deliberately uses `Teach96_DDX`, a real vendor tip box, rather than
the `DDX-96-1250F` placeholder, so nothing here depends on my estimated
geometry.

## Failure 1: a pipetting step needs a tip type

```
Method 'AGENT Task3 One Column' had an error in line 1, 'Aspirate(VVP96)'
  [Command 'Aspirate(VVP96)': Command 'Aspirate(VVP96)' requires a valid tip type]
```

**Ran.** Having a tip box on the deck is not enough. A `Set Tip Type(VVP96)`
step with `tipTypeName` has to run first. The error message is exact and names
the step, so this cost one run to find.

## Failure 2: MM4 runs a stale copy of a method it already has open

**Ran, and this is the dangerous one.** After adding the `Set Tip Type` step,
the file on disk had four steps:

```
0 Comment   1 Set Tip Type(VVP96)   2 Aspirate(VVP96)   3 Dispense(VVP96)
```

and MM4, started remotely, ran the **three-step version** -- its log shows
`[1] 'Aspirate(VVP96)'` and the identical tip-type error. A `StartMethod` had
opened the method in an editor tab on the previous run, and MM4 reused that
rather than re-reading the file.

Writing the same method under a new name ran the new one correctly, which
confirms it: the stale copy is the open tab.

**This is a silent wrong answer, the worst kind.** Nothing failed; MM4 simply
ran an older method and reported honestly on what it ran. An agent that edits
and re-runs in a loop would chase an error it had already fixed.

Until there is a better remedy, **give each build a new filename**, or check the
log's step names against the method's own before trusting a result. Tasks 4
onward should do the latter automatically.

**Untested:** whether a remote call can make MM4 drop the open copy. There is no
obvious `CloseMethod` in `MM4RemoteCommand`. Restarting MM4 would do it, and so
would closing the tab by hand, neither of which suits an unattended loop.

## Recovering from an error, remotely

**Ran, and this makes unattended running possible.** When a method errors, MM4
goes to `ErrorPaused` and puts up its Method Error dialog. Then:

- `StopMethod` returns **`ApplicationError`** and the method stays `ErrorPaused`.
  It cannot clear an error pause.
- `GetProcessPausedFormActive` returns `active=True` with the Continue and Retry
  options the method declared -- both `False` here, matching the greyed-out
  buttons seen in lesson 00.
- **`CloseActiveProcessPausedForm($false, $false)` clears it**, and the method
  goes to `NoActiveMethod`. It is the remote Quit All.

`tools/mm4_remote_run.ps1` now does this after every run: if a paused form is
active it closes it, otherwise it stops the method. Without it, one failed run
leaves MM4 stuck for every run after it.

Note the difference from the deadlock in lesson 01. There, the dialog came up
*during* `StartMethod` and that call never returned. Here the dialog comes up
after the call has answered, so the other commands still work -- which is why
the recovery is possible at all.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected steps, wells and volumes written down first | Yes: A01-H01, 100 uL, in the build script before the run. |
| 2. Opens with no resource-validation error | Yes, with a map we wrote. |
| 3. Runs to the end in Test mode, compared by script | Yes: `--aspirate`, `--dispense`, `--steps`, `--comment`. |
| 4. A wrong volume must fail | Yes: one volume at 90 instead of 100, an extra channel, and a missing channel each fail. |
| 5. Saved in MM4 and run again | **Not done.** See below. |
| 7. Which output, and was it right | Native. Right: fixed volumes, no worklist needed. |

**Check 5 is deliberately outstanding.** Opening this in MM4's editor and saving
it would need the screen, and the stale-copy finding above means the result
would be worth having. It is the first thing task 4 should do.

## What this changes for later tasks

- `inputDataType` absent means the step's own volumes are used; `2` means a
  worklist supplies them. All 156 pipetting steps in LO5042 use `2`, so task 5
  has plenty of examples to copy from.
- A well with no `<well>.*` entries is simply not a channel. The workspace's own
  NGS aspirate lists 16 wells, not 96, so this is MM4's normal idiom and a
  96-channel step is not 480 parameters unless it needs to be.
- Cyrus, 2026-12-29: the help manual is out of date, and **clicking a step in
  MM4 shows parameters the manual does not**. Worth doing before assuming a step
  cannot do something, or when an error makes no sense. `reference/commands.md`
  was harvested from real methods, so it only lists parameters somebody has
  actually used -- the step's own dialog is the fuller answer.
