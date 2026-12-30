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

**Not yet ruled out**, in the order I would test them:

1. **Test mode may serialise.** The simulator has no reason to overlap work
   that costs no real time, and this would explain it completely.
2. **Starting the parent over the remote API may serialise it.** Cyrus has
   already said that API-driven execution needs one method to finish before
   the next starts; whether that reaches down into subs is unknown.
3. **Concurrency may need a different construct.** The logs mention
   `Concurrent method 'Main' (Main)`, which suggests concurrency is a
   property of a top-level method rather than of a `Run Sub` flag.

Cyrus's own constraint from earlier is consistent with all three:
concurrency only from the parent method, never several levels down.

## The status variable is a number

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
