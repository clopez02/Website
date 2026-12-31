# 13 -- Volumes that exceed one tip

**Task 12.** A transfer larger than the tip can hold, split into passes,
reusing tips where the source and the destination are the same sample.

## What was expected, written before the run

The library gained two protocols whose volumes do not fit in a tip, at
`TIP_CAPACITY = 1000 uL`. They are deliberately out of phase with each
other:

| step | plate 1 (`BIG1`) | plate 2 (`BIG2`) |
| --- | --- | --- |
| 1 | `01` 2500 uL x2 -> **3 passes** 1000+1000+500 | `01` 700 uL x1 -> 1 pass |
| 2 | `02` 700 uL x1 -> 1 pass | `04` 1000 uL x2 -> **1 pass** (the boundary) |
| 3 | `03` 1800 uL x1 -> 2 passes 1000+800 | `03` 2500 uL x1 -> **3 passes** |

From that, `protocol.walk` gives the whole run:

* **15 transfers**, one per pass, in this order of volumes:
  `1000, 1000, 500, 700, 1000, 1000, 500, 700, 1000, 1000, 1000, 800,
  1000, 1000, 500`
* **4 tip loads**, against those 15 transfers. That ratio is the point:
  the passes of one step never change the tip source, and neither does
  a second slot running the same reagent at the same step.
* plates 3 and 4 never touched.

`examples/task12_check.py` compares a log against exactly that.

## The shape

The pass loop `s` is the innermost of five, inside the slot body `p`:

```
k    step of the protocol
  pm   priority, highest first
    c    cycle
      p    slot
           parse, three skip tests, load tips if the reagent changed
        s    pass          <-- new
             aspirate, dispense
           vacuum submethod for this slot
```

Two decisions worth stating, because the obvious alternatives are wrong:

**The bound is the slot's own pass count, not a maximum across slots.**
Cycles need `Cur_CyclesMax` because the slots are parallelised by step
and have to stay in step with each other. Passes do not: they happen
back to back, on one plate, with one set of tips, and nothing waits on
them. Bounding `s` by a cross-slot maximum would make a 1-pass slot sit
through two empty rounds for no reason.

**The tips are loaded outside it.** That is the reuse the task asks
for. Loading inside the pass loop would throw a set of tips away per
tipful, for a source and a destination that have not changed -- waste,
and a wasted contamination risk.

**The counter is reset by `Begin Loop` itself**, which writes `s = 0`
every time the slot body is entered. This is the EVO failure the task
exists to avoid -- a split-volume loop carrying a count left behind by
the plate before it, which stopped a run at 48 of 96 samples. The two
protocols are out of phase so that the log, not this paragraph, is what
shows it works.

## Two delimiters

The VIs became two-dimensional: one per slot *and* one per pass. MM4's
`List Parser` takes the delimiter as a parameter, so the value carries
both -- `+` between slots as everywhere else, `~` between the passes
inside a slot:

```
Cur_PassVols  =  1000~1000~500 + 700 + & + &
```

The driver parses the slot out with `+` into `Cur_PassVolList`, then the
pass out of that with `~`. `~` is the delimiter because a VI string is
digits, `;` and `,`, so it cannot contain one.

## How the volume is split

Full tips first, the remainder last: 2500 becomes 1000 + 1000 + 500.
That is the shape Cyrus described on EVO -- *"the span except on the
last pass where it is the partial span"* -- and it means every protocol
written before splitting existed is a single pass and behaves exactly as
it did. M1-M4 still come to 48 transfers and 19 tip loads.

**The open question** is what to do about a last pass too small to
pipette well. 1001 uL at a 1000 uL tip is a full tip and then 1 uL. An
even split (834, 833, 833) avoids it; it is not what Cyrus described,
so it is not what this does. The script logs a note when the last pass
is under a tenth of a tip rather than deciding for him.

## Three things found on the way

**`methodcheck.py` was running two of its checks never.** Its
`if __name__ == "__main__"` block sat in the middle of the file and
raised `SystemExit`, so `unbalanced` and `missing_submethods`, defined
below it, did not exist when it ran as a script. `check()` raised
`NameError`, and the CLI printed `could not check tips: name
'unbalanced' is not defined` -- which reads like one broken check and
was two that never happened. Imported, the same code worked, which is
why the tests did not see it. The block is now last in the file.

**It also flagged every pipetting step it has ever seen.** A VI held in
a variable is `inputDataType 2` with `inputDataName ",,;Name"` and has
no per-well parameters at all -- correctly. The checker reported "no
per-well blocks, MM4 will refuse to load the method" on every driver
that has run, so its exit code was always 1 and its output was trained
to be ignored.

**`runlog.parse` cannot see a concurrent run whole.** A submethod
started concurrently is logged as a top-level `Process`, not a
`SubProcess` -- the whole driver log contains no `SubProcess` line --
and its lines are interleaved with the parent's. `parse` has no way to
tell that from a new run, so a 48-transfer run comes back as dozens of
fragments of two pipetting lines each. Checked that way it
looks like a 1-transfer run with every count wrong and nothing saying
why. `runlog.whole_run` takes the span from the parent's `MethodStarted`
to the `N of M method(s)` line instead.

Proof that the checker is not vacuous, against the recorded task 11
run: with the right deck it passes; with `deck-partial.txt` it reports
`48 transfer(s), expected 21; first difference at 1`; with one volume
changed from 700 to 650 it reports `first difference at 0: got 700.0,
wanted 650.0`.

## PASS, 30 Dec 2026, build `9f071c68`

`result=Success`, **9 of 9 methods completed**, 0 failed steps, and
every expectation above met exactly:

* **30 visits = 15 transfers**, in the order `expected_transfers`
  gives;
* the aspirate volumes, in order:
  `1000, 1000, 500, 700, 1000, 1000, 500, 700, 1000, 1000, 1000, 800,
  1000, 1000, 500` -- the predicted sequence, character for character,
  including the 800 that is `1800 - 1000` and the three 1000s of
  `BIG2`'s step 3;
* **4 tip loads and 4 ejects** against 15 transfers, so the passes
  reused their tips and the head ended empty;
* plates 3 and 4 never touched.

The script's own plan line, before anything moved:

    AGENT_Protocol plan: plate 1 BIG1 = 1:01 2500uL in 3 passes
    (1000+1000+500) x2 Standard_Vac, 2:02 700uL x1 Standard_Vac, ...

And the out-of-phase step, which is the one that matters:

    AGENT_Protocol k=3 ... Cur_Passes = 2+3+&+&

Plate 1 did two passes and plate 2 did three, in the same round of the
slot loop, having been 3 and 1 at step 1. The counter is reset on
re-entry, which is what the two protocols were built to show.

The VI lengths are logged too -- 4171 characters at step 3, the longest
-- so a variable silently truncated would be visible rather than
showing up as a VI that parses and pipettes the wrong wells.

**The check is not vacuous.** Against this same log with `BIG1`'s first
volume changed from 2500 to 2400, it reports
`first difference at 2: got 500.0, wanted 400.0`.

### Check 5, done

MM4 saved the open driver itself, as `AGENT Task11 Driver resave.met`
-- it will not Save As over the method it has open, so the copy needs
another name. Run over the API: `result=Success`, and the checker
passes against it unchanged: the same 15 transfers, the same split
volumes, the same 4 tip loads.

`tools/saveparity.py` on the pair: **22 harmless differences, nothing
that matters.** All of them are MM4 dropping a `False` or a `0` we
wrote, or adding a default of its own. Nothing about the pass loop,
the two delimiters or the VI fed from a variable.
See [`lessons/14`](14-what-runs-without-a-person.md).

### How it was allowed to run

MM4 was at user level `User`, and a method whose `UserPermission` is
`False` -- which every method generated here inherits from the
worktable template it copies -- is refused with
`MethodPermissionLevelNotUser`, with nothing written to the log at all.
Cyrus approved setting `UserPermission = True` on the methods this
generator writes: the driver and its vacuum submethods, and nothing
else.
