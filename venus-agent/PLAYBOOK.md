# Playbook

Each fact says how it is known. Add one only with its evidence, and correct it
here when a task proves it wrong.

- **Ran**: seen in a VENUS simulation on this PC.
- **Read**: seen in files, settings or Hamilton's API documentation; not run.
- **Untested**: a reasonable guess that a task has to settle.

## Rules

1. Simulation only. Check that VENUS reports simulation before every run.
2. Never edit Hamilton's files or existing methods. Work on copies in the
   agent's own method folder.
3. Write the expected results before the run, and let a script compare them.
4. Say what was not checked. A clean trace does not prove pipetting accuracy.
5. Do not invent labware, liquid classes or step settings. Take them from the
   installed files or from an example that passed.
6. Repeated work goes in a loop. A block per transfer is a failure from task 4
   on, not a style note.
7. Every step gets a `Trace` line before and after it, naming what it is about
   to do, so checking is a comparison rather than a reading.
8. Thresholds live in variables, not in steps. A minimum transfer volume or a
   plate volume written into a step is a failure.

## Method files

- A native method is a set of files with one name: `.med` (what the Method
  Editor opens), `.hsl` (generated code), `.stp` (step settings), `.sub`
  (submethods), `.res` and `.lay` (deck). *Read.*
- Each step has an ID. It appears in the `.med`, in an `.hsl` comment marker
  (`// {{ 4 1 0 "<id>" "<step type>"`) and, for instrument steps, as the key of
  its settings in the `.stp`. In `Demo_Movements` the `.med` and `.hsl` lists
  match, 7 of 7. *Read.*
- The `.med` also holds a flowchart block. It is the same size in the empty
  `WorkCell` method and in `Demo_Movements` (7,707 bytes, 23 differ), so it does
  not seem to list steps. *Read.*
- An added step surviving an editor save: *Untested, task 1.*
- An `.hsl` + `.stp` pair with no `.med` runs from the API. *Ran.* That is how
  the current helper works, and those methods are not native.
- VENUS rejects a file whose checksum footer is wrong. The rule is CRC-32 up to
  and including `checksum=`; PyBridge's `hsl_sign.py` implements it. *Ran.*

## Decks

- **This PC's instrument is a VANTAGE**, not a classic STAR: deck `ML_STAR2.dck`,
  53 tracks, sites `<span>T-<track>`, X = 32.5 + 22.5 x (track - 1). The deck
  file is binary; `tools/hxcfg.py` reads it. *Ran.*
- Pipetting Arm 1 (the 8 x 1000 uL channels) travels X 225.2 to 1759.9 here, so
  a carrier below about track 10 is out of its reach even though the CO-RE 384
  head reaches it. *Ran.*
- **Every layout needs the CO-RE 384 head's default waste**, whether or not the
  method uses the head, or analyze refuses the method. Copy Hamilton's Vantage
  universal waste block whole out of `Methods\VM\Maintenance_VOV.lay`; a STAR
  waste block fails Tip Eject with a missing `VStar1000ulXShiftDistance`. *Ran.*
- A layout can be written by a script. `DNA_Formulation_Workcell.lay` comes from
  `Build-DeckLayout.ps1` and methods have run on it. *Ran.* This corrects the
  earlier note that layouts always need the editor.
- The iSWAP cannot reach plates at deck Y of about 115 mm or less, which is
  site 5 of the 5-position plate carriers. *Ran.*
- Channel reach: on this deck every channel reached both corner rows of a plate
  at the rear site and at the front site, and all eight channels spanned columns
  1 and 12 of both. The limit is addressing, not reach. *Ran, task 0;*
  `examples/00-practice-deck/reach-map.csv`. Probe a new carrier position the
  same way rather than assuming this carries over.
- **A channel in channel-pattern mode visits sequence position
  `current + channel - 1`**, whether or not the channels before it are in the
  pattern, so channel 7 cannot be put on A1 at all. A position past the end of
  the sequence is skipped **in silence**: the step completes, the trace line is
  empty, no error. *Ran.*
- Tip pickup ignores a position that was set when those tips are already used:
  VENUS counts past them. Let tip sequences count for themselves. *Ran.*

## Steps

- `MlStar::Step*` from `HSLMlStarStepLib.hs_` drives the 1000 uL channels with no
  hand-written `.stp` parameters at all; the library's own parameters bind by
  name. This is how every generated method here pipettes. *Ran.*
- Sequences are members of the device: write `ML_STAR.PlateRear`. Declaring
  `sequence seqX("layout.lay","PlateRear")` does not compile. *Ran.*
- A liquid class must be named - an empty one is not "choose for me" - and the
  dispense mode must match it (Jet Empty class with a Jet Part step aborts).
  `HighVolume_Water_DispenseJet_Empty` works for 1000 uL tips. *Ran.*
- An HSL array must be sized with `SetSize` before `SetAt`. *Ran.*
- `InputBox(prompt, title, hslInteger, default)` is a built-in. Prompt and title
  are taken by reference, so they must be variables. Cancel comes back as
  something that is not a number: test `GetType(answer)`, never `answer == ""`.
  *Ran.*
- 384 head and iSWAP: settings cloned from `Demo_Movements` work with new
  labware names and volumes. Strokes stop at 50 uL with the tips in use. *Ran.*
- 1000 uL channels: Hamilton's `HSLMlStarStepLib.hs_` has `StepTipPickup`,
  `StepAspirate`, `StepDispense` and `StepTipEject` as functions, with their
  settings on disk. *Read.*
- Loop, If, Assignment, Comment, Abort, Input Dialog, Output Dialog and library
  calls are editor steps with their own type IDs. Custom Dialog is a separate
  step type with a XAML window. *Read.*

## Running

- The WebAPI runs analyze, load, set inputs, start, then trace. *Ran.*
- Inputs set HSL **global** variables by name, after load and before start. This
  is how a parameterized method runs with nobody at the PC. *Ran.*
- **A dialog cannot be answered during a WebAPI run**: the run executor creates
  it minimized at x = -32000, so the run hangs unseen. Menus need Run Control
  (`Bin\HxRun.exe <method>.hsl`) or the desktop client; headless runs set the
  globals instead. Keep an `automated` global so one method does both. *Ran.*
- Every method writes `AGENT|MOVE` / `AGENT|DONE` traces around each step, and
  `tools/check_trace.py` reconciles them against expected results written before
  the run. A channel that did not move, or moved somewhere unexpected, fails.
  *Ran.*
- The agent may open the Method Editor, click Run in Run Control and read the
  logs, with Cyrus's approval (2026-12-28). Running stays simulation-only.
- `Trace` lines written inside the method are the first choice for logging; the
  trace already carries per-step labware, volume and channel detail. Direct
  VENUS commands are open if a check needs more. *Cyrus, 2026-12-28.*
- The API can register an error handler and submit a recovery. *Read, task 9.*
- 384 head trace lines name the plate and volume, and only `channel 1: A1` for
  position. They do not list 384 wells. *Ran.*
