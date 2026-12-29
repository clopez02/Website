# Lesson 09 -- task 8: a C# script step

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument.
Tags are the playbook's: **Ran**, **Read**, **Untested**.

**Task 8 passes.** A `Run Script` step clears the variables a run is about to
use -- Cyrus's init pattern, so no run ever starts on a value the last one
left behind.

| Run | Result |
| --- | --- |
| Three stale variables set, then init | `cleared 3 variable(s): AgentDone was '48', AgentVolume was '85', AgentCol was '11'`, and all three read back empty over the API |
| A variable not on the list | `ColVar` still `12`: the script clears only what it is told |
| A `&` slot | `skipped 1 slot(s)` |
| A name the workspace does not have | `no such variable: NoSuchVariable`, and the run still succeeds |
| The list file missing | the run fails, and the script's own message comes back through `GetLastErrorMessage` |

## How MM4 runs C#

**Read, then Ran.** `Run Script` (CommandId `d0c5a4f4-d8f0-496c-a957-3231fec42ea9`,
Logic device) has one parameter that matters: `Filename`, relative to the
workspace's `Scripts` folder. 72 steps in LO5042 use it.

A script is a `.cs` file holding one class:

```csharp
public class MMScriptExecutor : IMMScriptExecutor
{
    public void Execute(IMMApp app) { ... }
}
```

MM4 compiles it **at run time**, so a mistake is a failing step, not a build
error. There is no separate compile command, which makes the practice loop
here -- write, run, read the log -- the only way to check one.

### What a script can reach

**Read**, from `IMMApp` in `MMScriptObjects.dll`. Far more than variables.
The full list is in [`reference/script-api.md`](../reference/script-api.md);
the ones that change what is possible:

- `OutputMsg(message, isError)` -- **writes into the run log**. This is what
  makes a script checkable from outside: the log becomes evidence rather than
  the script's own say-so. Every claim in the table above is a logged line.
- `IsExecuteMode` -- a script can tell Test mode from the real instrument, so
  it can refuse to do something real. Worth using in anything that moves.
- `IsStopSignal` / `QuitOnStopSignal` -- a long script can be stopped
  cooperatively instead of being killed.
- `AddPlateToWorktable`, `RemovePlateFromWorktable`, `MovePlate`,
  `SetBarcode` -- **the worktable can be built from code at run time**. This
  is the piece Cyrus's four-plate design needs, and it is **Untested** here.
- `GetMMServerVariable` and the other `GetMMServer*` calls -- a script can
  talk to *another* MM4 instrument over the same remote API this agent uses.
- `WorkspaceScriptsPath`, `WorkspaceOutputPath`, `Username`,
  `PermissionLevel`, `Email`.

## Two limits found the hard way

**Ran. A workspace variable cannot be created from outside MM4.**
`SetVariable` over the remote API answers **`UnknownVariable`** for a name the
workspace does not already have, and adding it to
`WorkspaceVariables.config` by hand does **nothing** while the workspace is
loaded -- MM4 holds its own copy. The file was restored afterwards.

**Ran. `GetVariableValue` throws for an unknown name** rather than returning
null, which kills the run at that step. The script catches it and reports the
name instead, which is why the unknown-name control above still succeeds.

Together these shaped the design: **the list of variables to clear is a file,
not a variable.** `AGENT_Init.cs` reads `AGENT_Init.txt` from the Scripts
folder, which an agent can write from outside without anyone opening the GUI.
A variable would have needed a person in the editor first.

The file uses Cyrus's convention -- entries delimited with `+`, and `&`
meaning "skip this slot" -- so positions survive even when one slot is empty:

```
AgentDone+&+AgentVolume+AgentCol
```

[`tools/initlist.py`](../tools/initlist.py) writes and reads that form, so the
convention lives in one place on the Python side as it does in the C#.

## Clearing the unsaved-tab block without a person

**Ran, and this changes how much of this an agent can do alone.** Lesson 08
recorded the block as something only a person could clear. That is too
pessimistic. When the starred tab is the one in front, **the ribbon's Save
button accepts a background click**, and the block lifts at once:

```
app_click  window 14  (125, 78)   ->  Invoke on AXButton 'Save'
```

The tabs themselves still refuse background clicks and are absent from the
accessibility tree, so **a starred tab that is not in front still needs a
person** -- which is the case Cyrus hit. But the common case, where the method
that just failed is the one showing, an agent can now clear itself. If Save is
greyed out, there is nothing to save and the block is elsewhere.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected behaviour written down first | Yes: the five-row table was the plan. |
| 2. Opens with no resource-validation error | Yes. |
| 3. Runs to the end in Test mode, compared by script | Yes, and twice over: the log lines are asserted with `--contains`, and the variables are read back over the API. |
| 4. A wrong result must fail | Yes: the missing list file fails the run; an unknown name is reported; and a variable left off the list stays untouched, which would catch a script that cleared everything. |
| 5. Saved in MM4 and run again | Not done. |
| 7. Which output, and was it right | A file for the input list, and the run log for the output. Right: both are readable and writable from outside MM4, which a variable would not have been. |
