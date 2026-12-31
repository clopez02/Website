# Task 15: a run of UV plates, with the arm never waiting

Cyrus asked for this one on 2026-12-31, for every platform at once: make the
UV plates from the dilution set-ups, carry each to the reader, prepare the
next while that one reads, bring it back, and go round again. There is no
reader on this machine, so the read is a timer of one to five minutes and
the absorbances are made up, between 0.1 and 2.5. Normalization is task 12's
job and stays there.

`T15_UVReads` does three plates on the workcell layout.

## The pipeline

The naive order is fill, read, fill, read. The arm then stands still for the
whole of every read, which on a real reader is minutes per plate. The order
this method uses is:

    fill 1
    carry 1 to the reader, start the clock
    fill 2                      <- this happens during plate 1's read
    wait out what is left of plate 1
    write plate 1's readings, carry it home
    carry 2 to the reader, start the clock
    fill 3                      <- during plate 2's read
    ...

Only the last read has nothing to overlap with, because there is no fourth
plate to prepare. That is the shape to reach for whenever a device holds a
plate for a while: start the device, do the next piece of work, and wait
only for what is left.

## The timer

`timer` is a type, not a library call:

    timer tmrRead;
    tmrRead.SetTimer(seconds, hslTrue);   // starts it, returns at once
    tmrRead.WaitTimer(0, 0);              // blocks until it has run out

`SetTimer` does not wait, which is the whole trick. `HSLTimLib` wraps
`WaitTimer` as `TimWaitTimer`, but the object's own methods are enough and
need no include. Both calls live in submethods, so the method reads as
*StartRead* and *WaitRead*.

## Proving it, since the trace does not

General steps - assignments, submethod calls, file writes - leave no line in
the trace. There is no trace evidence of a timer at all, so the first
checker found no overlap in a run that had plenty.

The method keeps its own clock instead. Every fill and every read writes a
line into `modules/timeline.csv` with `GetTime("%H:%M:%S")`, and the checker
reads that file: for each read it works out how much of it had a fill
running inside it, and fails if the first two reads did not.

The lesson is general. **When the evidence for what a method did is not in
the trace, have the method write it down.** A file the method fills as it
goes is as good as a trace line, and often better, because it can say what
the step meant rather than what the device did.

## Two things the deck insisted on

* **A 384 pick-up empties a whole rack.** One pick-up per plate means one
  rack per plate: `Tips384_1`, `Tips384_2`, `Tips384_3`. With a single rack
  the third pick-up stops with *no more positions available*.
* **An iSWAP transport names both ends.** The step VENUS wrote carries
  `UV_OD_01` to `OD_Active`; swapping only the target leaves the arm
  reaching for a plate that is no longer at `UV_OD_01`. Carrying a plate
  home swaps the two, and because `step_demo` makes its replacements one
  after another, the swap has to go through a placeholder name.

## What the run showed

Three plates, at a real 120 second read (`runs/T15_UVReads_120s.json`), and
again at 20 seconds for a quick check:

    read 1: 120 s, the arm filled plate 2 inside it
    read 2: 120 s, the arm filled plate 3 inside it
    read 3: 120 s, nothing left to prepare

Worth being honest about the figures: in simulation a 384 fill takes about
four seconds, so most of each read is still waiting. On the instrument that
fill is minutes, and that is where the overlap pays. What the run proves is
the shape - the arm does work inside the read instead of standing still -
not a saving of any particular size.

1152 readings written, all inside 0.1 to 2.5 and all matching the formula
the checker works out for itself. The absorbances are invented and the file
says so; nothing here is a measurement.
