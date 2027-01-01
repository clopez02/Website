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

## Task 13, the priority loop -- 29 Dec 2026

### The arrangement, corrected by Cyrus

The first attempt put the priority sweep **outermost**, reading
priority as something that reorders a protocol's own steps. It ran
clean -- `result=Success`, every emitted row matching the protocols --
and it was still wrong. Cyrus:

> I'd recommend against that unless you find something I didn't. It
> made keeping track of which steps we are on more difficult as it
> eventually desynced. Since we are parallelising by step, that should
> be our parent.

With the sweep outermost, `k` counted the steps at the current
priority rather than the steps of the protocol, so `k` stopped meaning
"which step are we on" and the slots had no shared index to be kept in
step on. A method can run, report Success and emit correct-looking
values while being built on the wrong idea.

The arrangement he uses, and that is now in the driver:

    Begin Loop k                        the parent: parallelise by step
        script: step mode -> reagents, cycles, priorities, volumes
        Cur_PriorityMask = PrioMax
        Begin Loop pm                   priority, OUTSIDE cycles
            Begin Loop c
                Begin Loop p
                    parse this slot's fields
                    If Cur_Cycle Matches &        -> Continue
                    If Cur_Priority == Mask  else -> Continue
                    If c >= Cur_Cycle             -> Continue
                    tips, aspirate, dispense, vacuum
                    Label "Continue"
                Loop Until p
            Loop Until c
            Cur_PriorityMask = Cur_PriorityMask - 1
        Loop Until pm >= PrioRange
    Loop Until k >= maxSteps

Priority outside cycles means every cycle of a priority finishes
before the next priority starts. The mask descends while `pm` ascends,
because MM4 will not step -1.

**The decrement is reachable from every path.** The Continue label is
inside the slot body, immediately before `Loop Until p`, so a jump
lands in the loop and both loops close normally before the decrement.
The run bears this out: at k=1, 12 slot-turns, 36 jumps, and the
decrement ran 4 times -- once per priority.

### Two failures, one silent and one not

**`<>` is not an MM4 operator.** The first version tested
`Cur_Priority <> Cur_PriorityMask`. MM4 took it, evaluated it **false
on every pass**, and the method reported Success while every priority
did everyone's work -- 96 transfers at k=1 where 12 were due.

The fix went in as an equality with the jump in the Else, on the
belief that MM4 had no not-equal at all. It does: Cyrus, 2026-12-30,
*"not equals in MM4 is '!=' for numbers, but your strategy works fine
for mask"*. So the shape stays -- it keeps the positive case the one
spelled out -- but the reason in the note was wrong. The real lesson
is narrower and worse: **an operator MM4 does not know is accepted and
silently false**. `commands.OPERATORS` now holds
`==  !=  >  >=  Matches  Contains  Omits` and refuses the rest at
build time.

**`==` is numeric, and a finished slot's field is `&`.** With the
operator fixed, the run reached k=4 -- where M1 has run out of steps
and its priority is `&` -- and stopped:

    Command 'If', line 27: The method variable 'Cur_Priority' with
    contents '&' can not be resolved as a numeric value for operator '=='

So the `Matches &` test has to come before any numeric comparison. All
three sit-out tests are now flat and ordered: no step k, not my
priority, out of cycles.

### The run that counts

Cyrus on the label, asked whether he meant it before `Begin Loop p`:

> Label "Continue" as last line before Loop Until in p loop. "Go To
> Label" If Cur_Priority != Cur_PriorityMask at the start of p loop
> (after parsing Cur_Prios and Cur_Cycles)

which is where it was, so only the name changed. Re-run as `c2a` after
the rename, because a changed method is not a verified one.

`AGENT Task11 Driver c2a.met`, 77 steps, M1-M4. **`result=Success`**,
`MethodCompleted`, **0 errors**.

| | |
|---|---|
| transfers | 48, and the **whole ordered sequence** of (source, destination) pairs equals `protocol.expected_transfers` |
| ordering | at k=3, slot 2's `Buffer_08` at priority 2 runs all three cycles before the priority-0 slots, and slot 3's `Buffer_07` at -1 runs last |
| tips | 19 loads, 19 ejects -- down from 31 without priority, because grouping by priority clusters same-reagent work |
| end state | head empty, pump Inactive |

(`m1c` was the same method with the label called "Next slot", and gave
the same four rows.)

`expected_transfers` mirrors the method's nesting exactly, so the
comparison is pair-for-pair rather than a count.


## The protocols move into C#, and the deck becomes the input -- 29 Dec 2026

Cyrus:

> Write out your protocols in C# following some sort of class structure
> I gave you initially for this task. In your input file, have plates
> (1-4) with a column for protocol and if it exists in C#, run it with
> this driver.

So `AGENT_Protocol.cs` now holds a `Library()` of `Protocol` objects
built with `S(reagent, volume, cycles, vacuum, priority)` -- his schema
-- and the input file is only the deck:

    # plate  protocol
    1        M1
    2        M2
    3        M3
    4        M4

**Python reads the protocols out of the C#** (`protocol.read_csharp`)
rather than keeping a second copy. A copy that can drift is worse than
no copy: the drift would show as a method that runs perfectly against
the wrong protocol. A test asserts the library still equals
`protocols.txt`, which is Cyrus's M1-M4 verbatim, so if either is
edited by hand the suite says so.

Also in this change, both at Cyrus's direction:

- **`Cur_AspVIs` / `Cur_DispVIs` are lists**, parsed per slot like
  everything else: *"just to keep execution strategy similar (and if
  plates have different wells on/off), also easier for operators to
  recover if all structured the same"*. That also removed the `vi`
  script call from inside the `p` loop -- one call per slot per cycle
  -- and it is what lets a step carry a wells-on mask.
- **No `Set Tip Type`**: *"it knows by tips it loads for MM4 and/or
  config stuff"*.

### The bug only a deck with a hole in it could show

`deck-partial.txt` puts M1 on plate 1 and M3 on plate 3, asks plate 2
for a protocol that does not exist, and leaves plate 4 off. First run,
`p2a`: **`result=Success`, 0 errors, and plate 3 ran not one
transfer** -- 9 transfers where 21 were due, all of them to RPC_01.

The `p` loop was bounded by `Cur_ActiveSlots`, the count of live
plates. The lists are indexed by **plate position**: `01+&+01+&` puts
plate 3 at index 2. With two live plates the loop ran p = 0 and 1 and
never reached it. On a full deck the count and the positions coincide,
which is why five passing runs had not caught it.

The bound is `Cur_SlotCount` now. Re-run `p2b`: **21 of 21 transfers,
the whole ordered sequence matching, plates 2 and 4 untouched**, 0
errors.

| run | deck | result |
|---|---|---|
| `d1a` | all four plates | Success, 48/48 in order, VIs from the lists, no Set Tip Type |
| `p2a` | hole in it | Success, and **wrong** -- 9/21, plate 3 skipped |
| `p2b` | hole in it | Success, 21/21 in order |
| `d1b` | all four plates, after the fix | Success, 48/48 in order, 19 tip loads, pump off |

The script names the protocol it could not find rather than silently
leaving the plate empty, because a typo and a deliberately empty plate
look identical on the deck:

    AGENT_Protocol: no such protocol -- plate 2 asks for
    'NOT_A_PROTOCOL'. Defined: M1, M2, M3, M4

and the generator says the same thing before the run, so the typo is
caught in a second rather than in nine minutes.

### A fix to the runner, too

`mm4_remote_run.ps1` reported `NOTHING RAN` on a run that had in fact
completed. It took the log's length before starting and seeked to that
offset afterwards -- but MM4 rolls the log over mid-run, so the newest
file was no longer the one the offset belonged to. It now reads every
log touched since the run began, each from the right place.

## Four corrections from Cyrus, 29 Dec 2026 (evening)

### 1. MM4 *does* have a not-equal

> not equals in MM4 is "!=" for numbers, but youre strategy for works
> fine for mask

The earlier note said MM4 had none. It was wrong, and the wrongness
came from a real failure being over-generalised: `<>` had been
accepted and silently evaluated false, and the conclusion drawn was
"no not-equal" rather than "`<>` is not one of them". `!=` is in
`commands.OPERATORS` now, with `NUMERIC` naming the four that a `&`
will stop the method on.

The driver keeps the equality-with-Else shape, on his say-so. It also
keeps the positive case the one spelled out, which is the one an
operator reads for.

**The lesson that survives is the narrower one**: an operator MM4 does
not know is accepted and never fires. That is what the build-time
check is for, and the check is the same either way.

### 2. A VI writes nothing for a well that is off

> we don't have to write 0 for MM4 specifically, we can write noting
> for that well (instead of ...,0,... we write ....,,....)

Done. A well that is off gets an empty group, not `0;0;0`.

None of M1-M4 carries a wells mask, so the first run after the change
exercised none of it -- every group was still `700;0;0`. `MASK8` is a
protocol with a 96-character mask, eight wells on, kept so the path
has something to produce. On the instrument:

    AGENT_Protocol VI: VI;12;8,700;0;0,700;0;0,700;0;0,700;0;0,
                       ...[,,,,,,,,,,,,] empty=88/96

`result=Success`, 0 errors.

### 3. Validate in init, before any work

> having the C# validate protocols ... before we execute steps in init
> is a good catch so we dont perform work just to have an error

`Validate()` checks every step of every live plate -- vacuum profile
against the submethods the driver actually builds, cycles, volume,
reagent, mask length -- and throws before a single movement. Init also
writes the whole plan out once, for the person reading the log:

    AGENT_Protocol plan: plate 3 M3 = 1:01 700uL x3 Pulse_Vac,
    2:02 700uL x3 Standard_Vac, 3:08 700uL x3 Standard_Vac p2, ...

Proved with `BROKEN`, a protocol with zero cycles -- a fault the
generator cannot see, so it builds a perfectly good method and the
script has to be the one to catch it. It did: the run stopped at step
9 with `plate 1 (BROKEN) step 1: cycles is 0` and **0 transfers**.

`BROKEN` and `MASK8` are fixtures living in the shipped library. The
validation refuses `BROKEN` so it cannot run, but both should come out
before this goes near an instrument.

### 4. One method name, not a new tag every time

> ideally if we could just save/close/edit/save/close/run instead of a
> new ones each time ... maybe have a checkpoint folder for an easy
> spot to revert to

The reason it needed a fresh name was that MM4 runs the copy in its
open editor tab, so an overwrite can be run as the *old* method and
report Success. Renaming was a way of never testing that.

Now the driver's first step logs an eight-character hash of its own
steps, the generator writes the same hash to a `.stamp` beside the
method, and the runner refuses a result whose logged stamp does not
match the file on disk:

    build 2922e7e2 matches the method on disk.

So the name can be reused. `--checkpoint=<label>` copies the current
driver and submethods to `Methods\Checkpoints\<label>\` first.

### Two bugs found on the way

- **A comment between two protocols hid the one after it.**
  `read_csharp` stepped from one `new Protocol` to the next across
  whitespace only, so a comment made the previous match swallow the
  next -- a library one protocol short, silently. It blanks comments
  before parsing now, quotes respected.
- **`mm4_remote_run.ps1` reported `NOTHING RAN` on a completed run**,
  because it seeked to an offset in a log MM4 had rolled over. It
  reads every log touched since the run began now. `-StopOnly` is also
  real now rather than a switch the script ignored; an error-paused
  method blocks the next run and the GUI both, so clearing it is a
  step of its own.

---

## Task 12, 2026-12-30 evening -- volumes over one tip

Written up in [`lessons/13`](lessons/13-volumes-that-exceed-one-tip.md).
The pass loop `s` is the innermost of five, inside the slot body and
after the tips; its bound is the slot's own pass count rather than a
maximum across slots, because the passes of one step run back to back
on one plate and nothing waits on them. The VIs became two-dimensional
and carry two delimiters, `+` between slots and `~` between passes.

**PASS, 30 Dec 2026**, build `9f071c68`: `result=Success`, 9 of 9
methods completed, 0 failed steps, 15 transfers in order, the aspirate
volumes exactly `1000,1000,500,700,1000,1000,500,700,1000,1000,1000,
800,1000,1000,500`, and 4 tip loads against those 15 transfers. Plate 1
did three passes at step 1 where plate 2 did one, and two against plate
2's three at step 3, which is the out-of-phase case the fixtures exist
for. Change one volume in the library and the check reports the exact
pass it differs at.

Check 5 is done too: MM4 saved the driver itself and the saved copy
runs and checks out identically, with 22 harmless differences and
nothing that matters.

### Answered: even splits

> we should always aim for even splits

Done, 2026-12-31, and re-run: 2500 uL is now 833.4 + 833.3 + 833.3, and
the instrument metered exactly those figures. The pass count is
unchanged, so it costs nothing.

Two things the change turned up. The arithmetic has to be in whole
tenths of a microlitre -- 2500 / 3 is 833.333..., which no pipette
delivers and which MM4's log, reporting to 0.1 uL, could not be checked
against. And the rounding has to be *shared out*: giving the leftover
to the last pass looks even and is not, since 12345 uL over 13 passes
came to twelve of 949.6 and one of 949.8.

### The tip capacity is a placeholder

`TIP_CAPACITY = 1000 uL`, in `protocol.py` and in the script, both
flagged. Your note, 2026-12-31: *"I think DD has a cap below 1250 even
if the tip says it - not sure which, probably a function of airgaps.
1000 blanket is fine for now - can optimize it later."* So the real
figure is not the box's 1250 either. Every split derives from this one
number, so when it is known, changing it here changes the method, the
script and the checks together.

### The user level, resolved

MM4 restarted into user level `User`. Every method this generator
writes inherits `UserPermission = False` from the NGS worktable
template it copies, and MM4 refuses those at the User level with
`MethodPermissionLevelNotUser` -- `StartMethod` returns it and nothing
is written to the log at all, which is a failure with no trace to
read afterwards.

Resolved: with your approval the generator now sets `UserPermission =
True` on the methods it writes -- the driver and its vacuum submethods
and nothing else. No workspace setting, no user level, no password,
your own methods untouched.

### Three checks that were not checking

Found while building this, all of them things that had been reporting
cleanly or noisily for days without meaning anything:

- **`methodcheck.py` ran two of its checks never.** Its CLI block sat
  in the middle of the file and raised `SystemExit`, so `unbalanced`
  and `missing_submethods`, defined below it, did not exist when it ran
  as a script -- the balance check, for the exact `End If` / `Loop
  Until` fault you warned about, was among them.
- **`methodcheck.py` flagged every pipetting step there has ever
  been.** A VI held in a variable has no per-well parameters by design.
  Two false problems on every driver meant its exit code was always 1.
- **`runlog.parse` could not see a concurrent run whole.** A
  concurrent submethod is logged as a top-level `Process`, not a
  `SubProcess`, with its lines interleaved among the parent's, so the
  parent comes back as dozens of two-line fragments. A 48-transfer run
  checked out as a 1-transfer run. `runlog.whole_run` takes the span to
  the `N of M method(s)` line instead.

### Starting MM4 from cold blocks the remote API

Three modal dialogs in a row -- a password-settings notice, the Log In
box, and **Initialize Workspace Hardware** -- and while any is up every
remote command returns `ApplicationBlocked`, including
`GetApplicationState`, which still reports the workspace and the
worktable as though all were well. Worth knowing before chasing the
network.


## "Without user intervention", 2026-12-31

> eventually with all these functions, we need to make sure we can get
> to a solution or set of questions/clarifications without user
> intervention

[`lessons/14`](lessons/14-what-runs-without-a-person.md) is the audit.
The short of it:

**The whole loop runs unattended** -- write the method, check it, start
it in Test mode, prove it was this build, read back what it did, clear
a run that error-paused. None of that needs the screen.

**One thing cannot:** making MM4 save. The remote API has no Open and
no Save -- that is the full command list, read off the client DLL, not
a guess -- so only the GUI can make MM4 rewrite a method. Three things
make that worse than it sounds: Save As refuses to overwrite the method
MM4 has open and gives no reason, pasted text does not enable the
button, and **a modal MM4 dialog cannot be reached by the background
tools at all** -- they cannot even capture the main window while one is
up. That is what left a Save As box on your screen earlier: I opened it
in the background and then could not close it.

So the rule now: never open an MM4 dialog from the background. Take the
screen deliberately, do the whole sequence, give it back -- and if
nobody is there to approve that, defer the step and say so rather than
try.

**What was built to shrink the gap:** `tools/saveparity.py`. One trip
to the GUI per method shape still produces MM4's copy; after that the
verdict is unattended. It sorts each difference into a dropped default
(we wrote False/0/empty, judged by the *value*, not a list of names
that would go stale), a default MM4 added, or a real change -- and
fails on only the third. `test_saveparity.py` has one test per kind,
including the dangerous one: a parameter MM4 dropped that was **not** a
default.


## Task 13, and two checks that no longer need MM4 -- 2026-12-31

The plate reading task **passes**, build `9e06d96c`: Success, both
plates read in order, the 96 absorbances equal to Python's prediction,
one plate in the reader at a time, the deck balanced by gripper
coordinates, and the prep of plate 2 measured inside the read of plate
1 (+60.5s against a read running +58.9s to +80.4s). [`lessons/15`](lessons/15-reading-plates-while-prepping.md).

**There is a native plate reader in your MM4 install.**
`Libraries/Devices/MMPlateReader.dll`, a generic reader device with a
Tecan back end: OpenDoor, CloseDoor, RunProtocol, WaitReady, GetStatus,
GetPreviousScans. Beside it are ByonoyAbsorbance96, BioTek.Readers with
Gen5, AccurisMR9600, MSDPlateReader, Lunatic, Stunner, DropQuant and
NexcelomMatrix, plus Hamilton's SiLA consumer and provider assemblies.
None of them produces a single command until a reader device is added to
the workspace -- MM4 builds its command list from the devices a
workspace has, which is why a search of every shipped assembly finds no
`(PlateReader)` command string. **Adding one is your call**: it is a
workspace configuration change and an instrument connection, and I have
not touched it. The stand-in is shaped like that driver, so swapping it
is a change to one submethod.

**`Move Plate(Gripper)` moves the top-most plate**, which the elution
plate is not -- its column plate is on top. That turned out to improve
the task rather than obstruct it: lifting the column plate off is what a
person does before reading an eluate, so the "prep the next plate" is
now de-stack it and mix its eluate, both real work the reader would
otherwise wait for. Each slot parks its column plate at its own location
(`Loc_50`-`Loc_53`); a shared park would be a second contended resource.

**Two checks that used to need a run now need nothing.** This is the
part I would most like your opinion on.

- `tools/scriptcheck.py` compiles the workspace script with the
  framework's `csc` against two assemblies that ship with MM4. A C#
  typo used to surface only when a running method reached its first
  `Run Script`. The generator now refuses to deploy a script that would
  not compile, and the error names file, line and column.
- `tools/csharp_oracle.py` compiles the script and then **calls its own
  methods by reflection** -- the real `Absorbances`, `ReadSeconds` and
  `Split` -- and compares them with Python's. They agree exactly. Until
  now the only proof the two languages matched was a run.

A reflection probe rather than a second testable copy of the arithmetic,
deliberately: a second copy is the thing that drifts.


### The falsification worth looking at

Built with `--serial`, the same method **reports `result=Success`** and
passes every check except one. It reads both plates, puts the deck
back, and is a perfectly valid method -- it just preps each plate after
the read instead of during it. Only the timestamps catch it:

    prep 1 did not happen during read 1: 16:26:35.2 is outside
    16:26:13.7-16:26:34.7

Half a second late. That is the whole task, and no ordering check in
this repository would have noticed.

### The one that cost an hour, and is your 2026-12-30 note

**MM4 runs the copy in its open editor tab, and running a method is
itself enough to open that tab.** So the second run of a name runs the
first run's copy, with nobody touching the GUI. Four runs failed at the
same gripper step with the same message while every ingredient passed
in isolation.

The build stamp caught it immediately and printed

    STALE TAB. The method on disk is build 6cb7bc1e; the run was
    build 9d041def.

and I spent four runs anyway, because I was tailing three lines of the
runner's output and that sat four lines up. My mistake, not the
guard's. It is also, belatedly, exactly what you meant by *"after we
are creating a method, we should be safe to save and close it before
generating the next one"* -- you were describing this, and I had read
it as tidiness.

**Done: the runner now refuses rather than reports.** It reads the
stamp before starting, watches the log from the moment the method
begins, and stops it the first time it sees a build that is not the
one on disk -- three seconds in, before the deck is touched. Proved by
running a name MM4 held a tab for.

That turned up one more thing: **a run stopped part-way leaves tips on
the head**, and MM4 remembers across runs, so the next one dies at its
first `Load Tips` with *"can not have an existing tip type"* -- an
error naming nothing to do with what caused it. `examples/tidy.py`
builds `AGENT Tidy.met` and the abort message names it. Your rule that
every method ends initialised has a corollary I had missed: a method
that is *stopped* has no end, so the tidy has to be a method of its
own.

You may still prefer one name per method with the tab closed by hand;
the guard works either way, and with a fresh name per run nothing
needs the GUI at all.

### Two more worth knowing

**One error message, two causes.** `The source plate 'Loc_38' can not
be located on the Worktable 'Left'` is what MM4 says both when
`_sourceByLocation` is missing -- a location looked up as a plate --
and when the tab predates the fix. The flag really is needed; the
workspace's own example omits it because that example names its source
by plate.

**A submethod has no variables of its own.** The read sub set
`Cur_ReadSlot` on entry, waited 20 s, and reported the value the driver
had written meanwhile, so both reads claimed the same plate. The
checker caught it on the first clean run. Fixed twice over: the sub
writes the variable immediately before the step that reads it, and the
driver now uses a name of its own.
