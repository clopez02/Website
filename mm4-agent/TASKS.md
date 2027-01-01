# Practice tasks

Status: **task 0 done on 2026-12-29; tasks 1-10 proposed.** Test mode runs with
no instrument, the run log carries named locations, mm coordinates and motion
profiles per step, and a method can be started remotely in Test mode with its
result read back -- [`lessons/00-simulation-route.md`](lessons/00-simulation-route.md)
and [`lessons/01-remote-control.md`](lessons/01-remote-control.md). Practice
happens in LO5042.

So the loop every later task needs is closed: **write a method, start it
without touching the GUI, read back whether it worked.** Task 1 is done too: MM4 opens, runs and
saves back a method `tools/met.py` wrote, unchanged in meaning.

Task 2 is done too: a method built from nothing runs, and it turns out a
generated method needs **no worktable map** -- MM4 writes an empty one on save.

Task 3 is done bar one check: the log reports per-channel volumes, we can write
a worktable map ourselves, and a transfer runs on exactly the eight channels
asked for.

Task 4 is done, and it closed task 3's outstanding check on the way: MM4 opened
our generated method, let a step be edited and saved it.

Task 9 is done, which finishes the original ladder. **Task 11** was added by
Cyrus on 2026-12-29 and comes before the architecture, since the architecture
will need it.

### What task 11 has to get right

Two things Cyrus has seen go wrong on EVO. Neither is MM4-specific as a
*principle*, so both are worth checking here even where the mechanism differs.

**A dropout is a zero, not a smaller n.** Norming 96 wells with A2 flagged
missing: looping 12 times with a sample count of 95 **skips H12**, because the
count runs out before the last position. Write **0 for A2 and keep n = 96**.
This platform already agrees -- a 0 in a VI string turns that channel off
entirely, and MM4 reported 24 channels for a 24-well pick rather than 96 with
72 zeros (lesson 10).

**Splitting interacts with the loop count.** When a volume needs two passes,
a run can **stop after 48 of 96 samples** unless the count is re-initialised
at the right point of the double loop. Cyrus's remedy on EVO: declare the
count *inside* the plate loop, set it to the span (8) except on the last pass
where it is the partial span (`n % span`; n = 12 gives 4), and re-initialise
it after the split-volume loop. Prove it with the log, not by reasoning about
it.

**Reuse tips** where the source and destination are the same sample.

### And the piece task 11 should also carry

Cyrus's per-slot waiting, 2026-12-30, because task 11's splitting loop is
exactly where a naive await would block everything:

- vacuum profiles named uniformly, `Standard_Vac0` .. `4` and
  `pulse1min_Vac0` .. `4`, so the driver **builds** the name;
- each submethod sets its status `active` on entry, `idle` on completion;
- the driver waits for slot `p` to be `idle` **only when it is next to
  process that slot**, so the other slots keep working meanwhile.

Doing task 11 this way exercises, in one method, every single thing that
tasks 1-9 got wrong or never touched: a real tip cycle, a disposable-tip
counter, ejection to waste, a split-volume double loop, and a wait that does
not block. That is the argument for one more task rather than calling the
training done.

The training deck's later exercises -- a daughter plate,
several plates in one worklist, then a user interface over it -- are the right
material for tasks 6 and 7, so keep using them rather than inventing tasks.

The tasks go from "can MM4 even open what we write" to a method an operator can
run from a file. They deliberately do not start from the LO5042 methods: those
are reference for the command vocabulary, not for how a method should be built
(Cyrus, 2026-12-29).

## Checks that apply to every task

1. The expected steps, wells and volumes are written down before the run.
2. MM4 opens the method with no resource-validation error, and the workspace log
   records no unknown labware.
3. The method runs to the end in Test mode, and a script compares MM4's run log
   with the expected results. The agent does not judge its own log by eye.
4. A copy with one wrong volume must fail that comparison. A check that cannot
   fail has not been shown to work.
5. The method is opened in MM4, saved there, and run again. It must still pass,
   because end users will edit these.
6. From task 4 on, a repeated block where a loop would do is a failure.
7. Each task records which output it chose -- native `.met`, worklist, or both --
   and whether that turned out right.

Check 5 is the one most likely to bite, because MM4 rewrites a method on save
and nothing yet says our file survives that. After three failed attempts at the
same problem, the agent stops and reports.

## The list

| # | Task | Output | Passes when |
| --- | --- | --- | --- |
| 0 | **Simulation route.** Open MM4 with no instrument on the network. Find out whether a workspace loads, whether a method opens, whether Test mode runs, what the log records per step, and whether anything outside the GUI can start a Test-mode run | - | **Done.** Test mode runs with nothing connected, the log is detailed enough to check against, and a method can be started remotely in Test mode with its result read back |
| 1 | **Does MM4 open what we write?** Read `Reagent Drain.met` with `tools/met.py`, write it back under a new name, open it in MM4, save it there, and compare all three files | Native | **Done, 2026-12-29.** MM4 opens it, runs it, and its save changes nothing that matters, once `Method.settle()` has been called. [`lessons/02`](lessons/02-what-mm4-changes-on-save.md) |
| 2 | **One step from nothing.** A method of a single `Comment` with `OutputLog` set, built by `tools/met.py` with no source file | Native | **Done, 2026-12-29.** The comment is in the run log, and a method needs no worktable map at all. [`lessons/03`](lessons/03-a-method-from-nothing.md) |
| 3 | **One column, one transfer.** Aspirate from a reservoir and dispense into column 1 of a plate, one volume, channels A01-H01 enabled and the rest off | Native | **Done, 2026-12-29**, except check 5. One aspirate and one dispense, 100 uL, A01-H01 and no other channel. [`lessons/04`](lessons/04-one-column-one-transfer.md) |
| 4 | **Whole plate in a loop.** The same transfer across 12 columns, as one `Begin Loop` / `Loop Until` with the column number as a variable | Native | **Done, 2026-12-29**. 12 passes of one transfer block; dispense columns 0-11, aspirate held at 0. [`lessons/05`](lessons/05-twelve-columns-one-loop.md) |
| 5 | **Volumes from a worklist.** The same plate, but the per-channel volumes come from a `VI` worklist written by `local/mm4_helper` | Worklist | **Done, 2026-12-29**, bar check 5. The deck's normalization exercise: 96 wells, 45 distinct volumes, all matching the worklist. [`lessons/06`](lessons/06-worklist-volumes.md) |
| 6 | **Start-up input.** Sample count and volume asked once at the start, with limits, and used by the loop | Native | **Done, 2026-12-29**. 8/20/96 samples give 1/3/12 columns; 100 samples and 90 uL are both refused with nothing moved. [`lessons/07`](lessons/07-input-at-the-start.md) |
| 7 | **Reusable parts.** Tasks 4 and 5 become submethods called by `Run Sub`, each still runnable alone | Native | **Done, 2026-12-29**. The parent runs both children in order; each child alone reproduces task 4 and task 5 exactly. [`lessons/08`](lessons/08-submethods.md) |
| 8 | **A C# script step.** `Run Script` reads a small CSV and sets the variables the loop uses | Native | **Done, 2026-12-29**. A Run Script step clears the variables a run uses, proved by reading them back over the API. [`lessons/09`](lessons/09-a-script-step.md) |
| 9 | **Let us decide.** Written requests where the agent picks native, worklist or both, with the right answer agreed with Cyrus first | All | **Done, 2026-12-29**. Two of six picks were wrong and Cyrus corrected them; the result is a C#-built VI from a plate picker. [`lessons/10`](lessons/10-picking-the-output.md) |
| 10 | **The Protocol architecture.** Cyrus's own design: a step list of `<Reagent>, <Volume>, <Cycles>, <Sub>, <priority>`, four plates at a time from per-plate files, `s1+s2+s3+s4`, priority descending | Native and script | Deferred, deliberately. See below |
| 11 | **Slot-based parallelisation.** Four plates, each running its own protocol, walked step by step, with a vacuum per slot that must not hold up the others | Native and script | **Done, 2026-12-30.** 48/48 transfers in order, 19 tip loads, pump off with every slot Idle. [`lessons/12`](lessons/12-slots-that-do-not-overlap.md) |
| 12 | **Volumes that exceed one transfer.** A transfer larger than the tip can hold, split into passes, reusing tips where the source and destination are the same sample | Native and script | Cyrus, 2026-12-29. A task for every agent, not just this one. **Done, 2026-12-30**, build `9f071c68`: Success, 15/15 transfers in order, the even-split volumes exact, 4 tip loads against 15 transfers, and check 5 passed on MM4's own saved copy. [`lessons/13`](lessons/13-volumes-that-exceed-one-tip.md) |
| 13 | **Reading plates, overlapped with prep.** Move each slot's plate to a reader, read it, bring it back, and prep the next plate while the reader is busy | Native and script | Cyrus, 2026-12-31, relayed. A task for every agent; the EVO agent has it as its 13. **Done, 2026-12-31**, build `9e06d96c`: Success, both plates read in order, the 96 absorbances equal to Python's prediction, one plate in the reader at a time, the deck balanced by gripper coordinates, and the prep measured inside the read. Every check falsified, the overlap one by a `--serial` build that reports Success and fails only that check. [`lessons/15`](lessons/15-reading-plates-while-prepping.md) |

## Why task 0 is not a formality

On VENUS and EVOware, simulation is a documented offline mode. MM4's Test mode
is a button in the GUI, the TCP server is off by default, and the two community
clients disagree about whether a remote start runs for real. The whole ladder
rests on being able to run a method without an instrument and read back what it
did, so that question gets answered before anything else is written.

The instrument this workspace belongs to is not on this network -- the Warp3 axes
answer at 10.0.0.161-163 and the VVP96 at 10.0.0.178, and none of them is here --
so every run attempt will fail hardware initialization. Whether Test mode steps
past that is exactly the unknown.

There is now a lead. MM4 ships its own client, `MethodMgr4Client.dll`, whose
command list includes `GetExecuteMode` and `SetExecuteMode`, neither of which is
in the December 2022 document. The same DLL holds a demo form with a button per
command. So task 0 starts by reading that client rather than by guessing at the
wire protocol, and the remote key Cyrus supplied is only needed for five of the
commands -- start, stop, set variable, initialize hardware, connect hardware.

## Task 10 is deferred on purpose

Cyrus, 2026-12-29: *"each agent will probably handle this differently as quirks
of each software ... but we can worry about that once we're fully trained and
able to make complex methods."*

So the Protocol architecture is **not** a shared design to be settled now. Each
platform agent will express it in whatever its own software does well, and
MM4's answer will not be VENUS's. The order is: finish the ladder, be able to
build complex methods, then design it per platform.

What it is aiming at, in his words: a spec can be **turned over to an agent**,
and the agent may already have **templates for certain methods or steps where
we just update values** -- or the thing may already exist as a parameter the
editor handles natively. Efficiency work comes after correctness, and only
"within reason".

That last point is worth keeping in view while doing tasks 2-9: when a thing MM4
already does natively would serve, use it rather than generating around it.

## A thing to settle early

Whether practice happens in LO5042 or in a workspace made for it. LO5042 carries
a real machine's deck and one placeholder tip box; a practice workspace would be
simpler to reason about but needs labware definitions of its own, which is the
thing currently in short supply. Decide it as part of task 0.

## Task 13 — where does the priority loop go?

**Set by Cyrus, 2026-12-30**, deliberately after task 11 passes and the
aspirate/dispense steps are real: *"I left out handling reagent priority
where you'd need a min and a max and logical place to put that loop --
after you get passing results and add in the aspirate/dispense, try to
place that as a training check!"*

So this is a placement problem, not a parsing one. `protocol.py` already
has the bounds, the sweep and the blocks. The question is where the loop
belongs among `k`, `c` and `p`, and the answer has to follow from what
priority *means*: steps of the same priority may run together, steps of
different priorities never may.

**The quirk that makes it a real exercise.** MM4 cannot count down.
Cyrus: *"we can't step -1 even if it accepts it, so we can't go from max
to min; instead we calculate the range and have a separate counter know
when we're done"*. A `Loop Until` with `StepSize` -1 is accepted without
complaint and then not honoured -- the method loads, runs, and sweeps the
wrong way. `commands.loop_until` now refuses a non-positive step at build
time, and `protocol.priority_range` gives the count-up bound, with the
priority derived as `maxPrio - counter`.

**PASS, 29 Dec 2026**, run `m1c`: `result=Success`, 0 errors, and all
48 transfers in exactly the order `protocol.expected_transfers` gives.
Written up in REVIEW.md.

The answer, after Cyrus corrected the first one: **k is the parent**,
and the priority loop sits inside it and outside cycles. The slots are
parallelised by step, so the step loop has to be the thing that keeps
them in step; the first attempt put the sweep outermost and `k`
stopped meaning "which step are we on". `Cur_PriorityMask` starts at
the top and is decremented after the cycles loop, so the sweep
descends while the loop counter ascends.

Three things the exercise turned up that the brief did not name:

- **`<>` is accepted and silently false.** It is not an MM4 operator
  -- the real not-equal is `!=` -- and an unknown one never fires, so
  the method reports Success having done every slot's work at every
  priority.
- **`==` is numeric**, so the `Matches &` test for a slot that has run
  out of steps has to come before it.
- **Continue is a Label plus a Go To Label**, placed at the end of the
  loop body so that the decrement after the loop is still reached.


## Task 12 -- where it stands

**Passed on 2026-12-30**, build `9f071c68`, check 5 included.
[`lessons/13`](lessons/13-volumes-that-exceed-one-tip.md) has the run
and what it proves. To rebuild and re-check:

```
python examples/task11_driver.py --deck=deck-big.txt
powershell -File tools/mm4_remote_run.ps1 -Key <key> -Method "AGENT Task11 Driver.met" -WaitSeconds 180
python examples/task12_check.py --deck=deck-big.txt
```

**Still open:**

- **`TIP_CAPACITY = 1000`** is a placeholder. Cyrus, 2026-12-31: *"I
  think DD has a cap below 1250 even if the tip says it - not sure
  which, probably a function of airgaps. 1000 blanket is fine for now
  - can optimize it later"*. So the real figure is not 1250 either and
  is not yet known.
- **The fixtures** `BROKEN`, `MASK8`, `BIG1` and `BIG2` are still in
  the shipped library and should come out before it goes near an
  instrument.


## Task 13 -- reading plates, overlapped with prep

Cyrus, 2026-12-31, relayed: make UV read plates from the dilution setups, move
each plate to a reader, prep the next plate while it reads, return it to the
deck, and repeat. There is no reader on this workspace and no instrument at
all, so the read is mimicked: a timer of 1 to 5 minutes and simulated values
from 0.1 to 2.5 abs. Normalisation comes later.

### What it is really exercising

Not the reading. The reading is a wait. What is new is a **pipeline**: one
resource that only one plate can occupy, a queue of plates wanting it, and
useful work to be done on the deck while it is occupied. Everything before
this has been either lockstep across slots or strictly sequential.

The claim to prove is therefore a *temporal* one, which none of the earlier
checks have been: **the prep of plate N+1 happens while plate N is in the
reader**, not before it goes in and not after it comes out. A run where every
read is serialised would pass every check written so far and would be wrong.

### What stands in for what

| the real thing | here |
| --- | --- |
| a plate reader | a free deck location, `Loc_49`, that only one plate may occupy |
| the read | a concurrent submethod that waits, as the vacuum subs do |
| 1-5 minutes | per plate, deterministic, scaled down in simulation |
| 96 absorbances, 0.1-2.5 | generated in the script from a fixed seed, logged |
| the plate to read | each active slot's `Elution_0x`, which is what the dilution leaves behind |
| prepping a plate | a mix in the next slot's elution plate before it is read |

The reader is a *location*, not a device, so nothing pretends an instrument
answered. The values are generated and said to be generated, in the log line
that carries them.

### The checks, written before building

1. `methodcheck.py` passes and MM4 loads the method.
2. The run reaches `result=Success` with no failed steps.
3. Every active slot's plate goes to the reader and comes back to its own
   location -- not another slot's.
4. Only one plate is in the reader at a time.
5. **The prep of the next plate falls inside the read of the current one**,
   by the log's own timestamps.
6. The absorbances in the log are the 96 values the Python side predicts from
   the same seed, in range, and different per plate.
7. The deck ends as it started: every plate home, no tips held.
8. The check can fail -- shown by perturbing the expectation.


### Task 13 -- where it stands

**Passed.** The one thing outstanding is **check 5**, MM4's own save of
this method shape, which needs a trip to the GUI.

Three things the run taught, all in [`lessons/15`](lessons/15-reading-plates-while-prepping.md):

- **MM4 runs its open editor tab, and running a method opens one.** So
  the second run of a name runs the first run's copy. The build stamp
  caught it; four runs were wasted because the runner's output was
  tailed three lines at a time and the warning sat four lines up.
- **One error message, two causes.** `The source plate 'Loc_38' can not
  be located` is what MM4 says both for a missing `_sourceByLocation`
  and for a stale tab.
- **A concurrent submethod has no variables of its own.** The read sub
  set `Cur_ReadSlot` on entry, waited, and reported the value the
  driver had written meanwhile.

Two findings from the build:

- MM4 ships a **generic plate reader device**, `MMPlateReader.dll`,
  with a Tecan back end whose commands are OpenDoor, CloseDoor,
  RunProtocol, WaitReady, GetStatus, GetPreviousScans -- which is the
  shape the stand-in mimics. It yields no commands until a reader is
  added to the workspace, which is Cyrus's call.
- `Move Plate(Gripper)` moves the **top-most** plate at a location, so
  an elution plate under its column plate has to be de-stacked first.
  That is what the prep now does, during the previous plate's read.


### Keeping the workspace reviewable

`Methods/` is for one method per thing that exists. Every one-off --
a probe, or a method built under a new name to get past an open tab --
belongs under `Methods/Checkpoints/`. `tools/tidy_workspace.py` moves
them there; it reports by default, needs `--move`, and never deletes.

Archived on 2026-12-31: 180 files into
`Checkpoints/2026-12-31-training-variants/`, leaving 22 methods and 36
submethods.


## Task 14 -- pooling

Pool several source wells into one destination vessel. From Cyrus via
the Logistics agent: 200 uL from A1 and A7, 300 uL from B5 and C6,
100 uL from H2 and H4 of a 96-well 2.2 mL deep-well plate into one
well of a second deep-well plate, 1200 uL in all. Simulation only.

**Built, NOT yet run.** MM4 was closed when the build finished, so the
remote API refused the connection. Not done until it executes --
[`lessons/16`](lessons/16-pooling-many-wells-into-one.md).

The fact that shapes it: a 96-channel head puts channel (i, j) over
well (i, j), so **one destination well is reachable by exactly one
channel**. Six picks into one well is six serial pairs by channel A01.
Channels cooperate only where they can all reach the destination --
a trough, or several pools at once -- never within one pool.

`rowOffset` makes it possible, and it was hiding in plain sight: the
log has printed `column/row offset (c, r)` on every transfer since
task 4, and `MMHardware.dll` carries `rowOffset`/`rowOffsetVariable`
beside the `columnOffset` pair from lesson 05, plus `xOffset`/`yOffset`
in millimetres. Read evidence, not run evidence.

Outstanding: run `AGENT Probe Offset.met`, run `AGENT Task14 Pool.met`,
then check 5.
