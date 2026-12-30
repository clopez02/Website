# Lesson 12 -- task 11: the parallelisation that did not happen

Run on 2026-12-29/30 in MM4 1.4.9557.23773, workspace LO5042, Test mode, no
instrument. **This task is not finished.** It is written up now because the
negative result is the useful part.

## What was asked

Cyrus, 2026-12-30: turn the protocols into **slot-based parallelisation**.
Assume the channel strings and the per-slot protocol arrive as a mock input
file of one to four plates, and that the RPC plates are already on the vac
deck. Give each slot its own vacuum submethod, `Standard_Vac0..3`, with its
own `VacStatus0..3`, so a slot that is actively vacuuming is **skipped**
rather than waited for.

## What works

The scheduling logic, in `tools/slots.py`, with 22 tests:

```
nothing running   -> start slot 0
slot 0 active     -> start slot 1     <- skipped, not waited for
0 and 1 active    -> start slot 2
all three active  -> None             <- the only moment to wait at all
```

The mock input uses Cyrus's conventions, `+` to separate and `&` to hold a
position open:

```
Plates=RPC_1+RPC_2+RPC_3+&
Protocols=Standard_Vac+Standard_Vac+pulse1min_Vac+&
Channels=111...+101...+110...+&
```

`&` has to **hold the position** rather than drop it, because the submethod
names are numbered: dropping slot 3 would renumber the others and run the
wrong vacuum.

## What does not work, and this is the finding

**`Run Sub` with `WaitForExecution` False did not overlap anything.**

```
16:51:24.1  Standard_Vac0  started      (9 s)
16:51:33.4  Standard_Vac0  completed
16:51:33.8  Standard_Vac1  started      (6 s)   <- 0.4 s after the last ended
16:51:40.1  Standard_Vac1  completed
16:51:40.6  pulse1min_Vac2 started      (3 s)
16:51:43.9  pulse1min_Vac2 completed
```

9 + 6 + 3 = 18 seconds, the **sum**. Parallel would have been 9, the
longest. Each sub begins 0.4 s after the previous one ends, three times
running -- that is serialisation, not scheduling noise.

The run **completed successfully**. Every step did what it was told. Without
a timing check this would have been reported as a pass, which makes it the
seventh thing on this platform that reports success while not doing the job.
The negative control -- `slots.schedule()`, the order with nothing
overlapping -- is what caught it.

**Ruled out:** worktable inheritance. A second run with
`InheritWorktable` False on all three subs gave the same serial pattern
(16:53:04 .. 16:53:25, 9 then 6 then 3).

**Answered on 2026-12-30.** None of my three guesses was right. The
workspace is configured to do exactly this:

```
C:\MethodManager4\Workspaces\LO5042\WorkspaceSettings.config

  <StopSignalAfterCommandError>true</StopSignalAfterCommandError>
  <RunConcurrentSubAsSequential>true</RunConcurrentSubAsSequential>
  <ShowAllRuntimeMethods>false</ShowAllRuntimeMethods>
```

**`RunConcurrentSubAsSequential` is `true`.** `WaitForExecution` False was
being honoured exactly as written and then overridden by the workspace. Not
a Test-mode artefact, not the API, not the wrong construct -- a setting, and
one that does not appear on the command in the editor, which is why Cyrus
had not found it either.

Worth noting what the three guesses had in common: each was a theory about
MM4's *behaviour*, and none of them was "look for a setting". The evidence
that would have pointed there was already in hand -- the same workspace
settings file had been read twice today for other reasons.

## The status variable is a string after all

**Corrected 2026-12-30 by Cyrus's `Train_Agent_Concurrent_Await` template.**

Everything in the section below about `Expression` is true. The conclusion
drawn from it was not. The command for assigning a **string** is
**`String Builder`**, which takes the same three parameters, interpolates
`#variable#`, and is what his template uses for every status, list and
built name:

```
String Builder   Expression='Idle'                 -> VacStatus0
String Builder   Expression='TipsBuff_#cur_reagent#' -> TipSource
String Builder   Expression='01+01+05+01'          -> Cur_Reagents
```

So the status is `Idle` and `Active`, as it should have been.

The mistake is worth naming because it is not about MM4: **I found that one
command could not do a thing and concluded the platform could not**, without
going to look for the command that could. The workspace had 1,500 steps of
evidence in it.

## What Expression actually does

`Expression` is a **numeric** evaluator, so `VacStatus` holds 0 for idle and
1 for active. Both string forms were tried on a filename MM4 had never
opened, so neither failure was a stale tab:

| written | MM4 said |
| --- | --- |
| `idle` | `Undefined symbol "idle" (column 1)` |
| `"idle"` | `Unexpected character encountered '"' (column 1)` |

All thirteen distinct `Expression` steps in this workspace are arithmetic,
which agrees. The words `active` and `idle` stay everywhere a person reads
them; the method writes 1 and 0. A `Run Script` step can write a real string
with `app.SetVariable`, at the cost of a script per status change.

## Blocked on

`VacStatus0..3` do not exist, and **a workspace variable cannot be created
from outside MM4** (lesson 09). The runs above use existing variables as
stand-ins -- `AgentDone`, `AgentVolume`, `AgentCol` -- which proves the
mechanism but not the naming. The generator takes the names as a parameter,
so the real version is one flag away.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected behaviour written down first | Yes, as `slots.schedule()`: the serial order, written as the thing that must **not** happen. |
| 2. Opens with no resource-validation error | Yes. |
| 3. Runs to the end in Test mode | Yes -- and that is the problem. It runs clean while doing the wrong thing. |
| 4. A wrong result must fail | Yes, and it did. The check caught my own run. |
| 5. Saved in MM4 and run again | Not done. |

## What changed on the instrument, 2026-12-30

Three changes, each on Cyrus's own say-so, each with a backup beside the
file it changed:

| | |
| --- | --- |
| `WorkspaceSettings.config` | `RunConcurrentSubAsSequential` **true → false** |
| `WorkspaceVariables.config` | deleted `VacStatu3`, his mistype, unreferenced by any method |
| `Train_Agent_Concurrent_Await.met` | step 51's `Loop Until` counter and bound swapped |

Backups: `*.pre-concurrent-20261229`, `*.pre-typo-20261229`,
`*.pre-loopfix-20261229`.

The loop fix makes the three loops consistent -- the counter in
`VariableName`, the bound in `ValueVariable`:

```
49  Loop Until  p >= Cur_ActiveSlots
50  Loop Until  c >= Cur_CyclesMax
51  Loop Until  k >= maxSteps          (was: maxSteps >= k)
```

**The swap exposes a second thing.** `maxSteps` is never assigned anywhere
in the method -- the fifteen variables it does assign are listed in the
file, and that is not one of them. So the outer loop now reads whatever
the workspace variable happens to hold from a previous run. Before the
swap this was hidden, because the loop was incrementing `maxSteps` itself.

This is precisely the stale-variable problem Cyrus described wanting an
init for, in the very first conversation about this architecture. It is
also what `protocol.longest()` computes: the number of steps in the
longest protocol in the batch. Not added to his method -- he approved the
swap, not a new step.

Two things still have to happen in MM4 itself, and neither is something a
file edit can do:

1. **The workspace must be reloaded** for the settings change to take
   effect. The running MM4 read that file when it opened the workspace.
2. **MM4 must not save over these files.** It holds its own copy of an
   open method and of the workspace state, and writes them on save or on
   close. The stale-tab incident earlier today was the same mechanism in
   the other direction.

## Running it, 2026-12-30

### The script compiles only once its API is copied, not guessed

First run: `There were 5 compile errors`, step 4. I had written the C#
against an API I assumed:

| what I wrote | what MM4 has |
| --- | --- |
| `using MethodManager.Scripting;` | `using MMScriptObjects;` |
| `app.GetVariable(name)` | `app.GetVariableValue(name)` |
| `app.WriteToOutput(text)` | `app.OutputMsg(text, isError)` |

The class and method signatures were right, because those I had copied
from `AGENT_PlateVI.cs`. The three I got wrong are the three I filled in
from memory.

`commands.py` opens by saying every CommandId was copied from a method
that runs and none was invented. I wrote that, and in the same sitting
invented a C# API instead of reading the script sitting next to mine in
the same folder.

### The emitted lists match the Python exactly

With the API fixed the script ran, and this is the first cross-check
between the two implementations of the rule:

```
log     AGENT_Protocol init: maxSteps=5 activeSlots=4
python  maxSteps=5 activeSlots=4

log     k=1 reagents=01+01+01+05
        vacuums=Standard_Vac+Standard_Vac+Pulse_Vac+Pulse_Vac
        cycles=3+3+3+3 maxCycles=3
python  identical
```

Also Cyrus's own worked example, `01+01+01+05`, now produced by the
instrument rather than by a test. The three `ListParser` steps then ran
and completed.

### There are two concurrency switches, not one

Step 32: *"Concurrent sub-methods are not allowed with the current
application settings"*.

```
Workspaces\LO5042\WorkspaceSettings.config
  <RunConcurrentSubAsSequential>false</RunConcurrentSubAsSequential>   <- changed

C:\Users\<user>\AppData\Local\MethodManager4\methodmanager.config
  <Simple name="ConcurrentProcessesAllowed" value="False" />           <- the blocker
```

The first is per workspace and is now off. The second is per
**application and per user**, and it is the one `Run Sub` checks. The
error message says "application settings" and means it literally.

Worth noting how close this came to looking solved. The workspace
setting was found, changed, lost to an overwrite, re-applied, verified
in the file, and verified to survive a launch -- a tidy chain of
evidence for a conclusion that was still wrong, because nothing in it
tested the thing the error turned out to be about. Only running the
method found the second switch. That is Cyrus's rule earning its place
at the top of REVIEW.md within an hour of being written there.

Not changed: it is an application-level setting belonging to the user,
and MM4 rewrites that file on close, so it has to be set in MM4's own
UI or with MM4 shut.

### The application switch has no control in the UI

Looked, with Cyrus's go-ahead to set it. MM4's ribbon has exactly one
`Options...`, and it opens **Workspace Options: LO5042**:

```
[ ] Show command prompts even if there are no parameters to set.
[ ] Show all methods at runtime.
[ ] If Concurrent Methods option not set then run all concurrent methods
    sequentially (don't treat as an error).
[x] Method errors stop all concurrent methods immediately ...
...
            Concurrent methods option is not enabled.
```

Two things in one dialog. The third checkbox is
`RunConcurrentSubAsSequential` and it is **unchecked**, which confirms
the file edit took and is what MM4 is actually using. And the line at
the bottom is not a control -- it is a statement of the application's
state, with nothing to click.

The other ribbon gears are `Initialize Hardware...` and `Show
Worktables`. There is no application-options dialog in this build, so
`ConcurrentProcessesAllowed` can only be set in
`AppData\Local\MethodManager4\methodmanager.config`, which MM4
overwrites on close. It therefore has to be set **while MM4 is shut**.

Incidentally the editor was showing the generated driver correctly --
`Cur_ProtocolMode = init`, `Run script 'AGENT_Protocol.cs'`, the three
nested loops, `Parse [Cur_Reagents] using '+' ... save element [p]`.
Independent confirmation that what `met.py` writes is what MM4 reads.

## It overlaps. 2026-12-30, 18:26-18:31

With `ConcurrentProcessesAllowed` set to True in
`AppData\Local\MethodManager4\methodmanager.config` while MM4 was shut,
and MM4 reopened:

```
AGENT Task11 Driver c7f0.met  MethodCompleted  18:31:11.6
48 submethod runs, no errors, peak 2 concurrent, 12 overlapping pairs

Standard_Vac0  18:26:31.7 -> 18:26:36.4
Standard_Vac1  18:26:35.7 -> 18:26:40.4     starts 0.7s before Vac0 ends
Pulse_Vac2     18:26:41.0 -> 18:26:50.3
Pulse_Vac3     18:26:45.4 -> 18:26:53.8     starts 4.9s before Vac2 ends
```

Against the same design measured two runs earlier, where three
submethods took 9s, 6s and 3s **back to back** and the total was exactly
their sum, this is the behaviour Cyrus asked for: *"one slot doesn't
hold up another"*.

The profile durations survive too. Standard spans about 4.7s around a
3.0s wait, Pulse about 9.3s around 7.2s -- Pulse stays the longer one,
which is what `SIMULATION_SCALE` was written to preserve and the reason
a flat simulated wait would have been useless here.

### Peak is 2, not 4, and that is correct

Worth being precise rather than claiming four-way parallelism. The `p`
loop visits one slot at a time and takes roughly 4-5 seconds a slot in
simulation, while a simulated vacuum lasts 3s or 7.2s. So a slot's
vacuum is still running when the next slot launches, and usually
finished by the slot after that.

On the instrument the numbers invert: 25s and 60s vacuums against the
same few seconds of loop, so three or four would be in flight at once.
What the run proves is the property, not the number -- a slot launches
while another is vacuuming, which is exactly what could not happen
before.

### What broke on the way, and the check it bought

The first run with concurrency on failed at the driver's `Loop Until`,
which looked like a concurrency fault. It was not. The vacuum submethod
called `AGENT Vac Wait.met`, a file nothing had ever written -- I had
invented a nested submethod instead of simply waiting. The sub loaded,
ran two steps, failed on the third, and the error surfaced in the
*parent's* loop a step later.

`methodcheck.missing_submethods` now reports any `Run Sub` whose literal
`Filename` does not exist, and its test asserts it **fails** on that
exact path. A `FilenameVariable` is deliberately not flagged: it is
built at run time and unknowable from the file, and crying wolf on the
one dynamic call in the design would be worse than silence.

The vacuum sub is now `Active -> Wait -> Idle`, with a test that the
wait sits between the two. A sub calling a sub was an invention with
nothing behind it, in a file whose own docstring says every id was
copied from a method that runs.
