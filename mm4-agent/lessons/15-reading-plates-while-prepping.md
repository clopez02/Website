# 15 -- Reading plates, overlapped with prep

Task 13, set by Cyrus on 2026-12-31 for every agent: make UV read plates
from the dilution setups, move each plate to a reader, prep the next
plate while it reads, return it to the deck, repeat. No reader exists,
so the read is a timer of 1 to 5 minutes and values from 0.1 to 2.5 abs.

**Status: built, checked structurally, and not yet run.** MM4 was closed
when the build finished and opening it needs somebody at the screen. The
run and the log checks are outstanding; everything written below that
describes a *run* is a prediction, and is marked as one.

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

## What is left

1. Run it. MM4 has to be open and nobody was there to open it.
2. Then the six log checks above, and a falsification of each.
3. Then check 5, MM4's own save, which still needs one trip to the GUI
   per method shape -- [`lessons/14`](14-what-runs-without-a-person.md).
