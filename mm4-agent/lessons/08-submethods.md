# Lesson 08 -- task 7: reusable submethods

Work of 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument.
Tags are the playbook's: **Ran**, **Read**, **Untested**.

**Task 7 passes.** Tasks 4 and 5 are now submethods; a parent runs both, and
each still runs on its own and reproduces its original task exactly.

| Run | Result |
| --- | --- |
| `AGENT Task7 Parent v2` | 49 step starts, both children in order, `1 of 1 method(s) completed successfully` |
| `Submethods\AGENT Sub Columns` alone | task 4's result exactly: 39 steps, dispense columns 0-11, aspirate held at 0 |
| `Submethods\AGENT Sub Normalize` alone | task 5's result exactly: all 96 wells match the worklist, aspirate and dispense |

## `Run Sub`

**Read, from the 185 calls in LO5042, then Ran.**

```
Filename          Submethods\Background Autofill.met     relative to the Methods folder
FilenameVariable  (that filename from a variable instead)
InheritWorktable  True in 184 of the 185 calls here
MethodLabel
StatusVariable    where the child's status is reported
WaitForExecution  False in most calls
```

Two of these matter more than they look.

### `InheritWorktable` names it from the wrong end

**Ran, and it cost a failed run.** True does **not** mean "the child brings its
own worktable". It means **the child uses the parent's**. The parent here had
no worktable map -- task 2 had shown a method needs none -- and the first child
failed at once:

```
Can not locate a top-most plate with either the name or bar code 'Source_Res'
```

So with `InheritWorktable` True, **the parent must describe the union of every
labware any child names**. That is why 184 of 185 real calls pass True: the
parent is the single place the deck is written down, and the children stay
portable. The fix here was to give the parent all four placements.

### `WaitForExecution` is False by default in practice

**Read.** Most real calls do not wait. `Run Sub` is asynchronous, and
`StatusVariable` is how a parent follows a child it did not wait for.

This is the mechanism behind Cyrus's four-plate design, and it closes a loop
from lesson 05: the `VaccMet1`, `VaccMet2`, `VaccMet3`, `VaccMet4` variables
still sitting in `WorkspaceVariables.config` with the value `Finished`, left
over from a run in July, are **Run Sub status variables** for four concurrently
running vacuum submethods. Worth knowing before touching those names.

The parent here waits for each child, because both drive the same VVP96 and
running them together would be a device conflict. It still names a
`StatusVariable` for each, so the status can be read back with `GetVariable`.

### A submethod error names both files

**Ran.** This settles an open question. `GetLastMethodResult` returned:

```
Submethods\AGENT Sub Columns.met[3] , AGENT Task7 Parent.met[2]
```

-- the child, its failing step, then the parent and the step that called it. The
log says `SubProcess '...'` rather than `Process '...'` for a child's steps.

**Read.** No method in LO5042 sets `SubMethodOnly`, so every submethod here is
also runnable on its own, which is what this task asks for.

## The log reader was cutting runs short

**Ran, and this is the kind of bug that matters most here.** A child's lines
read `SubProcess 'X.met' MethodStarted`, and `SubProcess` **contains**
`Process`. `runlog.py`'s top-level pattern matched both, so the first child
silently began a *new* run and the parent's run ended after three steps.

The checker then reported `3 step start(s), summary None/None` for a run that
had 49 steps and succeeded. It failed, so nothing wrong was believed this
time -- but a thinner expectation would have passed against three steps while
46 went unchecked. **A checking tool that quietly sees less than happened is
worse than no checker**, because it reports in the same confident voice.

Fixed with a negative lookbehind, and a child's steps now belong to the
parent's run, which is what lets `--steps` and `--dispense-columns` cover the
whole tree. `Run.submethods` lists the children in start order, and
`--submethod` asserts them. A child's failure text also no longer gets erased
by the parent's clean completion.

## Checking an inherited worktable before running

**Ran.** The plate error above was visible on disk the whole time, so
[`tools/methodcheck.py`](../tools/methodcheck.py) now finds it without
starting MM4: for each `Run Sub` with `InheritWorktable` True, every plate the
child names must be placed by the parent's worktable. It reports the exact
message MM4 would have given.

## The block, and what can be done about it

**Ran.** The unsaved-tab hazard from lesson 07 returned, and this time it could
not be worked around:

- A **brand-new filename is also blocked**. The block is global, not per method.
- **The remote API cannot clear it.** Every command the client offers is now in
  [`reference/remote-api.md`](../reference/remote-api.md), and there is no open,
  save or close for a method.
- `ClearErrors()` cleared the device errors the status bar was showing, and
  did **not** unblock anything. Worth knowing so it is not mistaken for a cure.
- MM4's document tabs are **not in the accessibility tree** and refuse
  background clicks and keystrokes, so even a screen tool cannot reach them
  without taking the whole screen.
- **The starred tab need not be the one in front.** Cyrus cleared it and
  noted that a different method than the one showing was the one needing the
  save. So every tab has to be checked, not just the active one.

So **an unsaved editor tab is a hard stop that only a person can clear**. That
is a real limit on unattended running and belongs in any plan that assumes an
agent can drive this machine alone.

**Untested:** why MM4 marks a tab modified at all. Comparing a method we wrote
with MM4's own save of it shows only two kinds of difference, neither obviously
meaningful: .NET `List` `Capacity` hints (we write 11 where MM4 writes 16) and
the indentation of the worktable map. If writing byte-identical files stopped
MM4 treating ours as changed, the whole class of problem would go away. Worth
an experiment when the machine is free.

## Three limits Cyrus named

**Told by Cyrus, not tested here.** Each one shapes how work gets cut up:

- **Concurrency works only from the parent.** Submethods can run at the same
  time when the parent starts them, but concurrency cannot be nested -- a
  child cannot itself fan out. Together with `InheritWorktable`, that makes
  the top-level method the single place that owns both the deck and the
  parallelism.
- **The remote API runs one method at a time.** A method must finish before
  the next can start over TCP, so an outside agent cannot interleave methods.
  Anything meant to overlap has to be **one** method fanning out internally
  with `Run Sub` -- an argument for a single dispatcher method driven by
  `SetVariable`, rather than an agent sequencing calls.
- **`Import Worktable` exists**, beside `Output Worktable` and
  `Reset Worktable` in the toolbox. For the website that means a user could
  upload their own deck instead of us hard-coding placements. **Untested**,
  and worth a task of its own.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected behaviour written down first | Yes: the table of three runs was written before any of them ran. |
| 2. Opens with no resource-validation error | Yes, all three. |
| 3. Runs to the end in Test mode, compared by script | Yes. The parent asserts 49 steps, three markers, both children **in order**, and the dispense columns of both. |
| 4. A wrong result must fail | Yes: the children in the wrong order, only one child expected, and 48 steps instead of 49 each fail. The scripted expectation `--dispense-columns "0-11"` also failed until it accounted for the second child's full-plate dispense -- the check was wrong, not the run. |
| 5. Saved in MM4 and run again | Not done. |
| 7. Which output, and was it right | Native, plus a VI string for the normalization child. Right: the children keep the formats their own tasks established. |
