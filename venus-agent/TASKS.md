# Practice tasks

Thirteen tasks and a practice worktable take the agent from one channel to a
library of callable modules and a workcell method driven by a file. Status:
**approved in outline** (Cyrus, 2026-12-28). Reviewed twice; his comments on
reach, loops, menus, serial dilution and module chaining are folded in.

Full write-up, including what the simulation cannot prove:
https://claude.ai/artifact/2FmbC9eFSgQ1nR1KCuyzjn

## Checks that apply to every task

1. The expected labware, wells, channels, volumes and tips are written down
   before the run.
2. The method emits a `Trace` line before and after each step, naming what that
   step is about to do, so the check is a comparison and not a reading.
3. VENUS analyzes the method without errors and the simulation finishes.
4. A script compares the trace with the expected results. The agent does not
   judge its own trace by eye.
5. A copy with one wrong volume must fail that comparison.
6. From task 2 on, the method opens and saves in the Method Editor, runs from
   Run Control, and still passes afterwards.
7. From task 4 on, repeated aspirate and dispense blocks where a loop would do
   are a failure, not a style note.

Each task leaves a passing example in `examples/` and a note in `lessons/`,
including when it failed. After three failed attempts at the same problem, the
agent stops and reports.

## Three ways out, all of which the agent has to be good at (Cyrus, 2026-12-28)

The website will let the user choose how a method comes out, so the agent is trained on all
three rather than one:

| Output | What it is | Where the ladder covers it |
| --- | --- | --- |
| **Editor-native** | A method that opens in the Method Editor as a step list, which a scientist can read and an operator can run and extend | task 1, then converting tasks 2-6 |
| **API / `.hsl`** | Generated, signed code driven through the WebAPI or Run Control; what tasks 2-6 produce today | done, and the base the other two build on |
| **Worklists** | A method that stays fixed while a file carries the volumes and wells | task 7, then task 8's dilutions |

There is a fourth choice, and it is the default: **let us decide.** The user says what the
method has to do and the agent picks the form. That makes the choice itself something the
agent has to be good at, so each task records which form it chose and why, and the rule
below gets corrected as the tasks disagree with it.

First draft of the rule, *untested*:

- The volumes or wells change run to run, or come from an instrument, a LIMS or a file →
  **worklist**.
- A scientist will read, change or extend the method, or an operator runs it off a shortcut
  → **editor-native**.
- It is driven by something else - a scheduler, a workcell, another method, or the website
  itself - or it is a one-off → **API / `.hsl`**.
- Two of these are true at once → editor-native method, worklist for the data. Editor-native
  is the most work to produce and the easiest to hand over, so it wins ties that involve a
  person.

They are not alternatives to pick between, they are deliverables for the same method, and a
task is only finished when it is clear which one it produced and whether the rule chose it.

## Who the methods are for (Cyrus, 2026-12-28)

Most tasks will end up as `.hsl` methods, and that is fine. But **editor-native methods are
what scientists can read and operators can run**, and the point of them is that an end user
can modify and extend a method themselves later, without being able to read code. So the
editor-native question is not cosmetic: it is the difference between a method the agent owns
and a method the lab owns.

That makes task 1 the task that decides how a finished method is handed over, and it should
be done before anything is handed to an end user, even though the ladder can keep climbing
in HSL in the meantime.

## Where the ladder stands (2026-12-28)

| Task | State | Evidence |
| --- | --- | --- |
| 0 Practice worktable | **passed**, except the iSWAP reach column | `examples/00-practice-deck/`, `lessons/00-practice-deck.md` |
| 1 Native file test | **passed**: the agent can write editor-native methods | `examples/01-editor-native/`, `lessons/01-editor-native.md` |
| 2 One channel, one well | **passed**, as HSL and editor-native | `examples/02-one-channel/`, `lessons/02-06-editor-native.md` |
| 3 One column, 8 channels | **passed**, 16 tip positions, editor-native too | `examples/03-one-column/` |
| 4 Loop instead of blocks | **passed**, 5 step calls against 49, editor-native too | `examples/04-loop/` |
| 5 Whole plate from a count | **passed** at 8, 20 and 96, editor-native too | `examples/05-plate/` |
| 6 Start-up menus | **passed**, as HSL and editor-native: typing 15 in the dialog pipettes 15.0 uL | `examples/06-menus/` |
| 7 Volumes from a worklist | **passed**, editor-native: 4 rows in, 3 transfers out, 4 bad files refused before Initialize | `lessons/07-worklists.md`, `worklists/` |
| 8 Serial dilution from a factor | **passed**, editor-native: 7 factors run, 1 to 3 stages, 200000 refused before Initialize | `lessons/08-dilution.md`, `tools/t08_check.py` |
| 9 384 head and iSWAP | **passed**, editor-native: 120 uL split into three strokes, pick and place match, an out-of-reach site refused | `lessons/09-head384-iswap.md`, `tools/t09_check.py` |
| 10 Error handling | **part done**: all three failures forced and run, and an aborted run now ejects its tips; the planned recovery is waiting on a decision | `lessons/10-errors.md` |
| 11 Submethods with parameters | **passed**: task 8's maths in one call, identical transfers on all 7 factors, 14 steps shorter | `lessons/11-submethods.md`, `tools/t11_check.py` |
| 12 A library of modules | **passed**: five modules, both shapes, run in sequence through files, and a second method calling two of them unchanged | `lessons/12-modules.md` |
| 13 Workcell method from a file | **passed**: three parameter sets, three traces matching what was written before the runs, no dialog, and a bad file refused | `lessons/13-workcell-file.md` |
| 14 Big volumes and keeping the tip | **passed**: 8 rows became 11 transfers on 4 tips, every split adding back to its row | `lessons/14-big-volumes-and-tips.md` |

Task 1 asked which of four native-file edits survive, because that decided how tasks 2 to
13 would be built. The answer is the first route: **the agent writes complete native
methods.** Changing a volume, adding an instrument step, and adding a variable, a loop and
sequence steps all held, the editor drew them properly, and saving from the editor wrote
the hand-written code back unchanged. A method is three files that have to agree: the
`.hsl` holds the code and the step order, the `.stp` the instrument steps' parameters, the
`.med` the picture and the general steps' parameters. The agent writes the `.hsl` itself
and clones step sections for the binaries, because every parameter name in them is a
number like `-534183924`. See `lessons/01-editor-native.md`.

The dialog step is covered too. Hamilton ships a working one in
`Bin\WebAPI\Samples\...\methods\dialog-test-method`, and a second Custom Dialog step was
added to it by hand. That example also showed that a `.med` and a `.stp` can be written as
**plain text** rather than patched as binary, which is how the agent should write them from
now on.

Tasks 2 to 7 exist in the editor form as well as the API form. Task 7 is the first that
is editor-native only, because a worklist is itself one of the shapes a method is handed
over in: the method is fixed and the file carries the work.

Still open from task 0: the iSWAP part of the reach map. No task so far has moved a plate,
so there was nothing to probe it with; it belongs with task 9.

## The ladder

| # | Task | Status |
| --- | --- | --- |
| 0 | Practice worktable, plus a reach map of the deck | passed, bar the iSWAP reach column |
| 1 | Native file test: how much can be written outside the Method Editor | passed |
| 2 | One channel, one well: 50 uL A1 to A1 | passed |
| 3 | One column, 8 channels, a volume each, then fresh tips | passed |
| 4 | One loop instead of repeated aspirate-dispense blocks | passed |
| 5 | Whole plate from a sample count | passed |
| 6 | Start-up menus: plates, samples, volumes, mix | passed |
| 7 | Volumes from a worklist CSV, bad files rejected | passed, editor-native |
| 8 | Serial dilution from a factor, split to hold the minimum volume | passed, editor-native |
| 9 | 384 head and iSWAP as native steps | passed, editor-native |
| 10 | Error handling: missing tips, unreachable plate, operator abort | part done: the three failures run; recovery open |
| 11 | Submethods that take parameters | passed, editor-native |
| 12 | A library of callable modules, chained end to end | passed, as a library and as independent methods |
| 13 | Workcell method, parameters from a file or the workcell database | passed from a file; the database not touched |
| 14 | Volumes bigger than one transfer, and keeping the tip when the wells repeat | passed, editor-native |

### 0. Practice worktable

A layout of its own, so nothing touches `DNA_Formulation_Workcell`: a 1000 uL
tip carrier, two 96-well plates, a reagent trough, waste. Built by a script in
the pattern of `Build-DeckLayout.ps1`.

Which channel can serve which well depends on where the plate sits. On a
5-position carrier, channels 7 and 8 may not reach row A of a rear plate, and
channels 1 and 2 may not reach row H of a front one. So the deck puts one plate
at a rear site and one at a front site on purpose, and the agent drives each
extreme channel to A1 and H1 of both. Whatever the simulator refuses goes into
`reach-map.csv` here: per carrier site, which channels reach row A and row H,
and whether the iSWAP reaches it. Later tasks read that map before picking a
site.

**Passes when** the layout opens in the editor without errors, Initialize runs,
every sequence resolves to real labware, and the reach map is saved.

### 1. Native file test

Decides how tasks 2 to 13 are built. On copies, in this order: change one
volume; add one instrument step; add a loop, a variable and a dialog; then save
in the Method Editor and re-check.
**Passes when** each of the four has a yes or no with the evidence saved.

| Result | Route |
| --- | --- |
| All four pass | The agent writes complete native methods |
| Only value changes pass | A skeleton is built once in the editor; the agent fills in parameters |
| Steps or loops do not survive | A short native method holds the dialog and calls an HSL helper library |

### 2. One channel, one well

Tip Pick Up, Aspirate, Dispense, Tip Eject with the 1000 uL channels.
**Passes when** only channel 1 moves, both wells and volumes match, and the tip
ends in the waste. This task also shows how much a per-channel trace line
reports, which the rest of the checking depends on.

### 3. One column, 8 channels

A different volume per channel, then a second transfer with fresh tips.
**Passes when** all 8 channel, well and volume sets match and 16 different tip
positions are used.

### 4. One loop instead of repeated blocks

Build the same 12 transfers twice: once unrolled, once as a single Loop step
over a sequence, with the loop counter driving the volume and the labware
position.
**Passes when** the looped method's trace matches the unrolled one line for
line, from roughly a tenth of the steps. From here on, writing a block per
transfer counts as a failure.

### 5. Whole plate from a sample count

A loop over a sequence, with sequence counting and end-of-sequence handling.
**Passes when** counts of 8, 20 and 96 each hit exactly the right wells; the
run of 20 ends with 4 channels; tips used equals the count.

### 6. Start-up menus

Number of plates, sample count, volumes and a mix option, chosen at the start
through an Input Dialog or a Custom Dialog, with defaults and limits.
**Passes when** valid entries appear in the trace and drive the run, and
out-of-range entries or Cancel stop it before any movement. This task also
settles whether a dialog can be answered through the API or needs the PC.

### 7. Volumes from a worklist

Read a CSV, skip zero volumes, use the right channels.
**Passes when** every row reconciles to one transfer, and files with a bad
well, a duplicate or a missing column are rejected before Initialize.

### 8. Serial dilution from a factor

UV plate prep. The operator picks a dilution factor; the method works out how
many stages that needs so no transfer falls below the floor.

Two method variables set the threshold: `totalVolUV` (200 uL) and
`minTransferVol` (2 uL). A single step therefore tops out at a factor of
`totalVolUV / minTransferVol` = 100, because a factor of 200 would ask for a
1 uL transfer. Above that the method splits the work into stages of its own
choosing, up to three. Change either variable and the threshold moves on its
own; neither is written into a step.

**Passes when**, for a table of factors (10, 100, 101, 200, 1000, 50000 and one
that is out of range):

- the stage factors multiply back to the requested factor,
- every transfer in the trace is at or above `minTransferVol`,
- the number of stages matches the expected one, and no run uses more than
  three,
- the out-of-range factor is refused before Initialize, with a message naming
  the limit.

### 9. 384 head and iSWAP

Repeat the workcell's movements as native steps instead of generated ones.
**Passes when** pick and place positions match, volumes over 50 uL are split,
and a move to an out-of-reach site is refused before the run.

### 10. Error handling

Force a missing tip rack, an unreachable plate position and an operator abort.
**Passes when** each error appears in the trace, the planned recovery runs, and
the method ends with no tips on and a clear message.

### 11. Submethods that take parameters

The mechanics of reuse: pass labware, volumes and counts into a submethod, get
results back, and keep local variables out of the global namespace.
**Passes when** tasks 5 to 8 give the same transfers as before and the main
method reads as a short list of named calls.

### 12. A library of callable modules

The modules a real workflow is built from, each able to stand alone and be
called by another method:

1. prepare a UV plate,
2. read the plate,
3. work out normalization volumes of buffer and sample,
4. normalize the plate,
5. UV on the daughter plate to confirm the concentration.

Stages 2 and 5 are off-deck, so they are recorded as markers and their readings
come from a file. What one module hands the next goes through a file with a
named format, not through globals.

**Passes when** each module runs on its own with made-up inputs, the five run
in sequence with each one's output feeding the next, and a second method calls
two of them unchanged.

### 13. Workcell method, driven by a file

The real workflow on the workcell deck. Parameters come from a file or the
workcell database (`wc` schema on `localhost\HAMILTON`), not from an operator
menu. Abstracting them into menus is a later job, if it is wanted at all.
**Passes when** three parameter sets, each read from a file, give three runs
whose traces match their expected results, with no dialog in the way.

### 14. Volumes bigger than one transfer, and keeping the tip

Asked for by Cyrus on 2026-12-29, for every platform, not only VENUS.

A row may ask for more than a tip can hold, and the method has to break it
into as many aspirate-dispense cycles as it takes rather than refuse it or
silently pipette the tip's capacity. The other half is the opposite saving:
when consecutive transfers share the same source and the same destination,
or the same source on its own, the tip does not need changing, and a method
that ejects and picks up again burns a rack for nothing.

Both decisions belong to the method, not to whoever writes the worklist.

**Passes when**, for a worklist that mixes ordinary rows with oversized ones:

- a volume above the tip's working capacity comes out as several transfers
  whose volumes add back to the row's figure, none of them above capacity
  and none below `minTransferVol`,
- the split is visible in the trace as repeated aspirate-dispense pairs on
  the same pair of wells,
- consecutive rows that share a source and a destination keep one tip, and
  the tip count in the trace matches what the rule predicts,
- a row that changes either well takes a fresh tip, and the carry-over rule
  is written down where an operator can read it.

### 15. A run of plates, with the arm never waiting on the reader

Asked for by Cyrus on 2026-12-31, for every platform, not only VENUS.

Make the UV plates from the dilution set-ups, carry each one to the reader,
prepare the next while that one reads, bring it back, and repeat. There is
no plate reader on this machine, so the read is a timer of one to five
minutes and the absorbances are made up, between 0.1 and 2.5. Normalization
is not part of this task; task 12 already has it.

The task is about overlap. A method that reads and then prepares leaves the
arm standing for minutes a plate, and a scheduler cannot fix a method that
is written to wait.

**Passes when**, for three plates:

- each plate is filled, carried to the reader, read and carried back to its
  own site, in that order,
- the next plate is filled *during* the previous plate's read, for every
  read but the last,
- the only waiting left is whatever is still on the clock when the
  pipetting is done,
- each plate gets a readings file whose values all fall between 0.1 and 2.5,
  and whose made-up origin is written down,
- the evidence for the overlap comes from the run itself, not from reading
  the method.

### 16. Pooling: many wells into one vessel

Asked for by Cyrus on 2026-12-31, for every platform, not only VENUS.

Picks from several source wells go into a single destination vessel instead
of each keeping its own well. The Logistics agent's case: 200 uL from A1 and
A7, 300 uL from B5 and C6, 100 uL from H2 and H4 of a 96-well 2.2 mL
deep-well plate, into one well of a new deep-well plate, 1,200 uL in all.

Pooling is not a transfer with a constant target. The single vessel is what
makes it its own task: it fills as the run goes on, it has a capacity that
the picks can exceed, and only one channel can reach it.

**Passes when**:

- every source well gets its own tip, and no tip visits two source wells,
- the picks are summed and checked against the vessel's working volume
  before the instrument is initialized, so a pool that would overflow costs
  a message rather than a spill,
- the dispense never touches what is already in the pool,
- a pick larger than the tip is split into equal cycles that add back to the
  pick, shown by running the same method with a smaller tip,
- the pool is mixed at the end with a volume below what the pool holds,
- the method says in writing why the channels work one at a time, and the
  run's own evidence - trace and log file - shows the total that arrived.
