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
9. Volumes come from the settings block at the top of the method, never from
   arithmetic buried in a step. A scientist changes the settings and nothing
   else. `tools/dilution.py` holds the formulas and the names, the same ones
   the EVO and MM4 agents use.
10. **Every method leaves the instrument initialized.** No tips and no plate
    adapters left mounted, every device waited on until it reports complete,
    and all labware put back on the deck, into storage, or into waste. A
    method that ends mid-air is a failure however well it pipetted. Cyrus's
    standing rule, 2026-12-29, for every platform.

11. **A method is verified only once it has actually run.** Static checks, a
    clean open in the Method Editor and a read of the generated code prove
    nothing on their own. Start the method through VENUS itself, native Run or
    the WebAPI, and read the trace. Until that has happened the method is
    written, not verified, and must be described that way. Cyrus's standing
    rule, 2026-12-29, for every platform.

12. **Execution strategy is platform-specific.** How a method is built and
    run on VENUS is VENUS's business: no EVO or MM4 pattern dictates it, and
    nothing here should dictate theirs. What the platforms share is the
    high-level workflow plan and the underlying science, such as the
    dilution arithmetic in `tools/dilution.py`. Copying a step sequence,
    a file layout or a control pattern across platforms because it worked
    there is a failure. Cyrus's standing rule, 2026-12-31, for every agent.

13. **A tip may serve many destinations, never two sources.** Reusing one
    tip across ten destination plates is right when the dispense is jet and
    never touches what is already there. Carrying that tip on to the next
    *source* well moves sample between wells. On the 8 channels that means a
    fresh 8 per column, 96 tips for a 96-well source, not one pickup for the
    whole plate. *Caught in review, 2026-12-31; I had planned one pickup for
    twelve columns.* `tools/check_plan.py` fails a plan that does it.

14. **A mix is smaller than what the well holds at that moment.** Not what
    it holds nominally, and not what it was loaded with: track the volume as
    the method draws it down. A default of about half the present volume,
    three cycles, leaves margin; over 80% of it is flagged. *Caught in
    review, 2026-12-31; I had planned a 500 uL mix in a 400 uL well.*
    `tools/check_plan.py` fails that too.

15. **Prefer the 96 head for whole-plate work when the instrument has
    one**, because one pickup and one aspirate per plate beats twelve
    columns. Cyrus's rule, 2026-12-31. **On this VANTAGE the 96 head and the
    384 head are the same slot and cannot both be on.** The left arm is
    `1000uL(8) IPG(1) CO-RE 384(1)` or `1000uL(8) IPG(1) CO-RE 96(1)`, never
    both: in the Arm Configuration Editor, checking one greys out the other.
    *Seen and switched, 2026-12-31, with Cyrus's approval.* Methods written
    for the head that is off fail to load, so the choice is a deck-level
    decision, not a per-method one.

16. **The instrument configuration cannot be edited as a file.** VENUS
    checksums `Config\VStar.cfg`: a byte changed by hand gives "Check sum
    verification of file 'VStar.cfg' failed" on the next analyze, and every
    run is refused until the file is put back. Use
    `Bin\Hamilton.HxConfigEditor.exe` (System Configuration Editor), which
    writes a valid checksum: Microlab STAR / VANTAGE (ML_STAR) -> Arm
    Configuration -> the `...` button -> tick the head -> Save changes. It
    opens with no password and VENUS does not need restarting. *Ran both
    ways, 2026-12-31.* Back the file up first, and never forge the checksum.

17. **A vessel that fills during the run is checked before the run.**
    Sum what is going in, compare it with the vessel's *working* volume (a
    setting, not the labware's brim), and refuse in the first pass, before
    Initialize. A pool that would overflow then costs a message, and the
    trace shows no tip pickup at all. *Ran, task 16.*

18. **One well can only be reached by one channel.** The channels are 9 mm
    apart, so pooling into a single well is serial however it is written.
    Channels work together on a destination only when it spans the column -
    a trough or a plate-width reservoir. Establish which it is before
    promising a faster pool. *Ran, task 16.*

## Method files

- A native method is a set of files with one name: `.med` (what the Method
  Editor opens), `.hsl` (the code), `.stp` (instrument step parameters), `.sub`
  (submethods), `.res` and `.lay` (deck). *Ran.*
- **The `.hsl` is what the editor reads.** Drop a step's marker block from the
  `.hsl` and the editor lists one step fewer, with the `.med` untouched. *Ran.*
- Each step has a guid. It appears in an `.hsl` marker
  (`// {{ 4 1 0 "<guid>" "ML_STAR:{<CLSID>}"`), and as the key of its parameters
  in the `.stp` for an instrument step or in the `.med` for a general one (set
  variable, loop, sequence position). All three have to agree: rename it in two
  of them and the editor says "Unable to find a Data Definition whose name and
  instance match HxPars and ...". *Ran.*
- A general step carries its code inline in the `.hsl` and has no `.stp` entry
  at all. A loop is two marker blocks sharing one guid, one opening
  `for(...) {` and one closing it. *Ran.*
- A `.med` is required to open a method in the editor, but its contents do not
  decide the steps: a `.med` from a 7-step method opened a 6-step one. Clone a
  `.med` rather than writing its diagram block. *Ran.*
- Every parameter name in the binaries is a number, such as `-534183924` for the
  CO-RE 384 head's aspirate volume. There is no table of names on disk, so build
  a new step by **cloning a section VENUS wrote** and changing values, never from
  nothing. `tools/hxbin.py` does the reading and patching. *Ran.*
- A step section ends where its own token count says, not at the next
  `HxPars,`: a method file also holds `HxPars,HxMetEdData`,
  `HxPars,HxMetEd_MainDefinition`, `HxPars,HxMetEd_Outlining` and
  `HxPars,HxMetEd_Submethods`. *Ran.*
- A new section goes in front of the last one, not at the end of the file, and
  the uint32 just before the first section counts them. *Ran.*
- **An HxCfgFile has a text form and the editor reads it**: `HxCfgFile,3;` then
  `DataDef,HxPars,3,<guid>,` and a `[ "key", "value", ... ];` list. A `.med` or
  `.stp` can be written that way with no binary patching, carrying the diagram's
  base64 blob across from a file VENUS wrote. Hamilton's own
  `Bin\WebAPI\Samples\...\methods\dialog-test-method.med` is one. *Ran.*
- These files must keep **CRLF**. The same text with LF is refused as a failed
  checksum even when the CRC is right, so read and write them as bytes, never in
  text mode. *Ran.*
- The footer's `length` is the footer line's own length in a text file, and that
  plus two in a binary one. *Ran.*
- A **Custom Dialog** step is CLSID `{998A7CCC-4374-484D-A6ED-E8A4F0EB71BA}`. It
  needs `dialog <handle>;` beside the variables, and its code is
  `<handle>.InitCustomDialog("<guid>"); <handle>.ShowCustomDialog();`. Its
  defaults and XAML are in `Config\HxCustomDialogCompCmd.cfg`, and
  `dialog-test-method` is a working example to copy. *Ran.*
- Every step needs an entry in the `.med`, even one whose parameters are all in
  the `.stp`. VENUS writes `"33","1","(1","10","",")",")"` for a plain one, and
  without it the editor refuses to open the method. *Ran.*
- **Where the 1000 uL channel steps come from.** The only real blocks on this
  machine are in `Library\SmartStepCustomizedErrorHandling\SmartStepCustomErrorHandling.stp`,
  a text HxCfgFile. Copy one, change the guid and the values. *Ran.*
- **A key's tag has to match its value**: `1` text, `3` integer, `5` float. The
  library's blocks tie every value to a variable, which is always `1`, so a
  literal needs the key retagged or the run stops with "Integer value expected:
  '0' found in key AlwaysInitialize". *Ran.*
- **A variable as a value needs a line in the step's Variables group.** Keeping
  the tag at `1` is not enough: VENUS reads the name as text and stops, or reads
  it as zero and pipettes 0.0 uL in silence. Under `-534118398` goes one entry
  per variable with a path to each place that reads it; under `-534118399` go the
  deck sequences. *Ran.*
- All sixteen channel rows of an aspirate or a dispense need a value, whatever
  the channel pattern says. The rows are the group `-534183936`, named `1` to
  `16`; the volume key is `-534183924` on an aspirate and `-534183908` on a
  dispense. *Ran.*
- A channel pattern is read one letter at a time, so one left as a variable name
  gives "ArgumentOutOfRangeException ... Actual value was t". Give every step a
  pattern even where the channel use ignores it. *Ran.*
- A real newline inside a value destroys the file: one value to a line means it
  splits in two and the value is lost, and VENUS blames the checksum. These files
  spell it `\n`. *Ran.*
- **The editor is stricter than the runtime.** A `.med` with a stray newline ran
  perfectly and the Method Editor refused it. A method that runs has not been
  shown to open: open it. *Ran.*
- **A dialog's boxes are tied to variables by code, not by the XAML.** An
  `HxVariableBinding` written into the XAML by hand does nothing. The step's own
  code carries it: `handle.SetCustomDialogProperty( "numvolume.Value", volume );`
  before `ShowCustomDialog()`, and
  `volume = handle.GetCustomDialogProperty( "numvolume.Value" );` after. The id
  is the control's `Name` in the XAML. Set the defaults before the dialog, so
  the operator opens it on sensible numbers. *Ran.*
- Hand-written code survives the editor: saving a hand-built method from the
  Method Editor wrote back the same `.hsl` byte for byte, footer aside. *Ran.*
- `execution/analyze` takes the `.hsl` path. Give it the `.med` and it fails the
  `.med` checksum. It also runs a method whose general steps have no `.med`
  entries, which the editor will not open, so a method that runs is not yet a
  method a scientist can open. *Ran.*
- An `.hsl` + `.stp` pair with no `.med` runs from the API. *Ran.* That is how
  the current helper works, and those methods are not native.
- VENUS rejects a file whose checksum footer is wrong. The rule is CRC-32 up to
  and including `checksum=`; PyBridge's `hsl_sign.py` implements it. *Ran.*

## Dilutions

- The settings are `volTotalUV`, `baseDF` and `volMin`, with `volTotal96` 200 uL
  and `volTotal384` 100 uL as the defaults for plate reading. *Read, from Cyrus.*
- One step while the sample is at least `volMin`, otherwise two: 1 in `baseDF`
  into a middle plate, then the rest of the factor into the read plate. With
  `baseDF` 40, 1 in 200 in 200 uL is 5 + 195 and then 40 + 160. *Ran*, in
  `check_dilution.py`, at factors 10, 100, 200 in 96 wells and 400 in 384.
- Three stages is the ceiling. Every stage but the last is a straight 1 in
  `baseDF`; the last carries whatever is left, so the stages always multiply
  back to exactly the factor asked for. *Ran*, task 8, at 10, 100, 101, 200,
  1000 and 50000.
- The highest factor the settings allow is `volTotalUV / volMin * baseDF ^
  (stages - 1)`: 100 in one stage, 4000 in two, 160000 in three. Above it the
  method refuses with its own message naming the limit, before Initialize, and
  does not round. *Ran*, task 8, at 200000.
- **Multiply the factor by 1.0 before any division.** A factor typed as a whole
  number makes every division an integer division, so 101 / 40 comes out as 2
  and the method quietly pipettes a 1 in 100. *Ran*, task 8.
- A volume resolves to 0.1 uL in the trace and in the pump, so a stage factor
  read back from a volume is only that accurate: a 1 in 101 lands as 1 in
  101.01. Check the arithmetic to that tolerance and no looser. *Ran*, task 8.

## Worklists

- A worklist keeps the method fixed and lets a file carry the work. `File:
  Open` ties each **column** of a delimited text file to a **variable** of
  the method, matched by the name in the header line; every `File: Read`
  fills them with the next row, and `File: Close` drops the fields.
- The column name in `AddField` is an *expression*, so give each column a
  variable of its own holding its name, and never name that variable after
  the variable the column's value goes into. The editor's own dialog will
  write `AddField(volume, volume, hslFloat)` and say nothing.
- Line one is always the header, whatever the "No header row" box says.
- There is no `while (!Eof())` in the editor. Read the file **twice**: a
  first pass before Initialize that checks and counts the rows, guarded by
  `0 == file1.Eof()` inside a Loop with a cap, and a second that loops
  exactly as many times as the first counted and does the work. A file the
  method cannot run then costs nothing but a message and an `abort;`.
- A missing column is the one fault the method cannot phrase itself: it
  kills `File: Open` with VENUS's own error. Every other rejection should
  name the row and say what is wrong with it.
- A channel pattern of `10000000` still steps the sequence on by eight. A
  single-channel method must tell its tip and waste sequences where to
  stand, or it exhausts them.
- String work needs `HSLStrLib.hsl`. Library includes go above the `.res`
  include, one per line, as ` namespace _Method { #include "..." } `.

## Look it up before guessing

- **What a step is called**: every general step is a registered class.
  `HKLM\SOFTWARE\Classes\WOW6432Node\CLSID`, default value
  `Hamilton Method Editor Compound Step <...>`. The whole list is in
  `lessons/general-steps.md`.
- **What a step writes**: drop it into a scratch method in the editor, save,
  and read the files. The editor saves `.med` and `.stp` **packed**, not as
  text; `hxtext.unpack` reads that form.
- **What code a step generates**: grep the installed methods under
  `C:\Program Files (x86)\Hamilton\Methods` for its class id.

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
- **A row bigger than the tip becomes equal cycles**, never a full tip and a
  remainder: start at one cycle and divide again while the per-cycle volume is
  over capacity. *Ran, task 14.*
- **One tip serves consecutive transfers from the same source well**, and
  changes when the source changes, with one more eject after the loop for the
  last one. Safe because the dispense is jet and never touches the target's
  contents. *Ran, task 14.*
- **Running a method is not the same as opening it.** The Method Editor
  refuses things the runtime accepts: it opens the `.med` and not the `.hsl`,
  no token may be over 80 characters (so name the layout and our own library
  relative to the method's folder), and the file must start with its own
  `.res` include, with library includes down in the template block. A method
  that calls a submethod still does not open. *Ran, 2026-12-31; see
  `lessons/opening-in-the-editor.md`.*
- **A device we do not have still gets one seam, and the made-up data
  says so.** `PlateReaderLib::StartRead` and `FinishRead` hold everything a
  reader would decide; every row it writes carries `source,simulated` and
  the checker fails without it. *Task 15's reader.*
- **Start the device, do the next piece of work, wait for what is left.**
  `timer t; t.SetTimer(s, hslTrue);` returns at once and `t.WaitTimer(0,0)`
  blocks, so a read, an incubation or a shake can run while the arm fills
  the next plate. *Task 15.*
- **When the trace cannot show what a method did, have the method write it
  down.** General steps leave no trace line at all, so a file the method
  fills as it goes - a timeline, a count, a decision - is the evidence.
  *Task 15.*
- **A submethod has to be registered in the `.med`, not only written into
  the `.sub`.** The `HxMetEd_Submethods` block lists each one with its
  parameters and their directions; without it the editor shows no tab and
  cannot open a call to it. The call step itself carries `1FunctionName`,
  `3FieldCount`, a `FunctionPars` group, a `ParamValue` group for the
  arguments and a `Variables` group binding them. *Read out of a step the
  editor wrote, 2026-12-31.*
- **When a step will not open, make it once in the editor and read the
  `.med`** rather than guessing from one error at a time. `T15_CallProbe` is
  the probe to do it in. *Cyrus's own suggestion, and it worked.*
- **A library of our own is allowed, and both shapes have their place.** A
  library function for a long linear method that repeats a block; an
  independent method with its own parameter file for a scheduler to call.
  Cyrus, 2026-12-31. Write it the way Hamilton writes one: signatures with
  empty bodies under `#ifndef HSL_RUNTIME`, the code under `#ifdef`. Include
  it by absolute path, and keep the whole file CRLF or VENUS says the
  checksum failed. *Ran, task 12.*
- **The channel pattern has one character per channel on the arm**, padded
  with zeros, and **automatic tip counting advances the rack by its width**,
  so a one-channel transfer costs eight tips unless the method sets the tip
  position itself. *Ran, task 12.*
- **A method can write a file too.** File: Open mode `12037` is write and
  the step writes the header itself; File: Write is
  `{B31F3537-5D80-11d4-A5EB-0050DA737D89}`. Floats come out at full
  precision, so round anything a human reads. *Ran, task 12.*
- **Two files can be open at once**, as long as no variable is bound to a
  column in both. *Ran, task 12.*
- **A submethod goes in the `.sub`**: a forward declaration, then a
  `Begin` / `InitLocals` / `End` block. Results come back through
  `variable&`, and anything declared in `InitLocals` stays out of the
  method's variable list. The call is step
  `{7C4EF7A7-39BE-406a-897F-71F3A35B4093}`. *Ran, task 11.*
- 384 head and iSWAP: settings cloned from `Demo_Movements` work with new
  labware names and volumes. Strokes stop at 50 uL with the tips in use. *Ran.*
- **The SmartStep library has no block for the 384 head or the iSWAP.** Clone
  theirs out of `Demo_Movements.stp`, which VENUS wrote itself; `hslnative.
  STEP_DEMO` holds the five guids. *Ran, task 9.*
- **An iSWAP's target comes from the Variables group**, where the labware is
  the group's own name, `(ML_STAR.OD_Active`. Change `TargetData` alone and
  the plate still goes to the old site, silently. *Ran, task 9.*
- **A 384 head step walks its sequence on by 384**, so a second stroke on the
  same plate runs it out. Put the position back to 1 before each one. *Ran,
  task 9.*
- **A 384 head volume tied to a variable needs its own binding**, under
  `-534118398` with the path `(0 30 -534183935 31 -534183924)`, and the key
  retagged from `5` to `1`. Without it the run finishes and pipettes 0.00 uL
  without an error. *Ran, task 9.*
- `3ParkISwapAfterUse` on the last transport leaves the gripper home, which is
  what rule 10 asks of a method that uses it. *Ran, task 9.*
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
- **With nobody at the PC an error aborts the run**, with no prompt and no
  wait. Refusing a bad input before Initialize is the only recovery a headless
  run gets for free. *Ran, task 10.*
- **An aborted run keeps its tips on.** VENUS's "Clean up instrument" raises
  the arms and nothing else. Put the eject in `OnAbort`, which VENUS calls on
  every abort and generates empty; a step's own guid can be called from there.
  *Ran, task 10.* This is how a method meets rule 10 when it is interrupted.
- **VENUS checks labware type before reach**, so a transport to a site holding
  the wrong labware fails on the type, not on the gripper. *Ran, task 10.*
- 384 head trace lines name the plate and volume, and only `channel 1: A1` for
  position. They do not list 384 wells. *Ran.*
