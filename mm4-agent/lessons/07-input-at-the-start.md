# Lesson 07 -- task 6: input asked at the start of a run

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument. Tags
are the playbook's: **Ran**, **Read**, **Untested**.

**Task 6 passes.** The method asks for a sample count and a volume, refuses
answers outside the stated limits before anything moves, and otherwise runs the
right number of columns at the volume given.

| Answered | What ran |
| --- | --- |
| 8 samples, 20 uL | 1 pass, column 0, 8 channels at 20.0 uL |
| 20 samples, 50 uL | 3 passes, columns 0-2 |
| 96 samples, 85 uL | 12 passes, columns 0-11, 85.0 uL each |
| **100 samples** | refused: `[Comment] Refused: more than 96 samples.` No Set Tip Type, no aspirate, no dispense. |
| **90 uL** | refused: `Refused: volume above 85 uL.` Nothing moved. |

## The hazard that cost the most: an unsaved tab stops everything

**Ran, and this is the worst failure shape seen so far.**

Halfway through this task MM4 stopped running anything. `StartMethod` returned
**`OK`**. No method started, no line in the log, state stayed `NoActiveMethod`
-- and `GetLastMethodResult` kept reporting the **previous** method's
**`Success`**.

So the remote API said *OK* and then *Success*, and nothing had happened.

It was not the new method: **task 4's method, which had run perfectly an hour
earlier, did nothing either.** The cause was an MM4 editor tab with unsaved
changes, left by a probe I had saved from the GUI -- the little `*` on the tab.
Clicking Save in the ribbon fixed it immediately and every method ran again.

An agent reading `OK` and `Success` would have believed a run happened and
checked a log that still held the previous run's output. Combined with the
stale-copy hazard in lesson 04, **MM4's remote API cannot be trusted to tell
you that your method ran.** `tools/mm4_remote_run.ps1` now insists that
`GetLastMethodResult` names the method it started, and fails loudly otherwise:

```
NOTHING RAN. MM4 reported the last result as 'AGENT Probe Expression.met', not 'AGENT Task6 Start Input'.
Most likely an MM4 editor tab has unsaved changes (a '*' on the tab).
```

**Untested:** whether a remote call can detect or clear an unsaved tab.

## A modal dialog does not always deadlock the server

**Ran.** Lesson 01 recorded that a modal dialog deadlocks MM4's command server.
That is narrower than it looked. A dialog **already up when `StartMethod` is
called** deadlocks it. A dialog the running method **raises itself** does not:
`StartMethod` returns `OK`, the method waits at that step, and `GetMethodState`
keeps answering `Busy`.

So an interactive method can be started remotely and then answered. The
`User Input` dialog is its **own top-level window**, so it can be answered
without taking the screen from anyone: its text field refuses a background
click, but setting the field's value and invoking the `OK` button both work in
the background. All five runs above were driven that way.

`mm4_remote_run.ps1` gained `-WaitSeconds` for this, since the default stop
would otherwise cancel a method that is waiting for a person -- which is what
happened on the first try: `Command 'User Input', line 1, was interrupted due
to Command is required to exit on Stop signal`.

## Harvesting from methods misses whole commands

**Read, then Ran.** `reference/commands.md` was built from the methods in this
workspace, so it only holds commands somebody here has used. The help file's
own topic list is the real catalogue. From
`Help Documentation\Commands\Core.chm`, **eight core commands have no example
in LO5042 at all**:

```
Abort Method   Begin ForEach   Break   Exit method
Info           Run Exe         Time past   Write To Output
```

and a ninth, **`User Input`**, which is exactly what this task needed. This is
Cyrus's point about the documentation from the other side: the manual is out of
date, but it still lists things our harvest cannot see. Use both.

`User Input`, read back from a method MM4 saved:

```
CommandId    f5d23139-89eb-489c-ad09-87bcefd9ed5d   (Logic device)
UserPrompt          String   the text the operator sees
UserPromptVariable  String   that text from a variable instead
VariableName        String   where the answer is stored
```

**There is no range or validation field.** Limits are the method's own job,
which is why this task is mostly `If` steps.

## Two arithmetic facts that shaped the method

**Ran. `Expression` is floating point.** `(8+7)/8` gives **1.875**, not 2:

```
AgentDiv8  = 1.875     AgentDiv20 = 3.375     AgentDiv96 = 12.875
```

There is no integer division and so no obvious ceiling, which rules out the
natural "columns = ceil(samples/8)". Instead the loop **counts samples**:
starts at 0, steps by 8, and stops when it reaches the sample count. 8 gives 1
pass, 20 gives 3, 96 gives 12. The column index is `#AgentDone#/8`, which is
exact because that value is always a multiple of 8.

Reading those numbers back needed no new command: `MM4Client.GetVariable`
fetches any workspace variable after a run, which makes a probe method a
one-step experiment.

**Ran. `If` has no `<` or `<=` here.** The operators the workspace uses are
`==`, `>`, `>=`, `Contains`, `Matches` and `Omits`. So a lower limit is
`If value >= limit { work } Else { refuse }`, and an upper limit has to be
turned around: `If value > limit { refuse } Else { work }`. The builder has one
helper for each, and they nest.

## A limitation worth stating plainly

With 20 samples the method runs three columns and **the third still moves all
eight channels**, so 24 wells are pipetted, not 20. The task's checks do not
catch this because they are about the input reaching the loop, but it would be
wrong on an instrument.

Fixing it properly means turning off the channels past the sample count. The
tool for that is task 5's VI string, which can set a per-channel volume of 0 --
but a VI string is set once before the run, not per pass, so a correct version
needs either a VI string covering the whole plate in one aspirate, or per-well
`enableVariable` parameters. **Untested** which of those MM4 allows.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected behaviour written down first | Yes: the table above was the plan. |
| 2. Opens with no resource-validation error | Yes. |
| 3. Runs to the end in Test mode, compared by script | Yes, five runs. |
| 4. A wrong result must fail | Yes: both refusals assert `--aspirate-columns ""` and `--dispense-columns ""`, so any movement at all would fail them. |
| 5. Saved in MM4 and run again | Not done for this method. |
| 7. Which output, and was it right | Native. Right: two numbers from an operator need no worklist. |
