# Where to look, if you are reviewing this

> **The rule that outranks everything below.** Cyrus, 2026-12-30, for every
> agent: *"we should actually run the method through native Start/Run or API
> call the method to run -- whichever works as a way to verify it actually
> executes."*
>
> A method that parses, balances and passes every check in this repo is **not
> verified**. Start it, trace the variables, read the log. Nothing here
> substitutes for that, and this file exists mainly to list the ways a static
> check can pass on something broken.

Written 2026-12-29, after tasks 1-9. Everything below ran in MM4
1.4.9557.23773 against workspace LO5042, in **Test mode only**, with no
instrument on the network.

## If you read three things

1. **[`PLAYBOOK.md`](PLAYBOOK.md)** -- everything an agent needs to know
   before touching MM4, with each claim tagged **Ran**, **Read** or
   **Untested**. The three hazards at the top are the ones that cost real
   time.
2. **[`lessons/10`](lessons/10-picking-the-output.md)** -- the last task, and
   the one where two of my six answers were wrong. It records the
   corrections and the rule behind them.
3. **[`lessons/06`](lessons/06-worklist-volumes.md)** -- worklists and the
   well order, which is where a silent, plausible-looking wrong answer lives.

## The thing worth disagreeing with first

**Six things on this platform report success while doing nothing, or while
doing the wrong thing.** Cyrus found the last two by reading the methods,
which is worth knowing when weighing how much the checks here are catching. Each is written up where it was found:

| | Looks like | Lesson |
| --- | --- | --- |
| An MM4 editor tab with unsaved changes | `StartMethod` returns OK; the previous run's result is reported again | [07](lessons/07-input-at-the-start.md) |
| A method MM4 refused to load | identical to the above, from outside | [10](lessons/10-picking-the-output.md) |
| A stale copy of a method MM4 already had open | the log honestly describes the **old** version | [04](lessons/04-one-column-one-transfer.md) |
| A portrait well string read as landscape | the run succeeds, having pipetted the wrong wells | [10](lessons/10-picking-the-output.md) |
| `Set Tip Type` instead of `Load Tips` | the run succeeds, having never picked up a tip | [11](lessons/11-tips-the-way-the-lab-does-them.md) |
| Teach labware used as a tip box | the run succeeds, pipetting from labware meant for teaching coordinates | [11](lessons/11-tips-the-way-the-lab-does-them.md) |

If any of those is wrong, or has a cause I have mis-attributed, that is the
most useful thing to catch.

## What is claimed, and how it was checked

Every task writes its expected behaviour **before** the run, compares the run
log against it with a script, and then shows the check failing on a wrong
answer. Where a check does not exist, the lesson says so. Where something is
inferred rather than observed, it is tagged **Untested** -- there are 30-odd
of those, and they are deliberate.

Run the checks yourself:

```
python -m unittest discover -s local/tests        # 245 tests
python mm4-agent/tools/methodcheck.py "<a .met>"  # static checks on a method
```

## What is in your workspace that was not before

All of it is named `AGENT...`, so nothing of yours was touched. **27 methods**
in `Methods\`, **2** in `Methods\Submethods\`, and four files in `Scripts\`:
`AGENT_Init.cs`, `AGENT_Init.txt`, `AGENT_PlateVI.cs`,
`AGENT_Probe_Worktable.cs`. Say the word and they go; I have left them so you
can open and run them.

Two files of yours were edited and **both were restored**:
`WorkspaceVariables.config` (I added a variable to test whether one could be
created from outside -- it cannot) and the tip-type placeholders from task 0,
which still hold a **placeholder `DDX-96-1250F`** and are the reason this
workspace must not go to an instrument yet.

MM4 itself added `ColVar`, `AgentSampleCount`, `AgentDone`, `AgentVolume` and
`AgentCol` to `WorkspaceVariables.config` when I made them through the
editor's variable picker.

## What is not done

- **Task 10**, the Protocol architecture, deferred by you pending this review.
- **Task 11**, over-capacity transfers, added by you on 2026-12-29 and not
  started.
- **Check 5** of the ladder -- save a generated method in MM4 and run it
  again -- was only done for task 1.
- Eight core commands still have no example anywhere here:
  `Abort Method`, `Begin ForEach`, `Break`, `Exit method`, `Info`,
  `Output Worktable`, `Run Exe`, `Time past`, `Write To Output`.

## Task 11 with real movements -- run 3c8e, 29 Dec 2026

`AGENT Task11 Driver 3c8e.met`, 68 steps, protocols M1-M4.
`result=Success`, `MethodCompleted 18:57:37.0`, **0 errors**.

Checked against the protocol rather than eyeballed:

| | |
|---|---|
| transfers | 48 aspirates, 48 dispenses -- exactly the 48 the protocol asks for |
| source plates | the full ordered sequence matches `Buffer_<reagent>` for every step, cycle and slot |
| dest plates | the full ordered sequence matches `RPC_01..04` by slot |
| tip reuse | 31 loads for 48 transfers, so 17 reuses; every load has its eject |
| end state | last tip action is an eject, pump ends Inactive |
| concurrency | 48 vacuum runs, peak 2 concurrent, 12 overlapping pairs |

The tip reuse is visible in the log at `k=1`, where the reagents are
`01+01+01+05`:

    Load TipsBuff_01 -> Buffer_01 -> RPC_01
                        Buffer_01 -> RPC_02     (tips kept)
                        Buffer_01 -> RPC_03     (tips kept)
    Eject TipsBuff_01, Load TipsBuff_05
                        Buffer_05 -> RPC_04     (reagent changed)

Peak concurrency is 2 rather than 4 because in simulation the pipetting
takes longer than the vacuums (4-5 s per slot against 3 s and 7.2 s).
On the instrument the vacuums are minutes and the pipetting seconds, so
the four overlap fully.

## Task 13, the priority loop -- runs p1a, g1b, g1c, 29 Dec 2026

Priority reorders **each protocol's own steps**, not the slots against
each other: M4 is written `05, 02, 07@-1, 07@2, 06` and runs
`07, 05, 02, 06, 07`. So the sweep has to enclose the step loop, not
sit inside it, and `k` counts the steps at the current priority rather
than the written step numbers.

`AGENT Task11 Driver p1a.met`, 77 steps, M1-M4. **`result=Success`**,
0 errors. The sweep and every row it emitted:

| priority | steps | reagents by slot |
|---|---|---|
| 2 | 1 | `&+&+08+07` |
| 1 | 1 | `&+&+02+&` |
| 0 | 4 | `01+01+01+05`, `02+03+02+02`, `02+02+&+06`, `&+04+&+&` |
| -1 | 1 | `&+&+&+07` |

Python's `filter_to_priority` and `steps_at_priority_count` produce the
same four rows, so the two sides agree on more than the shape.

### The counter goes up

Cyrus: *"we can't step -1 even if it accepts it"*. The sweep runs
highest to lowest, so the loop counts `pr` from 0 to `PrioRange` and
the method works the priority out as `#PrioMax#-#pr#`. That is an
`Expression`, not a `String Builder`: a String Builder would assign the
literal text.

### An empty priority has to be branched around

The sweep covers a contiguous range, so a priority nobody uses still
comes round, and an MM4 loop is do-while. `gap.txt` is a batch with
steps at 3 and 0, so 2 and 1 are empty.

`AGENT Task11 Driver g1b.met` (guarded), **`result=Success`**:

    prio=3 steps=1 ... reagents=01+&
    prio=2 steps=0 (nobody at this priority; skipped)
    [Comment] no steps at this priority; nothing to do
    prio=1 steps=0 (nobody at this priority; skipped)
    [Comment] no steps at this priority; nothing to do
    prio=0 steps=1 ... reagents=02+03

`AGENT Task11 Driver g1c.met` is the same method with the guard, its
comment, its Else and its End If removed -- still balanced, so nothing
structural catches it. **It also reports `result=Success`**, and runs
two phantom passes:

    prio=2 steps=0 (nobody at this priority; skipped)
    prio=2 k=1 reagents=&+& vacuums=&+& cycles=&+& maxCycles=0
    prio=1 steps=0 (nobody at this priority; skipped)
    prio=1 k=1 reagents=&+& vacuums=&+& cycles=&+& maxCycles=0

That is the whole argument for the guard: without it the method does
not fail, it quietly does a pass of nothing. Here every slot is `&` so
nothing is pipetted, but the result code cannot tell the two methods
apart, and neither can `methodcheck`.
