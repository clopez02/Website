# MM4 playbook

Every fact is tagged with how it is known:

- **Ran** -- seen on this PC, in MM4 or in a script that reads MM4's own files.
- **Read** -- from a Dynamic Devices document or from MM4's own binaries.
- **Untested** -- believed, with nothing behind it yet. Treat as a question.

Started 2026-12-29, the day MM4 was installed here.

## A method is plain XML

**Ran.** A `.met` is a SharpSerializer document -- `Polenter.SharpSerializer.dll`
ships with MM4 -- whose root is a `MethodManager.Data.Dto.MethodDto, MethodManager.Data`.
It has two collections, `Steps` and `WorktableResourceMaps`, and a flat list of
simple properties (`Name`, `UserPermission`, `SubMethodOnly`, `Description`,
`PlateIndex`, the SMTP and notification settings, `UsesLinks`, `HasCompleteWT`).

Nothing is packed, checksummed or signed. This is the single biggest difference
from VENUS, where a method is three files that have to agree and the editor
refuses files the runtime accepts. **The agent can write an MM4 method as text.**

**Ran.** `tools/met.py` reads all 51 `.met` files in the LO5042 workspace and
writes every one of them back with identical steps, parameters and properties,
the largest being 620 steps. It is **not byte-faithful** and never was: it
normalises each list's `Capacity` hint and re-indents the worktable map subtree.
Neither changes what a method does, but it means **`diff` is the wrong tool** --
use `tools/compare_met.py`, which compares properties, step headers, every
parameter with its .NET type, and the map count.

**Ran, 2026-12-29 (task 1).** MM4 opens a method this writer produced, runs it,
and **saves it back with no change to what it means** -- once the writer has
called `Method.settle()`. MM4's save does exactly two things of its own:

- fills in each step's `VID` with that step's **`CommandId`** (it is the
  command's id duplicated into the parameter bag, not a unique step id -- two
  `Expression` steps share one);
- **clears `Name`**. A method's identity is its **filename**; every method in
  LO5042 has `Name` empty, and `StartMethod` takes a path. Setting the property
  achieves nothing.

`settle()` does both. It is deliberately not part of `write()`, because
round-tripping someone else's file must leave it alone. See
[`lessons/02-what-mm4-changes-on-save.md`](lessons/02-what-mm4-changes-on-save.md).

**Ran.** Older methods have no `UsesLinks` or `HasCompleteWT` property. The
writer therefore does not invent properties a file did not have; a method built
from nothing gets the full set. Inventing them was the one round-trip failure,
and it is worth remembering that MM4 may treat an absent property and a `False`
property differently.

## A step

```xml
<Complex>
  <Properties>
    <Simple name="DeviceId" value="05fb9ae8-0bef-44ae-939d-9bcda4238c84" />
    <Simple name="CommandId" value="565c02ef-0d8e-40bd-8906-4cc50e02fcb7" />
    <Simple name="CommandName" value="Begin Loop" />
    <Simple name="Enabled" value="True" />
    <Simple name="EstimateTime" value="0" />
    <Dictionary name="Parameters">
      <Items>
        <Item>
          <Simple value="VariableName" />
          <Simple type="System.String, mscorlib" value="AutoFillVar" />
        </Item>
```

**Ran.** `DeviceId` is a device in the workspace's own `Workspace.config`, so it
differs per workspace. `CommandId` identifies the command; `CommandName` is the
label. Each value carries a .NET type, and the types vary by parameter
(`System.String`, `System.Boolean`, `System.Int32`, `System.Double`,
`System.Guid`). **Untested:** whether MM4 reads the type attribute or infers it.
Until that is known, copy the type the reference gives.

**Ran.** Channel commands repeat their parameters per well: `A01.volume`,
`A01.enable`, `A01.flags`, ... through `H12`. A 96-channel aspirate therefore
carries several hundred parameters, which is exactly the kind of thing a
generator should produce and a person should not type.

**Ran.** 48 commands across three devices are catalogued with their ids and
parameter names in [`reference/commands.md`](reference/commands.md), harvested
from the workspace's own methods. The vocabulary is not listed anywhere on this
PC otherwise; it lives inside the DLLs under `Libraries\Devices`.

## Control flow is steps, not nesting

**Ran.** `If` / `Else` / `Else If` / `End If`, `Begin Loop` / `Loop Until`,
`Section` / `End Section` and `Label` / `Go To Label` are ordinary steps in a
flat list. Depth is implied by their order. So a generator has to balance them
itself; nothing in the file format will catch an unclosed `If`.

`Begin Loop` sets a variable, `Loop Until` compares it and carries `StepSize`.
`Run Sub` calls another `.met` by filename, with `InheritWorktable` and
`WaitForExecution`. `Run Script` runs a C# file from the workspace's `Scripts`
folder -- that is where Cyrus's own Protocol class lives.

## Labware, and why methods fail to load

**Ran.** Labware is per workspace, never global:
`User.Labware.config` (plates), `User.TipboxType.config`, `User.TipType.config`,
`User.WasteType.config`, all in the workspace root.
`C:\ProgramData\MethodManager4\` holds only the TCP server settings and runtime
state; MM4's own app settings are per user, in
`%LOCALAPPDATA%\MethodManager4\methodmanager.config`, not where the paths
compiled into the exe suggest.

**Ran, task 2.** A generated method **does not need a worktable map at all**.
One written with `WorktableResourceMaps` empty loads and runs, and MM4 fills the
collection in on save with the deck's *shape* -- all 66 locations of worktable
`Left`, every one empty, 30 KB of it. It names no labware, so it cannot fail
resource validation, and MM4's own save of it runs.

So **labware in the map is what makes a method machine-specific**, and it gets
there from the worktable editor, not from having a map. The fewer labware Ids a
generated method carries, the more portable it is. Put them there deliberately;
never by copying someone else's map.

**Ran.** A method carries a `WorktableResourceMaps` collection naming labware by
Id. If the workspace has no definition for one of those Ids, MM4 refuses the
whole method:

> There were errors creating the worktable resource map(s) for method '...'
> due to unknown labware resources, and it can not be loaded.

It names the category, the name and the Id of each one, in the workspace's
`Output\<workspace>_<date>.log`. That log is the first place to look when a
method will not open. This is not a hypothetical: it is what happened on
2026-12-29, with one missing tip box.

**Ran.** The MM4 installer carries no labware at all -- the MSI's File and
Directory tables put binaries in Program Files and nothing in ProgramData -- so a
repair or reinstall can never restore a missing definition. It has to come from
the instrument PC or from Dynamic Devices.

**Ran.** Every tip box's `TipTypeId` must resolve to an `MMTipType` in
`User.TipType.config`, and that tip type's `LoadingDepths` must list the
pipette tool's mandrel type, or the tool cannot load those tips. The VVP96 here
is mandrel `LV`. MM4 writes the list it worked out into the run log, which is a
free check: *"The pipette tool 'VVP96' has mandrel type 'LV' and can load the
following tip types: ..."*.

## What the API can and cannot do

**Read** (from "MM4 Raw TCP/IP Socket Communication API", December 2022, and
unchanged from the earlier thread): JSON over TCP, one object each way per
connection, default port 47000, 16 commands. **None of them creates or edits a
method.** Starting, stopping and setting variables need MM4's remote password
plus a loaded workspace, initialized devices, user level, a clear E-stop and the
method's own permission flag.

**Ran.** The server is off here: `TcpServerEnabled` is `False` in
`C:\ProgramData\MethodManager4\methodmanager.server.config`, and MM4 logs
*"The remote server is not configured"* at startup. The same file holds
`EnableAllUserLevels` (`False` here), which decides whether the remote API
accepts user levels other than its default -- the per-login setting Cyrus
pointed at on 2026-12-29. Turning either on edits a vendor file and opens a
listening socket, so both wait for his word.

**Ran.** The December 2022 document is out of date for this build. MM4 ships its
own client, `MethodMgr4Client.dll`, next to the executable, and its
`MM4RemoteCommand` enum carries more than the document's sixteen:

`StartMethod`, `StopMethod`, `PauseMethod`, `SetVariable`, `MethodWatch`,
`GetInput`, `QueryWorktablePlate`, `QueryWorktableBarcode`,
`QueryWorktableLocation`, `InitializeHardware`, `ConnectHardware`,
`ClearErrors`, `StartScheduledMethod`, `GetLastErrorMessage`,
**`GetExecuteMode`**, **`SetExecuteMode`**, `StartMethodAtStep`,
`StartMethodSingleStep`, `GetWorktablePersistModeOn`,
`SetWorktablePersistModeOn`, `GetProcessPausedFormActive`,
`CloseActiveProcessPausedForm`, plus the `GetApplicationState`,
`GetMethodState`, `GetVariable`, `GetLastMethodResult` and `GetLastError` calls
the client exposes. Do **not** trust any command numbers worked out from this
list: the names were read from the assembly's metadata, which is not
necessarily enum order.

That DLL also holds a demo client form, `MM4ClientForm`, with a button per
command, and its own description calls it a way "to test the functionality of
your intended client/server connection". It is the reference for the client
side, and the thing to read before writing one.

**Ran.** The password is per command, not a session login. MM4's messages name
exactly five commands that check it: start a method, stop a method, change a
method variable, initialize hardware, connect hardware. Everything else -- every
query and every state read -- needs none. Cyrus supplied the key on 2026-12-29
and said it is not a user account like admin or user; the executable's strings
agree, carrying it as a literal beside *"Skipped user lookup, password"*. **The
value is deliberately not written in this repo.** Ask Cyrus, or read it from the
password box in `MethodMgr4Client.dll`.

**Ran, 2026-12-29.** The server was turned on with Cyrus's approval, bound to
`127.0.0.1`, and MM4 was driven from PowerShell through its own
`MethodMgr4Client.dll` -- do not hand-roll the JSON, load that assembly and call
`MM4Client`. The real command numbers, the four conditions a remote start has to
meet, and the modal-dialog deadlock are in
[`lessons/01-remote-control.md`](lessons/01-remote-control.md). The two facts
that matter most here:

**`SetExecuteMode(false)` puts MM4 into Test mode remotely**, and
`GetApplicationState` then reports `SimulationMode` in its flags. So a script
can set the mode and confirm it from a different field. **Every script in this
repo must read `GetApplicationState`, refuse to call `StartMethod` unless
`SimulationMode` is present, and never call `SetExecuteMode(true)`** -- `true`
is Execute mode, the real instrument.

**A modal dialog on the PC deadlocks the remote API.** A `StartMethod` whose
method fails resource validation raised a dialog and never returned, for
minutes, until someone clicked OK. Check `GetApplicationState` for
`ApplicationBlocked` before starting, put a timeout on every call, and validate
a method's labware with `tools/met.py` before asking MM4 to load it.

**Ran.** `UserPermission` in a `.met` is a **boolean**, not a level name, and a
remote start is refused with `MethodPermissionLevelNotUser` unless it is `True`.
Fifty of the 51 methods in LO5042 have it `False`. A method the agent means to
drive remotely has to be written with it set.

**Ran, 2026-12-29 12:16.** It works end to end. With `EnableAllUserLevels` set
to `True` (Cyrus's approval) and no modal dialog open, `StartMethod` returned
`OK`, the method ran its eleven steps in one second with no instrument and no
click, and `GetLastMethodResult` gave `Success`. The log agreed:
`1 of 1 method(s) completed successfully.`

The method that ran was written by `tools/met.py`, so **MM4 runs a method this
writer produced** -- most of open question 1, got as a side effect rather than
from a test built to pass.

Prefer `GetLastMethodResult` over `GetMethodState` for the verdict: a short
method can finish before the first poll, so polling for "running" is a race.
Loop iterations show in the log as **repeated step indices**, which is how a
check counts passes. `SetExecuteMode` is the
obvious lead and did not exist in the document; `GetApplicationState` has a
`SimulationMode` flag, and `MM4RemoteError.NotExecutionMode` is the error for
being in Test mode. Until someone has seen it work, nothing here starts a
method.

**Ran.** MM4 ships no `MethodManager.DX.exe.config` and its executable carries no
command-line switches. The nearest thing to an unattended start is three
properties in `methodmanager.config`: `StartupUser`, `StartupMethod` and
`StartupInitialize`. Whether they can open and start a method, and whether they
can do it in Test mode, is **Untested** and belongs to task 0.

## C# scripts

**Read.** A `Run Script` step runs a C# file from the workspace's `Scripts`
folder. The entry point is a single
`MMScriptExecutor.Execute(IMMApp app)`, and `IMMApp` is the whole surface the
script can reach: variables (`GetVariableValue`, `SetVariable`,
`GetVariableAsDouble`), the worktable (`AddPlateToWorktable`, `MovePlate`,
`QueryLocationStack`, `QueryBarcode`, `QueryPlateName`,
`GetLocationCoordinates`), I/O (`GetInputState`, `SetOutputState`), axes
(`AxisMoveTo`, `QueryAxisPosition`), the output window (`OutputMsg`) and other
MM4 servers over the network.

All 325 documented members are in
[`reference/scripting.md`](reference/scripting.md), generated from
`MMScriptObjects.xml` and `MethodManager.Interop.xml`, which Dynamic Devices
ships beside the executable. Nothing in it has been called from a script here
yet.

`OutputMsg` is the logging to prefer, the way `Trace` is on VENUS: it puts a
line in the Output window, and so into the run log, which is what a check reads.

## Worklists

**Read.** A VVP step's "Data In" tab takes per-channel volumes from a CSV file
or from a method variable, overriding the step's Pipettor tab. Cell A1 is
`code;columns;rows` -- `VI;12;8` for Aspirate, Dispense, Mix and LLD, `VMDI;12;8`
for Multi-Dispense. Row 1 and column A are human labels MM4 ignores. A channel
is `volume;lead air gap;trail air gap;residual`; a Multi-Dispense channel is
`Well;Volume`, several joined by `|`, optionally `Plate:Well;Volume` from build
1.4.7545. `local/mm4_helper/` writes and checks this format, and its checks are
its own arithmetic, never an MM4 simulation.

## Running a method

**Ran, 2026-12-29.** Full detail in
[`lessons/00-simulation-route.md`](lessons/00-simulation-route.md); the short
version an agent needs before it touches the Runtime buttons:

- Opening a workspace raises **Initialize Workspace Hardware**. Close it. Test
  mode needs nothing connected, and the status bar may sit on `Devices: Error(s)`
  the whole time.
- `To Test Mode` toggles the mode; the status bar is the thing to read
  (`Mode: Test` / `Mode: Execute`), not the button.
- The run log is `Output\<workspace>_<date>_<time>.log`, one per MM4 session.
  Assert on `N of M method(s) completed successfully`, never on `MethodCompleted`
  -- that line carries the failure text too -- and never on `CommandCompleted`,
  which is logged for a step that then fails.
- **`Run Script` steps execute for real in Test mode.** Test mode suppresses
  motion, not C#. A script can block on its own dialog, so a Test-mode run is
  not automatically unattended, and a script's file and network effects happen.
  Read every `Run Script` step before running a method that has one.
- An error raises a **Method Error** window with the method name, the step's
  line number, a stack trace and whatever Continue options the method declared.
  `Quit All` ends the run cleanly.

## Dynamic Devices' own material

**Ran.** `C:\MethodManager4\Help\Training Slides & Help Documents\` holds the
`MM4 User Manual` and `Lynx User Manual` PDFs, command help in
`Core.chm`, `Gripper.chm`, `VVP-Pipettor.chm` and `MMScriptObjects_Help.chm`,
and ten training decks -- `Day 1 - System Overview` through
`Day 4 - VVP Diagnostics`, plus `C# Data Management` and `Workspace Archive`.
Cyrus pointed at these on 2026-12-29. Read the relevant one before guessing at a
command's parameters; they are the only vendor documentation on this PC.

## Pipetting

**Ran, task 3.** See [`lessons/04`](lessons/04-one-column-one-transfer.md).

- A pipetting step names a plate by **the name it has on the worktable**, so a
  pipetting method needs a map with labware in it. `tools/worktable.py` writes
  one, and **every Id it uses is read from the workspace's `User.*.config`,
  never invented**. A map need not list every location.
- **`Set Tip Type(VVP96)` must run first**, or the step fails with
  *"requires a valid tip type"*. A tip box on the deck is not enough.
- **A well with no `<well>.*` entries is not a channel.** The workspace's own
  NGS aspirate lists 16 wells, not 96, so a 96-channel step is only 480
  parameters when it really needs to be.
- `inputDataType` absent means the step's own volumes are used; `2` means a
  worklist supplies them, which all 156 pipetting steps in LO5042 do.
- The log reports **per-channel volumes**:
  `Aspirate parameters (8): Ch:A01 100.0uL/1.2uL; ...`, with MM4 stating the
  count and listing only the channels that were on. The second number is the
  residual MM4 worked out, not what was asked for.

## Variables

**Ran, task 4.** See [`lessons/05`](lessons/05-twelve-columns-one-loop.md).

- **Variables belong to the workspace, not the method.** They live in
  `LO5042\WorkspaceVariables.config` as `<Variable><Name>..</Name>
  <Value>..</Value></Variable>`; a method only ever holds the *binding*.
- Cyrus's own answer to this, 2026-12-29: his four-plate design calls one C#
  script with **modes**, an `init` mode clearing the variables it is about to
  use before any step mode runs. Copy that rule: **clear every variable a
  method reads, before the first step that reads one.**
- So **two methods using the same name share the variable**, and **values
  persist between runs** -- that file still holds `VaccMet1..4 = Finished`
  from a run in July. Anything read before it is written gets whatever the
  last run left. Agent-written methods should prefix their variable names.
- A parameter can be driven by a variable through a sibling parameter named
  **`<param>Variable`** (`columnOffsetVariable`, `plateVariable`,
  `heightVariable`, `volumeVariable`). When bound, the variable wins over the
  literal.
- `Begin Loop` seeds its variable itself, so a loop needs no setup.
  `Loop Until` with `Operator '>'`, `VariableValue n-1` and `StepSize 1` from
  0 gives exactly n passes. `UseValueVariable True` compares against another
  variable instead of a constant.
- `columnOffset` is **zero-based**: offset 0 is the plate's column 1.

**Ran, task 4. A generated step needs no exhaustive parameter list.** MM4's
save added only eight parameters to our hand-written Aspirate, six of them
defaults, and it ran correctly without them. Write what matters.

## House conventions

Cyrus's own, not MM4's: see [`reference/conventions.md`](reference/conventions.md).
Lists are delimited with **`+`**, a skipped element is **`&`** (never an empty
string, which shifts every slot after it), and an `init` mode clears the
variables a run reads and declares the locations it will iterate over.

## Per-channel volumes from a worklist

**Ran, task 5.** See [`lessons/06`](lessons/06-worklist-volumes.md).

- Volumes that differ well by well go in a **VI string**, the vendor's format:
  `VI;<columns>;<rows>,<volume>;<air gap>;<trailing air gap>,...`, one group
  per well. For a dispense the second field is the **blowout**.
- **The VI string is row-major (A01, A02 ... A12, B01 ...). The log prints
  column-major (A01, B01 ... H01, A02 ...).** Build it in the log's order and
  88 of 96 wells get the wrong volume with no error anywhere. Always compare
  by well name, never by position: `vistring.check_order()`.
- A VI string **overwrites** the step's static per-channel volumes. Proved:
  every static was 1.0 uL and no channel moved 1.0.
- It reaches the step through a workspace variable:
  `inputDataType` **Int32** `2` and `inputDataName` `,,;<variable>`.
  Set the variable over TCP with
  `mm4_remote_run.ps1 -SetVariable "AspVI=<string>"`; no C# needed.
  `MM4Client` also has `GetVariable` and `VariableWatch`/`OnVariableChanged`,
  so an outside agent can follow a running method.
- **Air gaps count toward the tip's capacity.** 100 uL into a 100 uL tip fails
  once a 10/5 air gap is added; the ceiling is tip max minus both.
  `vistring.check_capacity()` raises before the method is written.

## Types are read, not inferred

**Ran, task 5.** `inputDataType` written as `System.String` instead of
`System.Int32`, same value, makes MM4 **refuse to load the method** and report
`UnknownMethod` / *"The method could not be found."* -- with the file sitting
right there. A wrong type is not a type error; it is a file MM4 cannot see.
Copy the declared type from a real step, never just the value.

## Three hazards worth knowing before anything else

**Ran, task 6. An MM4 editor tab with unsaved changes silently blocks every
remote start.** `StartMethod` answers **`OK`**, nothing runs, nothing reaches
the log, and `GetLastMethodResult` keeps reporting the **previous** method's
**`Success`**. A method that ran perfectly an hour earlier did nothing. Saving
the tab fixed it at once. `tools/mm4_remote_run.ps1` now insists the last
result names the method it started; without that check the API's "OK" plus
"Success" is a false green.

**Ran, task 3. MM4 runs a stale copy of a method it already has open.** A
`StartMethod` opens the method in an editor tab; a later `StartMethod`, after
the file on disk has changed, reran the **old** version and logged honestly
about what it ran. Nothing failed -- it was a silent wrong answer. Give each
build a new filename, or check the log's step names against the method's own.

**Ran, task 3. An error-paused method cannot be stopped, only closed.**
`StopMethod` returns `ApplicationError` and the method stays `ErrorPaused`.
`CloseActiveProcessPausedForm($false, $false)` is the remote Quit All and does
clear it. `tools/mm4_remote_run.ps1` does this after every run; without it one
failed run leaves MM4 stuck for every run after it.

## When a step seems to do less than it should

**Read, from Cyrus, 2026-12-29, and it paid off the same day.** The manuals in
the Help folder are out of date. **Clicking a step in MM4 shows parameters the
documentation does not.** That is how `columnOffsetVariable` was found. Better
still, **use the editor as the oracle**: bind the thing in the dialog, save to
a probe method, and diff the file to learn the exact parameter name. Cheaper
than reading the format.
Do that before concluding a step cannot do something, and when an error makes
no sense. `reference/commands.md` was harvested from methods people wrote, so
it lists only parameters somebody has used; the step's own dialog is fuller.

## Asking the operator

**Ran, task 6.** See [`lessons/07`](lessons/07-input-at-the-start.md).

- `User Input` (CommandId `f5d23139-89eb-489c-ad09-87bcefd9ed5d`, Logic) takes
  `UserPrompt`, `UserPromptVariable` and `VariableName`, the variable the
  answer lands in. **There is no range field**: limits are the method's job.
- **A dialog the running method raises does not deadlock the command server**,
  unlike one already up when `StartMethod` is called (lesson 01).
  `StartMethod` returns `OK` and the method waits. Use
  `mm4_remote_run.ps1 -WaitSeconds` so the default stop does not cancel it.
- The dialog is its own top-level window, so it can be answered without taking
  the screen: its text field refuses a background click, but setting the
  field's value and invoking `OK` both work in the background.
- **`Expression` is floating point.** `(8+7)/8` is 1.875, so there is no
  integer ceiling. Count in units instead -- start at 0, step by 8, stop at
  the total -- and divide only where the result is exact.
- **`If` has no `<` or `<=` here**; the operators in use are `==`, `>`, `>=`,
  `Contains`, `Matches`, `Omits`. Write an upper limit as
  "If over the limit, refuse", with the work in the `Else`.
- `MM4Client.GetVariable` reads any workspace variable after a run, which makes
  a one-step probe method enough to settle a question like this.

## Submethods

**Ran, task 7.** See [`lessons/08`](lessons/08-submethods.md).

- `Run Sub`'s `Filename` is **relative to the Methods folder**:
  `Submethods\Thing.met`.
- **`InheritWorktable` True means the child uses the PARENT's worktable**, not
  its own. The parent must describe the union of every labware any child
  names, or the child fails with *"Can not locate a top-most plate"*. 184 of
  the 185 calls here pass True.
- **`WaitForExecution` is False in most real calls**: `Run Sub` is
  asynchronous, and `StatusVariable` is how the parent follows a child.
  `VaccMet1..4` in `WorkspaceVariables.config` are exactly these.
- A child's steps log as `SubProcess`, and an error names **both** files:
  `Submethods\Child.met[3] , Parent.met[2]`.

### Three limits Cyrus named, 2026-12-29

**Told by Cyrus, not yet tested here.** Each one shapes how work should be cut up:

- **Concurrency only works from the parent.** Submethods can run at the same
  time when the *parent* starts them, but you cannot nest concurrency -- a
  child cannot itself fan out. So the top-level method owns the parallelism,
  and everything below it is sequential. With `InheritWorktable` putting the
  deck in the parent too, the parent is the place where both the deck and the
  concurrency live.
- **The remote API runs one method at a time.** A method must finish before
  the next can be started over TCP. An outside agent therefore cannot
  interleave methods; anything meant to overlap has to be one method that
  fans out internally with `Run Sub`. This is the argument for modular
  submethods, or for one dispatcher method the agent calls with variables.
- **A worktable can be imported.** The toolbox has `Import Worktable` beside
  `Output Worktable` and `Reset Worktable`. For the website, that means a user
  could upload their own deck rather than us hard-coding placements.
  **Untested**, and worth a task of its own.

### A badly shaped method is refused at load, silently

**Ran, task 9.** MM4 **refuses to load** a method whose pipetting step is the
wrong shape, and says so **only in its Output pane** --
`Failed to load Method 'C:\...\X.met'`. Nothing reaches the workspace log,
and the remote API answers exactly as it does for the unsaved-tab block. So
`NOTHING RAN` has **two** causes, and the Output pane is the only place that
tells them apart.

A hand-written Aspirate with six plausible-looking parameters -- `plateName`,
`liquidClassName`, `airGapVolume` -- was refused this way. What it lacked was
the plate (`plate` or `plateVariable`; **no real step uses `plateName`**) and
the per-well blocks.

MM4 **tolerates** a parameter the command does not use: every pipetting step
built here carries `columnOffset`, which belongs to Load Tips, and all of
them run. And **the per-well blocks need not number 96** -- a native step
moving one column has 8.

**So do not hand-write a pipetting step. Copy one that has run**, and change
only what you mean to change. `methodcheck.py` now checks both of the things
that were actually missing.

### Leave the instrument as you found it

**Cyrus's rule, 2026-12-29, for every agent on every platform:** return the
instrument to an initialized state. No plate adapters mounted, no tips
mounted, devices awaited, labware back on the deck, in storage or in waste.

It is not housekeeping. A method that ends mid-state runs clean and reports
success, and the **next** run is the one that dies -- which is exactly what
happened here with tips, where the simulated head keeps them between runs
and the following method fails with *"can not have an existing tip type"*
while looking like the broken one.

`tools/endstate.py` checks what a method can be checked for on its own:

| | |
| --- | --- |
| the gripper still holding a plate (`Get Plate` without `Put Plate`) | problem |
| a plate put down that was never picked up | problem |
| a plate added to the worktable at run time and never removed | problem |
| a concurrent submethod nothing waits for | **note**, not a problem |

**Every method in this workspace passes the first three**, which is the
evidence that they are the right things to insist on.

The fourth stays a note, but **not** for the reason I first gave. I softened
it on the reasoning that the eight methods tripping it were Cyrus's
production methods and so must be right. That reasoning was wrong: he
confirmed on 2026-12-30 that **the NGS methods really did have awaiting
errors**. The standing instruction from the beginning of this work covers
it -- *do not treat the existing methods as correct* -- and I had quietly
stopped applying it to code that looked authoritative.

It is a note rather than a problem only because fire-and-forget is
*sometimes* deliberate (`Background Autofill` is meant to keep running) and
the method alone cannot tell which. **A note means look, not ignore.**

### Waiting per slot, not per method

**Cyrus's rewritten design, 2026-12-30.** The naive await blocks the whole
driver while one slot vacuums. His does not:

- vacuum profiles are named uniformly -- `Standard_Vac0` .. `Standard_Vac4`,
  `pulse1min_Vac0` .. `pulse1min_Vac4` -- so the driver **builds** the name
  instead of branching on it;
- every vacuum submethod sets its status to **`active`** on entry and back
  to **`idle`** on completion;
- the driver waits for slot `p`'s status to be `idle` **only when it is about
  to process that slot again**.

So a slot waits for itself and nothing else. The other slots can be
aspirated and dispensed while one is vacuuming, and work is held up only
when the slot next in line is still busy. `endstate.vacuum_profile()` builds
the names; `ACTIVE` and `IDLE` are the two values.

The older mechanism, still what the unrewritten methods use: a
`StatusVariable` on the `Run Sub` and a later `Wait For Variable` matching
`Finished`.

**Plate adapters are not checked**, and on MM4 there is nothing to check:
what the NGS methods mount is a **positive pressure plate, categorised under
tips** -- which is why `Positive Pressure Manifold` appears among this
workspace's tipbox types rather than anywhere else. Cyrus raised adapters
looking ahead to **Fluent**, where the MCA384 head uses them to cover volume
ranges. Worth knowing now, nothing to build here.

### Tips: clear, load, pipette, eject

**Cyrus's correction, 2026-12-29, and tasks 1-9 had all of it wrong.**

```
Set Tip Type(None)        <- CLEARS the head; this is all it is for
Load Tips  (Tip Load)     <- from a real tip box
Aspirate / Dispense
Eject Tips (Tip Eject)
```

- **Never pipette from teach labware.** `Teach96_DDX` exists for physically
  teaching coordinates. Every practice method up to task 9 placed it, so
  none of them ever picked up a tip -- they told the simulator the head was
  already holding teach tips, and it pipetted happily.
- **`Set Tip Type` does not pick tips up.** The workspace has 120
  `Load Tips` steps against 6 `Set Tip Type`, and all six set `None`.
- **Buffer tips** are named per reagent (`TipsBuff_01`) and ejected **back
  into their own box**, so the same tips serve the same buffer all run.
- **Disposable sample tips** come from `TipsDisp_1 ... X` with a counter
  `t += 1`, so a contaminated tip is never loaded twice, and are ejected to
  **waste at `Loc_36`** (Cyrus set that location aside on 2026-12-29).
- Pick the box with **`plateVariable`**, not by name: that is what lets a
  counter choose it, and it is what the workspace does 183 times.
- **The simulated head keeps its tips between runs.** Load without clearing
  first and the run dies with *"can not have an existing tip type"* -- a
  failure caused by the run before it, not by the method.

`tools/tipfix.py` builds all four steps with proven parameters, and
`methodcheck.py` refuses a method that gets any of it wrong.

### Save and close a method before generating the next

**Cyrus, 2026-12-29.** MM4 runs what is in its **tab**, not what is on disk.
After generating a method, save and close it in MM4 before generating
another, and look in MM4 to confirm the version is the one you mean. A
method that looks empty in the editor is almost always a stale tab rather
than an empty file -- all 29 generated methods read back with their steps
intact while MM4 was showing some of them empty.

The cheapest workaround when a run misbehaves for no reason: **write to a
filename MM4 has never opened**. A fresh name cannot have a stale tab.

### String Builder assigns strings; Expression does arithmetic

**Corrected by Cyrus's template, 2026-12-30.** Two commands, same three
parameters, different jobs:

| | |
| --- | --- |
| `Expression` | arithmetic. `#Loop#+1`. A string literal is refused, quoted or not. |
| `String Builder` | text, with `#variable#` interpolated. `TipsBuff_#cur_reagent#`. |

Cyrus also says `String Builder` is how a workspace **variable is created**:
assigning to a name that does not exist yet makes it. Untested here -- the
probe for it hit `ApplicationBlocked` -- but it would overturn what lesson 09
concluded from the remote API's `UnknownVariable`, which is true of the API
and false of MM4.

I had concluded the opposite of both of these from `Expression` alone --
that the platform could not hold a string status, and that a variable could
only be made by hand. The general shape of the error: **one command cannot
do a thing, therefore the platform cannot**, without looking for the command
that can.

### Concurrency is a workspace setting, not a step parameter

`Run Sub` with `WaitForExecution` False runs **sequentially anyway** when
the workspace says so:

```
Workspaces\<name>\WorkspaceSettings.config
  <RunConcurrentSubAsSequential>true</RunConcurrentSubAsSequential>
```

It does not appear on the command in the editor. A whole afternoon of
timing measurements in lesson 12 was spent on a parameter that was being
honoured and then overridden.

### The native commands worth knowing

From Cyrus's `Train_Agent_Concurrent_Await`, the best worked example of the
architecture in this workspace:

| | |
| --- | --- |
| `String Builder` | assign text, interpolate `#var#`, create a variable |
| `ListParser` | split a `+` list by index -- `SelectionVariableName` is the loop counter |
| `Begin Loop` / `Loop Until` | the counter is `VariableName`, the bound is `ValueVariable` |
| `If` / `Else If` / `Else` / `End If` | native conditionals |
| `Run Sub` + `FilenameVariable` | call a submethod whose **name was built at run time** |

That last one is what makes the whole design work: build
`...\Submethods\#Cur_VacProf##p#` and one step calls any slot's vacuum.
A variable's *name* cannot be built that way, though, which is why waiting
on `VacStatus#p#` needs a four-branch `If` chain instead.

### How to choose an output, when nobody has said

**Cyrus's rule, 2026-12-29.** The person asking can name the style they want
at the prompt, and then that is the answer. Where they have not -- a complex
request, or an explicit "let the agent decide" -- the choice is:

> **the most robust and verifiable combination that achieves the result.**

Not the cleverest, not the fewest steps. Two things, together:

- **Robust**: it still does the right thing when the input is not the easy
  case. This is why a plate picker beats a sample count: a count is right
  only when the samples fill the plate in order. It is why a worklist beats a
  native loop for a partial plate, since native pipetting moves whole
  columns. And it is why a VI built inside the method beats one pushed in
  from outside, which depends on something nobody can see from the method.
- **Verifiable**: when it has run, the log says what happened well enough to
  compare against what was asked. A step that leaves no trace cannot be
  checked, and on this platform an unchecked step is not a passing one --
  three separate things here report success while doing nothing or doing the
  wrong thing. Anything a script does should go through
  `app.OutputMsg`, for the same reason.

Where the two pull apart, prefer verifiable. A robust method that cannot be
checked is a method nobody can trust twice.

### Build the VI inside the method, and show the plate

**Cyrus's answer, task 9.** Two defaults to follow, both corrections to what
I first chose:

- **Generate a VI string in C# and pass it in as Data In**, rather than
  pushing one in with `SetVariable` from outside. The method then carries
  its own worklist, and nothing has to be set up in the editor first -- which
  matters because a workspace variable cannot be created from outside MM4.
  The workspace's own `GenerateVIs.cs` does the same.
- **Where no file or schema is supplied, show the operator the plate**, not a
  number. A count assumes the samples fill the plate in order.
  [`scripts/AGENT_PlateVI.cs`](scripts/AGENT_PlateVI.cs) shows A1-H12, returns
  the picks as a 0/1 string, builds the VI and sets it -- cherry-picking and
  sample-count assignment in one script.

### Portrait and landscape, the silent one

**Read from Cyrus, pinned in tests.** MM4 assigns **landscape**
(A01, A02 ... A12, B01). Most scientists assign **portrait**
(A01, B01 ... H01, A02). Position 2 of a 0/1 string is `A02` to MM4 and
`B01` to a person.

A portrait string used as a landscape one **is not an error**: it pipettes
the wrong wells and reports success. Always say which a string is.
`vistring.portrait_to_landscape` and `landscape_to_portrait` convert, and the
picker logs both readings so the picks can be checked against a list someone
brought with them.

### A zero volume turns a channel off

**Ran, task 9.** A VI string entry of `0` does not move that channel at all:
MM4 reported **24 channels**, not 96 with 72 zeros. So a partial plate is
expressible after all, which closes the limitation left open in lesson 07 --
the fix for "20 samples still moved 24 wells" is a worklist, not a native
loop.

### Check an inherited worktable before running

[`tools/methodcheck.py <parent.met>`](tools/methodcheck.py) reports every
plate a child needs that the parent does not place. The failure above is
visible on disk, so there is no reason to spend a run finding it.

## C# scripts

**Ran, task 8.** See [`lessons/09`](lessons/09-a-script-step.md) and
[`reference/script-api.md`](reference/script-api.md).

- `Run Script` (CommandId `d0c5a4f4-d8f0-496c-a957-3231fec42ea9`) takes one
  `Filename`, relative to the workspace's `Scripts` folder. The file holds a
  `public class MMScriptExecutor : IMMScriptExecutor` with
  `Execute(IMMApp app)`. MM4 **compiles it at run time**, so a mistake is a
  failing step, not a build error.
- **`app.OutputMsg(text, isError)` writes into the run log.** Use it for
  everything a script does, so the log is evidence instead of the script's
  own say-so, and `runlog.py --contains` can check it.
- **`app.IsExecuteMode`** tells Test from the real instrument. Use it in
  anything that moves.
- **A script can build the worktable at run time.** `AddPlateToWorktable`,
  `SetBarcode`, `GetBarcode`, `QueryPlateName` and
  `RemovePlateFromWorktable` all **Ran** against device `Lynx`, worktable
  `Left`. A deck does not have to be drawn in the editor first, which is what
  the four-plate design needs and what would let a user upload one. See
  [`reference/script-api.md`](reference/script-api.md).
- A script can **drive another MM4 instrument** (`GetMMServer*`).
  **Untested.**
- **A workspace variable cannot be created from outside MM4.** `SetVariable`
  answers `UnknownVariable`, and editing `WorkspaceVariables.config` by hand
  does nothing while the workspace is loaded. So **pass data to a script in a
  file, not a new variable**: a file in the Scripts folder can be written from
  outside, and `app.WorkspaceScriptsPath` finds it.
- **`GetVariableValue` throws** for an unknown name rather than returning
  null, which kills the run at that step. Catch it.
- A script's own thrown message comes back through `GetLastErrorMessage`, so
  it is worth writing one a person can act on.
- Lists follow Cyrus's convention -- `+` between entries, `&` for a skipped
  slot -- so positions survive an empty one.
  [`tools/initlist.py`](tools/initlist.py) reads and writes that form.

## An unsaved tab is a hard stop

**Ran, task 7.** When MM4 has an editor tab with unsaved changes, nothing can
be started remotely -- not even under a new filename. The remote API has no
open, save or close for a method
([`reference/remote-api.md`](reference/remote-api.md)), and MM4's document
tabs are not in the accessibility tree, so they cannot be clicked or keyed in
the background either. `ClearErrors()` does not help.

**When the starred tab is the one in front, an agent can clear it itself**:
the ribbon's Save button accepts a background click, unlike the document tabs.
If Save is greyed out there is nothing to save and the block is elsewhere.
**A starred tab that is not in front still needs a person**, since the tabs
refuse background clicks and are absent from the accessibility tree -- so
every tab has to be checked, not just the active one. Any plan
that assumes an agent runs this unattended has to account for that.

## The command reference is not the whole catalogue

**Read, task 6.** `reference/commands.md` was harvested from this workspace's
methods, so it holds only what somebody here has used. The help file's topic
list is the real catalogue: `Help Documentation\Commands\Core.chm` names
**nine core commands with no example in LO5042** -- `User Input`,
`Abort Method`, `Begin ForEach`, `Break`, `Exit method`, `Info`, `Run Exe`,
`Time past`, `Write To Output`. Check there before concluding MM4 cannot do
something.

## Reading the run log

**Ran.** `tools/runlog.py` parses `Output\<workspace>_<date>_<time>.log` into
runs and is what checks assert against. Use it rather than reading a log, and
never treat these as success:

- **`CommandCompleted`** is logged for a step that then fails -- seen on the NGS
  run, Completed and Failed a tenth of a second apart.
- **`MethodCompleted`** carries the failure text when a method fails.
- A **loop logs the same step index again** on each pass, so counting lines is
  not counting steps. `Run.passes_of(index)` counts passes.

Only `N of M method(s) completed successfully` with no `CommandFailed` counts,
and a log cut off before that line is a failure, not a pass.

## Open questions

Task 0 ran on 2026-12-29 and settled three of these; see
[`lessons/00-simulation-route.md`](lessons/00-simulation-route.md).

1. ~~Does MM4 open a method written by `tools/met.py`?~~ **Answered: yes**, for
   a method derived from an existing one *and* for one built from nothing
   (task 2). See [`lessons/03`](lessons/03-a-method-from-nothing.md).
2. ~~Does MM4's own save give that file back unchanged?~~ **Answered: yes**, in
   meaning, after `settle()`. Not in bytes, and the writer is not byte-faithful
   either; whether to make it so is open and nothing needs it yet.
3. ~~Does Test mode run with no instrument on the network?~~ **Answered: yes.**
   Nothing has to be initialized; closing the hardware dialog is enough.
4. ~~What does the run log record per step?~~ **Answered: enough.** Step index,
   command name, start/complete pair, and the device's own detail lines with the
   named location, resolved mm coordinates, tool offsets and motion profile.
   Still unseen: whether a pipetting step logs per-channel volumes to the same
   depth. Task 3 settles that.
5. ~~Can anything outside the GUI start a method in Test mode?~~ **Answered:
   yes**, done on 2026-12-29 with the result read back. Five conditions, all
   known and all checkable in advance.
   See [`lessons/01-remote-control.md`](lessons/01-remote-control.md).
6. ~~Should practice happen in LO5042 or in a workspace made for it?~~
   **Decided: LO5042**, because it opens, runs and has a complete deck, and a new
   workspace would need labware we do not have. Revisit if practice methods start
   getting in the way of real ones.
7. Does MM4 read the `type` attribute on a parameter value, or infer it?
10. Can `tools/met.py` write a worktable map with labware in it, for a method
    that genuinely needs plates, or must that be done in MM4's worktable
    editor? (Task 3.)
8. Does a `Run Sub` error name both files in the stack trace? (Task 7.)
9. What does the per-component `Sim` column in the hardware dialog do, and is it
   different from Test mode?


### Edit the workspace config files only while MM4 is closed

Found by losing the work, 2026-12-30. Both edits below were made while MM4
was running, and both were gone when it closed:

```
WorkspaceSettings.config    RunConcurrentSubAsSequential  false -> back to true
WorkspaceVariables.config   the deleted VacStatu3         -> back
```

MM4 holds its own copy of the workspace state and writes it out on exit, so
an edit made underneath it is overwritten rather than merged. `.met` files it
did not have open survived.

This is the third form of the same mechanism today: MM4's in-memory copy
beating the file on disk. The others were a run using a stale open tab, and
the editor showing a method as empty when the file had steps.

The upside is that editing while MM4 is **closed** needs no reload -- the
next launch reads the file.


### MM4 blames the step it choked on, not the step that is wrong

Cyrus, 2026-12-30: *"when you see a loop until or missing end if type
errors, usually means a loop wasn't closed or an end if is missing, but a
missing loop until could just mean a missing end if -- doesn't exactly
differentiate 100% of the time"*.

Every `If` needs an `End If`; every `Begin Loop` needs a `Loop Until`. When
one is missing, the error arrives **downstream**: an unclosed `If` swallows
the `Loop Until` after it, and MM4 reports a loop problem. Chasing the loop
is chasing a symptom.

`methodcheck.unbalanced` counts the two structures separately, follows the
nesting rather than just the totals, and names the **opener** -- adding, for
an unclosed `If`, that MM4 may report it on a later `Loop Until` instead.

The same misattribution bit for a different reason an hour earlier: a run
failed at the driver's `Loop Until` because a *submethod* three levels down
could not load. The step named in an MM4 error is where execution stopped,
which is not the same question as what is broken.

## MM4 runs the copy it has open, not the one on disk

Three runs were lost to this. Write a method to a filename MM4 has
open in a tab and MM4 keeps running the version in the tab. The log
shows steps that are not in the file, which reads as the generator
having failed when it did not. Nothing warns you.

So: **give each generated method a fresh name.** A short tag in the
filename costs nothing and makes every run unambiguous. Check what ran
rather than what was written -- if the log mentions a step the file does
not have, the file is not what ran.

## A location is not a plate

`Loc_26` is a deck position. `RPC_01` is the plate sitting on it.
`Move To Location` wants the first; `Aspirate` and `Dispense` want the
second. Give a Dispense a location and the error is

    Can not locate a top-most plate with either ...

which reads as the plate being missing from the worktable. It is not
missing; it was never a plate.

## The worktable travels with the method

A `.met` carries its own worktable map. A method generated from a
template inherits that template's deck, so a protocol naming
`Buffer_05` must start from a method whose worktable has
`Buffer_05` on it -- here, `NGS Multiple Column Types_GN.met`, which
carries all 43 pieces of labware.

## With concurrency on, shared hardware cannot be switched off locally

The vacuum pump serves all four stations. A submethod that turns its
station on, waits, then turns the pump off will end whatever other
slots are vacuuming -- silently, with their stations still open and
their statuses still Active. Nothing errors, and the plates are simply
under-processed.

The rule that falls out: **a submethod may switch on shared hardware
and switch off only what is its own.** Each sub turns the pump on
(idempotent) and its own station off; the driver turns the pump off
once, after waiting for every slot to go Idle.

The same reasoning says those final waits must not sit behind an If
chain. Inside the loop the branch picks the slot whose turn it is; at
the end all four must be waited on.

## A failed run leaves tips on the simulated head

The instrument starts empty. The simulator does not: a run that fails
with tips on leaves the head holding them, and the next method's
`Load Tips` fails with a message about an existing tip type that has
nothing to do with the new method. One `Set Tip Type(None)` at the top
of a generated method makes it startable from a dirty simulator and
costs nothing on the instrument. This is recovery, not tip handling --
loading and ejecting is still `Load Tips` / `Eject Tips`.

## An MM4 loop is do-while, so a bound of zero runs once

`Begin Loop` / `Loop Until` tests at the bottom. A bound of 0 does not
mean "skip"; it means one pass. Any loop whose bound is computed, and
can legitimately come out zero, needs an `If bound Matches 0` around it.

The failure is invisible: the phantom pass completes, the method
reports `result=Success`, and the structural checks pass because the
method is perfectly well formed. Only reading the emitted values shows
it.

A mask avoids the problem rather than guarding it: when the loop walks
a fixed range and each pass asks "is this mine?", a value nobody uses
is a pass where every slot sits out, which needs no special case.
Cyrus on the cost: *"sometimes we run loops where no action takes
place and that's ok as it costs fractions of a second, and in real
usage the vacuums hold us up the most"*.

## Count up and subtract; never step -1

Cyrus: *"we can't step -1 even if it accepts it"*. A descending sweep
is written as an ascending counter over the range, with the value
derived:

    Begin Loop pr = 0
        Expression  Cur_Prio = #PrioMax#-#pr#
        ...
    Loop Until pr >= PrioRange

`Expression` for the arithmetic, not `String Builder` -- the latter
would assign the nine characters `#PrioMax#-#pr#` had the variables not
existed, and the literal text where they do not interpolate.


## MM4's operators, and the ones it only looks like it has

    ==   !=   >   >=   Matches   Contains   Omits

`!=` is real and works on numbers. **`<>` is not**, and that is the
trap: an operator MM4 does not know is accepted without complaint and
evaluates **false on every pass**, so the branch simply never fires. A
whole run was lost to `<>`: every priority did every slot's work and
the method still reported `result=Success`. `commands.OPERATORS`
refuses anything off the list at build time.

An inequality can also be written as the Else of an equality, which is
what the driver does for the priority mask -- it keeps the positive
case the one spelled out. Either is fine; the point is that the
spelling has to be one MM4 knows.

`==`, `!=`, `>` and `>=` are **numeric**. A variable holding a non-numeric
marker -- `&` for a slot with no step left -- stops the method:

    The method variable 'Cur_Priority' with contents '&' can not be
    resolved as a numeric value for operator '=='

So a `Matches` test for the marker has to come before any numeric
comparison on the same variable. This one at least fails loudly, and
three steps later than the mistake.

## Continue is a Label plus a Go To Label

MM4 has neither Continue nor Break. A label at the **end** of a loop
body, immediately before its `Loop Until`, is a Continue: every jump
to it leaves the rest of the body unrun and the loop closes normally,
so anything after the loop -- a counter decrement, a tidy-up -- is
still reached. That reachability is the thing to check when adding a
jump.

    Label        id b373a8f8-2f99-4c10-aecc-1b9a9273f5f8   name in Data
    Go To Label  id e4119c3d-b767-4711-b7a6-068fa667c2fe   name in TargetLabel

Both ids are one character from commands that already exist --
`Comment` is `...aece`, `If` is `...4700` -- so a transcription slip
gives a method that loads and runs as something else. They were copied
from `Submethods\Initial Reagent Fill.met`, the only method in the
workspace that uses them; the ids are not text anywhere in MM4's own
files, so there is nothing else to copy them from.

## A loop over slots counts POSITIONS, not occupants

The emitted lists hold one field per plate position, with `&` where a
plate is empty -- `01+&+01+&` is plates 1 and 3. So a `p` loop bounded
by the number of live plates stops short the moment the deck has a
hole in it, and the plates past the hole do nothing at all. The method
reports Success; the structural checks pass; the only sign is that a
plate came out untouched.

Bound the loop by the slot count. The `&` guard inside already skips
the empty positions, which is the whole reason the marker is there.

A full deck hides this completely, so a deck with a gap belongs in the
test runs, not only a full one.

## Reusing a method name safely: stamp the build

MM4 runs the copy in its open editor tab, not the file on disk. So an
overwritten method can be run as the *old* one and report Success,
which is why generated methods used to get a fresh tag each time.

Stamp instead. The generator hashes the method's steps, writes the
hash to a `.stamp` beside the file, and makes the method's first step
a Comment that logs it. The runner compares what the log carries with
what is on disk, and refuses a result that does not match. A stale tab
then shows up in the first second rather than as a clean-looking run
of the wrong method.

Hash the steps, not the file: the vids are regenerated on every build,
so the bytes differ even when nothing does.

Checkpoint before overwriting, not after: the point of a checkpoint is
the state worth coming back to.

## Validate the protocol before the first movement

A fault in the inputs should stop the run at the init script, not nine
minutes in with tips on the head and a plate half processed. Check the
things that cannot be seen from the method's structure -- a vacuum
profile with no submethod, zero cycles, a volume of zero, a wells mask
that is not 96 characters -- and throw with every fault named, not
just the first.

Write the whole plan to the log there too. The per-step lines say what
is happening; only the plan says what was *meant* to happen, and that
is the one a person needs when a run ends badly.

Keep a deliberately broken fixture so the check is known to fire.
Choose a fault the generator cannot see -- zero cycles builds a
perfectly good method -- or the test proves the generator rather than
the script.

## Splitting a volume that will not fit in a tip

Put the pass loop **innermost**, inside the slot body and after the
tips, and bound it by that slot's own pass count. Passes are not like
cycles: cycles need a cross-slot maximum because the slots are
parallelised by step and have to stay in step; passes run back to back
on one plate with one set of tips and nothing waits on them, so a
maximum would only make a short slot sit through empty rounds.

Loading tips outside the pass loop is the reuse. Inside it, every
tipful costs a set of tips for a source and destination that have not
changed.

`Begin Loop` writes its counter's start value every time it is
reached, so re-entering the slot body resets the pass counter. That is
the EVO failure -- a split loop carrying a count from the plate before
-- and it is handled by MM4 rather than by anything written here.
Prove it anyway, with two plates whose pass counts are out of phase.

## A list with two dimensions

`List Parser` takes its delimiter as a parameter, so a value can carry
two: `+` between slots as everywhere else, and a second character
between the entries inside a slot. Parse the slot out first, then the
inner entry out of that. Pick a character the value itself cannot
contain -- a VI is digits, `;` and `,`, so `~` is safe and `,` is not.

## MM4 refuses a method at the wrong user level

`StartMethod` returns `MethodPermissionLevelNotUser` and **nothing
reaches the log** -- no MethodStarted, no error, nothing to read
afterwards. The method's own `UserPermission` property is the flag, and
a generated method inherits it from whatever template it copied. Check
the remote result string, not the log, when a run leaves no trace.

## Starting MM4 from cold

Three modal dialogs block every remote command with
`ApplicationBlocked`, `GetApplicationState` included: the
password-settings notice, the Log In box, and **Initialize Workspace
Hardware**. The state it reports while blocked still names the
workspace and the worktable, so it looks healthy. Close all three
before concluding anything about the connection.

## Check that a check checks

Three of ours were not, and all three had been quiet or noisy for days:
a CLI block above the functions it calls, so two checks never ran; a
false positive on every method ever built, so an exit code was always
1 and its output was ignored; and a log parser that could not see a
concurrent run whole -- MM4 logs a concurrent submethod as a top-level
`Process`, so a 48-transfer run read as one transfer. Run
every checker against a run that is known good **and** against one you
have deliberately broken, and make it name the first difference.

## Never open an MM4 dialog from the background

The background window tools cannot capture a modal MM4 dialog -- and
once one is up they cannot capture the main window either, so there is
no way to read it or dismiss it. The remote API keeps answering
normally, which makes it easy to miss that the GUI is wedged.

If a step needs the GUI, take the screen for it on purpose, do the
whole sequence while holding it, and give it back. If nobody is there
to approve that, defer the step and say so. Do not try it in the
background and hope.

## MM4 has no Open and no Save over the API

The full command list is on `MethodMgr4Client.MM4Client`; read it off
the DLL rather than guessing. Starting, stopping, variables, worktable
queries and state are all there. Opening a method in the editor and
making MM4 write one out are not, so check 5 needs a person once per
method shape -- and `tools/saveparity.py` makes everything after that
unattended.

Two things about that one trip: MM4's **Save As will not overwrite the
method it has open** -- the button stays disabled with no message, so
the copy needs another name -- and pasting into the field does not
enable it either.

## Split a volume evenly, in whole units of what the log reports

Cyrus, 2026-12-31: *"we should always aim for even splits"*. Full tips
first and a remainder is the right shape for **sample counts** and the
wrong one for **volumes**: it puts a last pass of 1 uL in a 1250 uL tip
whenever the volume is just over a tipful. An even split never does,
keeps every pass mid-range where the tip meters best, and uses the same
number of passes, so it costs nothing.

Two traps in the arithmetic:

- **Work in whole units of the log's resolution.** 2500 / 3 is
  833.333..., which no pipette delivers and which a log reporting 0.1
  uL cannot be checked against. Count in tenths.
- **Share the rounding out; do not dump it on the last pass.** That
  looks even and is not -- 12345 uL over 13 passes came to twelve of
  949.6 and one of 949.8. Divide the tenths, hand the remainder to the
  first few passes, and no two differ by more than one tenth while the
  total stays exact.

## Look for the native device before mimicking one

MM4 ships drivers for far more than this workspace configures:
`Libraries/Devices` holds a generic plate reader, several absorbance
readers, centrifuges, sealers, thermocyclers and Hamilton's SiLA
consumer and provider. Check there before inventing a stand-in, even
when the stand-in is the right answer in the end -- a mimic shaped like
the real driver's commands (OpenDoor, RunProtocol, WaitReady) is one
submethod away from the real thing, and a mimic shaped like a guess is
a rewrite.

A driver on disk yields **no commands** until a device is in the
workspace: MM4 names each command after the component that owns it, so
the command list follows the configuration, not the install.

## Compile the script before deploying it, and call it to check it

A C# mistake in a workspace script used to surface only when a running
method reached its first `Run Script` -- after real work had been done,
and only with MM4 open. Neither is necessary:

- **Compile it** with `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`
  against `MMScriptObjects.dll` and `MethodManager.Core.dll` from MM4's
  install folder. `tools/scriptcheck.py`. Use that csc, not a newer
  Roslyn: a script that compiles under C# 8 here and not under MM4's
  compiler is a check that passes and a run that fails.
- **Run its arithmetic** by compiling it and calling its private methods
  by reflection from a small probe, resolving MM4's assemblies from the
  install folder with an `AssemblyResolve` handler.
  `tools/csharp_oracle.py`. That is how to prove a C# generator and its
  Python twin agree without a run. A second copy of the arithmetic
  written to be testable is the thing that drifts.

## Move Plate moves the top-most plate

MM4's own words. `_plateNumber` does not select within a stack -- it is
1 in all 28 examples in this workspace. A plate under another has to be
de-stacked to a parking location first. Give each slot its own park: a
shared one is a resource two slots can want at once.

## Check a temporal claim with timestamps, not ordering

"B happened while A was still running" is not "A started, then B
started". A fully serialised run satisfies every ordering assertion.
`runlog.timeline(run, pattern)` returns `(time, line)` pairs so the
claim can be put the way it is meant: B's timestamp falls between A's
start and A's finish.

## A Comment never interpolates

`#Cur_Pass#` inside a Comment reaches the log as the literal text
`#Cur_Pass#`. Every run in this repository has done that since task 11;
it was simply not noticed, because the checks read the script's own
`OutputMsg` lines and MM4's per-channel volumes rather than comment
text.

So a Comment is a **landmark**, not a report. Write the static part so
it can be found (`AGENT prep `, `-> reader `) and put anything with a
value in it through the script's `OutputMsg`, which does interpolate
because the script builds the string itself.

## Move Plate needs BOTH ends named the same way

`_destinationByLocation` has a twin, `_sourceByLocation`, and the
example in this workspace sets only the destination one. Copying the
example faithfully therefore produces a step that reads
`_sourceVariable` as a **plate** name and fails with

    The source plate 'Loc_38' can not be located on the Worktable

which reads as though the location is missing, when in fact the
location was being asked for as a plate. Set both.

A lesson about copying examples, not about grippers: the parameters a
working step *omits* are as much a part of what it does as the ones it
sets, and an omitted boolean is a default that may not be the one the
new use needs.

## MM4 runs the tab, not the file -- and running a method opens a tab

The stamp in lesson 09 exists for this, and on 2026-12-31 it earned its
keep four times over. Two halves, and the second is the one that bites:

- MM4 executes the copy in its open editor tab, so a method edited on
  disk while a tab is open runs as the tab.
- **Running a method opens that tab.** So the *second* run of a name
  runs the first run's copy, with no editing and nobody touching the
  GUI.

Until a tab can be closed without the GUI, it is a fresh name per run,
or close the tab.

**The runner now refuses rather than reports.** The method logs its
stamp as its first step, so the mismatch is visible within a second or
two; `mm4_remote_run.ps1` watches the log from the moment it starts
the method and, on a mismatch, stops it there. Reporting afterwards
was not enough -- the wrong method had already done ninety seconds of
work on the deck, and the warning sat four lines above a `| tail -3`
through four failed runs and an hour of bisecting.

Two things that makes clear:

- **Read the whole of a runner's output.** A guard that reports into a
  stream nobody reads is not a guard.
- **A guard that can act should act.** The difference between
  "reported at the end" and "stopped at the start" is the difference
  between a note and a guard.

**A run stopped part-way leaves the instrument as it was**, and MM4
remembers across runs: the next one fails at its first `Load Tips`
with *"can not have an existing tip type"*, which says nothing about
what caused it. Any deliberate stop needs a tidy after it --
`examples/tidy.py` builds one that ejects and turns the pump off, and
is safe to run when there is nothing to tidy. Cyrus's rule that every
method ends initialised has a corollary: a method that is *stopped*
has no end, so the tidy has to be a method of its own.

## A submethod has no variables of its own

MM4 variables are the workspace's. A concurrent submethod shares every
one of them with the method that started it, and the caller keeps
running -- that is the point of starting it concurrently.

So a sub that writes a variable at entry and reads it after a wait is
reading whatever the caller wrote in between. Both read subs reported
the same plate this way. Write a shared variable **immediately before**
the step that reads it, and give each writer a name of its own so there
is nothing to race over.


## Leave the Methods folder reviewable

Training leaves a trail: a probe per question, and a method per run
whenever a new name is what dodges the stale tab. By the end of task
13 `Methods/` held 74 methods and 140 submethods, of which 22 and 36
were worth keeping. Cyrus, 2026-12-31:

> if we have a checkpoints folder with major changes, its ok to have
> copies as we can see differences we can learn but if its minor
> changes id rather not have a method every time as its too hard for
> a human to keep track of for review

A copy is fine; a copy in the way is not. The folder a person opens
should hold one method per thing that exists, and copies belong under
`Methods/Checkpoints/`. `tools/tidy_workspace.py` moves the one-offs
there -- it reports by default and needs `--move`, and it never
deletes. Run it at the end of a task, not at the end of a week.

The deeper fix is to stop making them: a new name per run is only
needed while a tab is open on the old one, so closing the tab is what
keeps one method to one name.


## Closing a tab needs the screen; nothing else does

`Ctrl+F4` closes MM4's active method tab, and pressing it repeatedly
empties the strip. There is no background route for it: MM4's tab
strip is custom-drawn, so it is not in the accessibility tree, a
background click there is refused because it would pull MM4 to the
front, and `ctrl+F4` has no background key route either. MM4 has a
ribbon rather than a menu bar, so there is no menu command to call.

So it is the one step that costs a person's screen, and it has to be
asked for. That settles the workflow:

- **During a task**, a fresh name per run. Tabs pile up; that is fine.
- **At the end of a task**, `tools/tidy_workspace.py --move` sweeps
  the copies into `Checkpoints/`, and one sweep of `Ctrl+F4` with the
  screen borrowed empties the tab strip.
- **Then the canonical name runs from disk again** -- confirmed
  2026-12-31: with every tab closed, `AGENT Task11 Driver.met` built
  as `d8f8c949`, ran, reported the matching stamp, `result=Success`,
  and `task13_check.py` returned `ok`.

Worth knowing: running a method opens its tab, so even that
confirming run leaves one behind. The tab strip is empty only until
the next run.


## A labware definition's name is not its geometry

`User.Labware.config` in the workspace holds 27 definitions. One of
them is called **`96 DWP 2200uL Plate`** and carries these numbers:

    Height 14.2   WellDepth 10.67   StackHeight 13
    wells circular 6.86 mm, FlatBottom, GripperZOffset 0

Those are character for character the default `96 Well Plate`. It is a
renamed copy nobody edited. A real 2.2 mL deep-well plate is about
42 mm tall, so picking this one by its name tells MM4 the plate is
28 mm shorter than it is and the head drives that far too low.

The genuine deep-well definition in the same file is
**`Abgene Storage 96 DWP`**: Height 42.3, WellDepth 38.5, StackHeight
41.65, square V-bottom wells 8.25 mm, TaperHeight 6.5,
GripperZOffset 20.

So: **read the numbers, never the name.** Before using any definition,
compare its Height and WellDepth against the default shallow plate
(14.2 / 10.67) and against what the labware physically is. A
definition that matches the default exactly, under a name that says
otherwise, is an unedited copy rather than a measurement. The same
caution already applies to `DDX-96-1250F`, whose heights are
estimates.


## One destination well, one channel

A 96-channel head puts channel (i, j) over well (i, j). A destination
that is a single well can be reached by exactly one channel, and
masking does not change that -- turning channels off does not move
their liquid sideways.

So **pooling into one well is serial**, however many picks there are.
Channels cooperate only when they can all reach the destination:

- a trough or reservoir, which sits under the whole head, or
- several pools at once, one per row, which is parallel *across*
  pools rather than within one.

`rowOffset` and `columnOffset` are what let a single channel reach a
source outside its own row and column: channel (i, j) addresses well
(i + rowOffset, j + columnOffset). `MMHardware.dll` carries both pairs
plus `xOffset`/`yOffset` in millimetres, and every transfer logs
`column/row offset (c, r)`.

## A pool rises, so the dispense height has to

A fixed dispense height is wrong by the third pick. Work the height
out from what is *already* in the well -- before the pick, not after
-- and add a clearance. The height is a cube root inside a V-bottom's
taper and linear above it, so the first hundred microlitres buy far
more height than the next hundred.

The exception is mixing, which is supposed to enter the liquid. Mix
below the pool volume so the tip stays submerged for the whole
stroke, and do it with the last pick's tip before ejecting.

And note what MM4 cannot tell you: **the labware file stores no
maximum volume.** Every definition in this workspace leaves the field
out, so a capacity check has to come from the dimensions.
