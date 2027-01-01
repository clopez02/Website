# 15 -- Reading plates, overlapped with prep

Task 13, set by Cyrus on 2026-12-31 for every agent: make UV read plates
from the dilution setups, move each plate to a reader, prep the next
plate while it reads, return it to the deck, repeat. No reader exists,
so the read is a timer of 1 to 5 minutes and values from 0.1 to 2.5 abs.

**PASSED on 2026-12-31**, build `9e06d96c`: `result=Success`, 11 of 11
methods completed, both plates read in slot order, the 96 absorbances
equal to what Python predicted from the same seed, one plate in the
reader at a time, the deck balanced by gripper coordinates, and the
prep of plate 2 measured *inside* the read of plate 1.

## The reader MM4 already has

Before mimicking one, look for one. MM4 ships
`Libraries/Devices/MMPlateReader.dll`, a generic plate reader device
whose implemented back end is Tecan, and its component exposes:

    OpenDoor   CloseDoor   RunProtocol   WaitReady
    GetStatus  GetPreviousScans  GetAvailableProtocols

Which is the shape this task mimics almost exactly: a door, a protocol
that takes a while, and a readiness gate. There are absorbance readers
beside it -- `ByonoyAbsorbance96`, `BioTek.Readers` with `Gen5.exe`,
`AccurisMR9600`, `MSDPlateReader`, `Lunatic`, `Stunner`, `DropQuant`,
`NexcelomMatrix` -- and Hamilton's SiLA consumer and provider
assemblies, so a SiLA reader is reachable too without going to GitHub
for a driver.

**None of them produces a single command until a reader device is added
to the workspace.** MM4 names a command after the component that owns it
-- `Move Plate(Gripper)`, `Aspirate(VVP96)` -- and a search of every
shipped assembly finds no `(PlateReader)` command string, because the
list is built from the devices a workspace actually has. Adding one is a
workspace configuration change and an instrument connection, which is
Cyrus's call and not something to do unattended.

So the stand-in stands, and it was worth the look: the mimic is now
shaped like the real driver rather than like a guess, and swapping it
for `RunProtocol` later is a change to one submethod.

## What stands in for what

| the real thing | here |
| --- | --- |
| the reader | `Loc_49`, a free deck location one plate may occupy |
| its door and protocol | a concurrent submethod: Active, wait, report, Idle |
| 1-5 minutes | per plate, from the slot's seed, scaled 0.12 in simulation |
| 96 absorbances | generated from the same seed, and logged as `GENERATED` |
| the plate | each live slot's `Elution_0x` |

Nothing pretends an instrument answered. The reader is a location, which
really does hold one plate; the only fiction is the numbers, and the log
line that carries them has the word GENERATED in it so that neither a
person skimming nor a later agent parsing can take them for a
measurement.

## The pipeline

    wait for the reader                  (one plate at a time)
    put the last plate back together     (elution home, column on top)
    put this one in
    start its read, concurrently         <- does not block
    de-stack and mix the NEXT plate      <- happens while the read runs
    round again

The de-stack is the discovery that shaped the whole phase.

## Move Plate moves the top-most plate

MM4's own description: *"Move the top-most plate at location [Location]
to the top-most plate at location [Destination]."* The elution plate sits
**under** its RPC column plate, so it is not reachable until the column
plate is lifted off. `_plateNumber` is 1 in all 28 examples in this
workspace and does not appear to select within a stack.

This looked like an obstacle and is the opposite. Lifting the column
plate off is what a person does before reading an eluate, so doing it
during the *previous* plate's read turns the prep from a made-up filler
into the actual work the reader would otherwise wait for. The prep is
now: de-stack the next plate, then mix its eluate -- and the mix is only
possible *because* the column plate came off, so the two are a sequence
and not two unrelated things put in a loop.

Each slot parks its column plate at its own location, `Loc_50` to
`Loc_53`. A single shared park would be a second contended resource, and
a pipeline that blocks on the wrong resource is the failure this task
exists to avoid.

## Two things the gripper must not be allowed to do

Both are enforced by where the read phase sits, and both have tests:

- **Move a plate with tips on the head.** The read phase comes after the
  protocol phase's eject, not before it.
- **Lift a plate off an open vacuum station.** It comes after the pump
  goes off and every slot reports Idle.

## The claim that needs a different kind of check

Every check written in this repository so far is an *ordering* check:
this happened, then that, in this sequence. A run that read each plate
and then prepped the next would pass all of them and would be the exact
thing this task exists to rule out.

So `runlog.timeline(run, pattern)` returns `(time, line)` pairs, and
`examples/task13_check.py` asserts that each prep's timestamp falls
**between** the moment its plate went into the reader and the moment
that read reported. That is a temporal claim, and it is the only one
here that distinguishes a pipeline from a queue.

The other checks in that file:

- every live slot read once, in order;
- the 96 values equal to what Python predicts from the same seed;
- one plate in the reader at a time;
- **the deck ends as it started, by coordinate** -- MM4's gripper lines
  carry millimetres and never say `Loc_49`, so the multiset of source
  coordinates has to equal the multiset of destinations. That comes from
  the worktable rather than from the comments the method writes about
  itself, so a plate returned to the wrong slot shows up even if every
  comment claims otherwise.

## Two checks that no longer need MM4 at all

This is the part that matters beyond task 13, and it is the direct
answer to *"we need to make sure we can get to a solution or set of
questions without user intervention"*.

**The script compiles here.** `tools/scriptcheck.py`. MM4 compiles a
workspace script with the framework's `csc` against two assemblies that
ship with the application, so the same compile runs without MM4, without
the workspace and without a GUI. Until now a C# typo surfaced only when
a running method reached its first `Run Script` -- after the method had
started and done real work. The generator now refuses to deploy a script
that would not have compiled, and the check names file, line and column.

**The script's own arithmetic can be called here.**
`tools/csharp_oracle.py` compiles the script, then calls its private
methods by reflection from a small probe and compares the answers with
Python's. Not a re-implementation and not constants scraped out of the
source: the actual `Absorbances`, `ReadSeconds` and `Split`, invoked.
The absorbances, the durations and every volume split agree exactly.

A reflection probe is the right tool rather than a trick. The
alternative is a second copy of the arithmetic written to be testable,
and a second copy is the thing that drifts. Until now the only proof the
two languages agreed was a run.

## The run

    +58.9s  plate 1 into the reader
    +60.5s  prep of plate 2 starts      <- inside
    +62.9s  the prep's tips come off    <- inside
    +80.4s  read 1 reports              (19.4s, the predicted duration)
    +81.9s  plate 2 into the reader
    +109.2s read 2 reports

`task13_check.py` returns `ok`.

## Every check falsified

A check nobody has seen fail is not a check.

| broken how | what it said |
| --- | --- |
| one well's expected value moved by 0.001 | `slot 0 well 8: read 0.822, expected 0.823` |
| one move to the reader deleted from the log | `the deck did not end as it started: 2 location(s) left empty` |
| checked against the wrong deck | `read slots [0, 1], expected [0, 1, 2, 3]` |
| **built with `--serial`** | `prep 1 did not happen during read 1` |

The last one is the one that matters. The serial build **reports
`result=Success`** -- it is a perfectly valid method that reads both
plates and puts the deck back -- and every other check passes on it.
Only the timestamps tell a pipeline from a queue.

## What is left

Check 5, MM4's own save of this method shape, which still needs one
trip to the GUI -- [`lessons/14`](14-what-runs-without-a-person.md).


## Three things the run taught that the build could not

### MM4 runs the tab, and running a method opens a tab

The first four runs failed at the same step with the same message while
every ingredient passed in isolation. The cause was not in the method:
**MM4 runs the copy in its open editor tab, not the file on disk**, and
*running* a method is itself enough to open that tab. So the second run
of a name runs the first run's copy, and a fix written to disk between
them never executes.

The build stamp caught it and printed the diagnosis in the runner's
output --

    STALE TAB. The method on disk is build 6cb7bc1e; the run was
    build 9d041def.

-- and four runs were spent anyway, because the output was tailed three
lines at a time and the stamp line sat four lines up. **Read the whole
of a runner's output.** A guard that reports into a stream nobody reads
is not a guard.

The practical rule until a tab can be closed without the GUI: a fresh
name per run, or close the tab. This is also, at last, what Cyrus meant
on 2026-12-30 by *"after we are creating a method, we should be safe to
save and close it before generating the next one"*.

**The runner now refuses instead of reporting.** It reads the `.stamp`
before starting, watches the log from the moment the method begins,
and stops the method the first time it sees a build that is not the
one on disk -- three seconds in, before the deck is touched:

    STALE TAB - STOPPING. The method on disk is build d727d3f5;
    the method that started is build 9e06d96c.
    StopMethod: ApplicationError
    CloseActiveProcessPausedForm: OK
    state now: NoActiveMethod

`StopMethod` answering `ApplicationError` is not a failure to stop --
it says that when the method is between steps -- so the abort reports
the *state*, retries, and says plainly if something is still running.

And stopping has a cost of its own, which the first attempt found the
hard way: **a run stopped part-way leaves tips on the head**, MM4
remembers across runs, and the next run dies at its first `Load Tips`
with *"can not have an existing tip type"* -- an error that names
nothing to do with the run that caused it. `examples/tidy.py` builds
`AGENT Tidy.met`, which ejects and turns the pump off, and the abort
message names it. Cyrus's rule that every method ends initialised has
a corollary: a method that is *stopped* has no end, so the tidy is a
method of its own.

### One error message, two causes

`The source plate 'Loc_38' can not be located on the Worktable 'Left'`
is what MM4 says both when `_sourceByLocation` is missing -- so a
location name is looked up as a plate -- and when the tab it is running
predates the fix. The first was real and was fixed; the stale tab then
produced the identical message, which read as the fix not working.

`_sourceByLocation` really is required, confirmed afterwards by a probe
that removes only that flag and fails in exactly the same words. The
workspace's own `Move Plate` example omits it, because that example
names its source by *plate*. **The parameters a working example leaves
out are as much a part of what it does as the ones it sets.**

### A concurrent submethod shares the caller's variables

The first clean run passed every check but one: both reads reported
slot 1. The read sub set `Cur_ReadSlot` on entry and then waited ~20 s,
during which the driver -- still running, which is the point -- parsed
the next queue entry into the same variable. The sub then reported the
driver's value, not its own.

Two fixes, both applied: the sub writes the variable **immediately
before** the step that reads it, and the driver uses a name of its own
(`Cur_ReadQueueSlot`) so there is nothing shared to race over. The
second is the one that lasts; the first is what makes the ordering
obvious to whoever reads the sub next.

Worth saying plainly because it will happen again: **in MM4 a
submethod has no variables of its own.** Concurrency does not give it a
scope. Any variable a concurrent sub writes can be overwritten by its
caller between the write and the read.
