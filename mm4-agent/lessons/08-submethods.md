# Lesson 08 -- task 7: reusable submethods

Work of 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument.
Tags are the playbook's: **Ran**, **Read**, **Untested**.

**Task 7 is built but not yet verified.** The two submethods and the parent are
written; the three runs that would prove them are blocked by an MM4 editor tab
with unsaved changes, which only a person at the machine can clear. What was
learned on the way stands on its own.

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

## The block, and what can be done about it

**Ran.** The unsaved-tab hazard from lesson 07 returned, and this time it could
not be worked around:

- A **brand-new filename is also blocked**. The block is global, not per method.
- **The remote API cannot clear it.** Every command the client offers is now in
  [`reference/remote-api.md`](../reference/remote-api.md), and there is no open,
  save or close for a method.
- MM4's document tabs are **not in the accessibility tree** and refuse
  background clicks and keystrokes, so even a screen tool cannot reach them
  without taking the whole screen.

So **an unsaved editor tab is a hard stop that only a person can clear**. That
is a real limit on unattended running and belongs in any plan that assumes an
agent can drive this machine alone.

**Untested:** why MM4 marks a tab modified at all. Comparing a method we wrote
with MM4's own save of it shows only two kinds of difference, neither obviously
meaningful: .NET `List` `Capacity` hints (we write 11 where MM4 writes 16) and
the indentation of the worktable map. If writing byte-identical files stopped
MM4 treating ours as changed, the whole class of problem would go away. Worth
an experiment when the machine is free.

## What the check will be

Written before the runs, as the ladder asks:

| Run | Expected |
| --- | --- |
| Parent | Both markers in the log, `SubProcess` lines for each child, 12 dispense columns from the first child and 96 worklist volumes from the second, `1 of 1 method(s) completed successfully`. |
| `AGENT Sub Columns` alone | Exactly task 4's result: 12 passes, dispense columns 0-11, aspirate held at 0. |
| `AGENT Sub Normalize` alone | Exactly task 5's result: all 96 wells matching the worklist. |
| Negative control | The parent with its worktable map removed must fail with the plate error above -- which is already recorded, since that is how the semantics were found. |
