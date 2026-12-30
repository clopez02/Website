# Lesson 05 -- task 4: the whole plate in one loop

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument. Tags
are the playbook's: **Ran**, **Read**, **Untested**.

**Task 4 passes, including the check task 3 left open.** Six steps, one transfer
block, twelve columns:

```
[0] 'Comment'             x1
[1] 'Set Tip Type(VVP96)' x1
[2] 'Begin Loop'          x1
[3] 'Aspirate(VVP96)'     x12   Source_Res, column 0 every pass
[4] 'Dispense(VVP96)'     x12   Dest_Plate, columns 0,1,2 ... 11
[5] 'Loop Until'          x12
```

## Asking MM4 instead of guessing

**Read, from Cyrus:** the Help manuals are out of date, and clicking a step in
MM4 shows parameters they do not list. That is exactly how this task was
solved, and it turned a guess into an answer in one step.

Double-clicking the task 3 Aspirate opens a dialog whose top line is
**`Plate | Column | Row`**, each with a small green button that opens a
**Select Variable** picker with a `New` button. The harvested
`reference/commands.md` had no such parameter, because it only lists what the
workspace's own methods happen to use and all of theirs sit at column 0.

Rather than guess the name, I bound a new variable in the dialog, saved as
`AGENT Probe ColumnVariable.met`, and read what MM4 wrote:

```xml
<Item><Simple value="columnOffset"         /><Simple type="System.Int32, mscorlib"  value="-1"     /></Item>
<Item><Simple value="columnOffsetVariable" /><Simple type="System.String, mscorlib" value="ColVar" /></Item>
```

So the rule is **`<param>` and `<param>Variable` side by side**, which matches
`plateVariable`, `heightVariable` and `volumeVariable` already in the reference.
When a variable is bound it wins: `columnOffset` was left at `-1` by a stray
click of mine and the run still went to columns 0-11.

**Using the editor as the oracle is cheaper than reading the file format.**
Bind the thing in the dialog, save, diff. That is the move for every later
question of this kind.

## Variables belong to the workspace, not the method

**Ran, and it matters more than it looks.** `ColVar` appears **once** in the
saved method -- as the step's binding. The variable itself is not in the method
file at all. It is in `LO5042\WorkspaceVariables.config`:

```xml
<Variable><Name>ColVar</Name><Value>0</Value></Variable>
```

Three consequences:

1. **Two methods that use the same variable name share the variable.** There is
   no method-local scope. Agent-written methods should use a prefix.
2. **Values persist between runs.** That file still holds `VaccMet1..4 =
   Finished` from a real run in July, and `RPCWashTime` with a July timestamp. A
   method that reads a variable before writing it gets whatever the last run
   left behind -- including a run from months ago, or from a different method.
3. Creating a variable means writing a workspace file. `Begin Loop` seeds its
   own variable at runtime, so a loop needs no setup, but anything read before
   it is written does.

Point 2 is worth raising when we get to the protocol architecture: `VaccMet1-4`
is exactly the four-plate state Cyrus described, and it is held in shared,
persistent, workspace-wide storage.

## The loop

**Read, from `Reagent Drain.met` and the two NGS methods**, then **Ran**:

- `Begin Loop` takes `VariableName` and `VariableValue`, the starting value.
- `Loop Until` takes the same variable, plus `Operator`, `VariableValue`,
  `StepSize`, and `UseValueVariable`/`ValueVariable` to compare against another
  variable instead of a constant.

`Operator '>'`, `VariableValue 11`, `StepSize 1` from 0 gives **12 passes**: the
pass at 11 runs, then the step takes it past the test. The NGS method uses
`UseValueVariable True` with `ValueVariable ProcessCount` to get its bound at
runtime, which is what task 6 will need.

`columnOffset` is **zero-based**: offset 0 is the plate's column 1.

## What the log gives a checker

**Ran.** Each pass logs the plate and the offset it went to:

```
[Lynx.Dispense(VVP96).VVP96] Plate 'Dest_Plate', column/row offset (3, 0), ...
```

`tools/runlog.py` reads these as `visits()` and the CLI takes
`--aspirate-columns` / `--dispense-columns`, where `0-11` is a range and `0*12`
a repeat. The task 4 check is one line:

```
--steps 39 --aspirate-columns "0*12" --dispense-columns "0-11" --aspirate <col> --dispense <col>
```

Asserting the **source stayed at column 0** is as important as the destination
walking. A method that moved both would still visit twelve columns.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected steps and volumes written down first | Yes, in the build script. |
| 2. Opens with no resource-validation error | Yes. |
| 3. Runs to the end in Test mode, compared by script | Yes, the one-liner above. |
| 4. A wrong result must fail | Yes: a column visited twice, eleven passes instead of twelve, and the aspirate wandering off the reservoir each fail. |
| 5. Saved in MM4 and run again | **Done**, via the probe: MM4 opened our generated task 3 method, let me edit a step and saved it, growing it from 25 KB to 57 KB with the full 66-location map. This was task 3's outstanding check. |
| 6. One transfer block, not twelve | Yes: the file holds exactly one `Dispense(VVP96)`. |
| 7. Which output, and was it right | Native. Right: a fixed 12-column sweep needs no worklist. |

## What MM4 fills in by itself

**Ran.** Comparing our hand-written Aspirate with MM4's save, MM4 added only
**eight** parameters, six of them defaults we had not written:

```
postDispenseMixVVPParamsAsp/Disp = Default    preAspirateMixVVPParamsAsp/Disp = Default
remainingTransfersSuffix = _remaining         tipLoadForceString = 75
```

So a generated step does **not** need an exhaustive parameter list. MM4 supplies
the rest on save, and runs without them even unsaved. That is worth knowing
before anybody tries to write all 480 parameters of a 96-channel step.

## Still open

- **Untested:** whether a remote call can make MM4 drop a method it has open, so
  an edit-and-rerun loop does not need a new filename each time (lesson 04).
- Cyrus, 2026-12-29: the training slides have a **normalization exercise** meant
  to teach a person. That is the right shape for task 5 (worklist volumes) --
  do their exercise rather than invent one.
