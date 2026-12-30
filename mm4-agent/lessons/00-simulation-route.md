# Lesson 00 -- the simulation route

Run on 2026-12-29 on Cyrus's PC, in MM4 1.4.9557.23773, workspace LO5042, with
no instrument on the network. Tags are the playbook's: **Ran**, **Read**,
**Untested**.

The question task 0 had to answer was whether a method can be run without an
instrument and whether the run log says enough to check the run. Both answers
are yes.

## Opening the workspace with no hardware

**Ran.** MM4 opens LO5042 and loads every device module with nothing on the
network. On open it raises an **Initialize Workspace Hardware** dialog listing
the nine components (ZL, BarCodeZAxis, YL, XL, Gripper, VVP96, DDI_IO,
AutoFill_1, SR710, LightTower) with columns Connected, Initialized and **Sim**.
Here every row read `Connected: No` and `Sim: False`.

Closing that dialog without connecting anything is enough. The workspace stays
loaded, the status bar reads `Devices: Error(s)`, and methods still open and
run. **Nothing has to be initialized to run in Test mode.**

The `Sim` column is worth noting and is **Untested**: it suggests a component
can be put in simulation individually, which is not the same thing as Test mode.

## The missing tip box is fixed

**Ran.** `NGS Multiple Column Types_GN.met` now opens with no resource-validation
error -- 620 steps in the editor -- where on 2026-12-29 at 10:58 it was refused
outright. The workspace log confirms the placeholder resolves end to end:

```
The pipette tool 'VVP96' has mandrel type 'LV' and can load the following tip types:
  Tip type 'Teach96_DDX', loading depth 7.0 mm, Id: 0b290ecb-dcf2-4ea1-992d-f8249338a964.
  Tip type 'Positive_Pressure_Manifold', loading depth 8.0 mm, Id: 58d246b1-528b-413b-9ebb-c55d12c155e...
  Tip type 'DDX-96-1250F', loading depth 26.0 mm, Id: c9792d9f-0000-4000-8000-c9afde1f204b.
```

That last line is ours. It proves the definition is well formed and reachable by
the tool. It does **not** make the geometry right: the height, stack height and
26 mm loading depth are still estimates, and the warning in `MACHINE.md` stands.

## Test mode

**Ran.** Test mode is one ribbon button, `To Test Mode`, in the Runtime group.
It toggles -- the button becomes `To Execute Mode` -- and the status bar changes
from `Mode: Execute` to `Mode: Test`. In Test mode the `Initialize Hardware...`
and `Show Worktables` buttons drop out of the Runtime group, which is the
clearest sign that no hardware is wanted.

**Ran.** `Start` then runs the method with no instrument present. Steps execute
in order and complete in about 0.1 s each.

## What the run log records

**Ran.** The workspace log is `Output\<workspace>_<date>_<time>.log`, one file
per MM4 session, appended to as methods run. Per step it records the step
**index**, the command name, and a Started/Completed pair at 0.1 s resolution.
Between them the device writes its own detail lines, which is where the useful
numbers are:

```
12/29/2026 11:53:57.3 Process 'NGS Multiple Column Types_GN.met' MethodStarted
12/29/2026 11:53:57.4 Process 'NGS Multiple Column Types_GN.met'[1] 'Move Axis' CommandStarted
12/29/2026 11:53:57.5 [Lynx.Move Axis] Move axes: 'BarCodeZAxis' to 0.00 mm
12/29/2026 11:53:57.5 [Lynx.Move Axis] Time to complete: 0 s.
12/29/2026 11:53:57.5 Process 'NGS Multiple Column Types_GN.met'[1] 'Move Axis' CommandCompleted
12/29/2026 11:53:57.5 Process 'NGS Multiple Column Types_GN.met'[2] 'Move To Location(VVP96)' CommandStarted
12/29/2026 11:53:57.6 [Lynx.Move To Location(VVP96).VVP96] Location 'Loc_66' with X/Y offsets 0.00 mm / 0.00 mm.
12/29/2026 11:53:57.6 [Lynx.Move To Location(VVP96).VVP96] Location coords: -1471.86 mm, -530.96 mm, -220.00 mm.
12/29/2026 11:53:57.6 [Lynx.Move To Location(VVP96).VVP96] Tool X/Y location offsets: 14.38 mm, 11.24 mm.
12/29/2026 11:53:57.6 [Lynx.Move To Location(VVP96).VVP96] Initial robot X/Y/ZStart/ZEnd coordinates: -1486.24 mm, -519.72 mm, 0.00 mm, 0.00 mm, using motion profile 'Fast Speed'.
```

So a Test-mode run reports the **named location, the resolved coordinates in mm,
the tool offsets and the motion profile** -- not merely that a step ran. That is
enough to check a move against an expected result by script, which is what
every task on the ladder depends on. It answers open question 4 in the
affirmative.

**Untested:** whether a pipetting step logs per-channel volumes to the same
depth. No aspirate or dispense was reached in this run. Task 3 settles it, and
if it does not, `IMMApp.OutputMsg` from a `Run Script` step is the fallback,
because it writes into this same log.

## Scripts really run in Test mode

**Ran.** `Run Script` is **not** stubbed out in Test mode. Step 4 of this method
runs `UserInput.cs`, and the script put up its own *Select worklist* dialog and
waited. Test mode suppresses motion, not C#.

Two consequences for the agent. First, **a Test-mode run is not automatically
unattended**: a script can block on a dialog forever. Second, anything a script
does outside MM4 -- writing a file, calling a network service -- happens for
real. Read a `Run Script` step before running a method that has one.

## The error contract

**Ran.** Cancelling that dialog produced a **Method Error** window carrying the
whole diagnosis:

```
1 methods stopped.
The method process is not recoverable.

Method 'NGS Multiple Column Types_GN' had an error in line 4, 'Run Script'
A C# script 'UserInput.cs' encountered an error.

C# script 'UserInput.cs': Selection Aborted

Method stack trace:
NGS Multiple Column Types_GN.met[4]

There are no Continue options available.
Select [Quit All] to terminate the entire run.
```

Its buttons are Open, Clipboard, Continue and Quit All. **Continue was greyed
out**, so a method can declare per-error recovery options and this one had none.
The stack trace is per method, so an error inside a `Run Sub` should name both
files -- **Untested**, and task 7 will show it.

**Ran.** The same thing lands in the log, with a run summary at the end:

```
...[4] 'Run Script' CommandFailed, A C# script 'UserInput.cs' encountered an error.
Method 'NGS Multiple Column Types_GN' had an error in line 4, 'Run Script' [C# script 'UserInput.cs': Selection Aborted]
Process 'NGS Multiple Column Types_GN.met' MethodCompleted, A C# script 'UserInput.cs' encountered an error.
0 of 1 method(s) completed successfully.
  Concurrent method 'Main' (Main) started at 12/29/2026 11:53:57.2 and terminated at 12/29/2026 11:54:25.0
    Terminate reason:CommandError
    Command 'Run Script', line 4, was interrupted due to Selection Aborted
```

`N of M method(s) completed successfully` is the line a check should assert on,
and `MethodCompleted` carries the failure text rather than meaning success --
a trap worth writing down. Note also that **`CommandCompleted` is logged
immediately before `CommandFailed` for the same step**, so completion of a step
means nothing on its own.

## Logging in

**Ran.** MM4 starts at user level `User` and shows a **Log In** dialog offering a
higher level (Manager, Administrator) with a password box. It was not used and
no password was typed. MM4 raised the level by itself and logged why:

```
12/29/2026 11:51:36.9 Administrator access granted, the current Windows User is [cyrus]
```

That is a Windows-account grant, not a password. It followed a warning --
*"Password settings could not be located and will revert to default values.
Please change them using Windows Admin Privileges"* -- so this install has no
password file yet, and on a machine that does, the level may well not be given
away. An agent should not assume Administrator.

## The remote server

**Ran.** Startup logs `The remote server is not configured`, matching
`TcpServerEnabled = False` in `C:\ProgramData\MethodManager4\methodmanager.server.config`.
That file also holds the per-login setting Cyrus remembered:

```xml
<Simple name="TcpServerEnabled" value="False" />
<Simple name="TcpServerPort" value="47000" />
<Simple name="EnableAllUserLevels" value="False" />
<Simple name="ResponseDelayMS" value="0" />
```

`EnableAllUserLevels` is the switch that decides whether the remote API accepts
anything other than the one user level it defaults to. Turning either of these
on edits a vendor file and opens a listening socket, so it waits for Cyrus's
word. **Open question 5 -- can anything outside the GUI start a Test-mode run --
is therefore still unanswered**, and nothing here starts a method.

## Driving the GUI

**Ran.** MM4's ribbon dropdowns (`Open...`, the application menu) only accept
real mouse input, so they cannot be clicked in the background. Everything else
tried here -- ribbon buttons including `To Test Mode` and `Start`, dialog
buttons, reading the Output pane -- works in the background against the window.
So the screen is needed for opening a file and little else.

## Material we have not read yet

**Ran.** `C:\MethodManager4\Help\Training Slides & Help Documents\` holds
`MM4 User Manual.pdf`, `Lynx User Manual.pdf`, four command help files
(`Core.chm`, `Gripper.chm`, `VVP-Pipettor.chm`, `MMScriptObjects_Help.chm`,
plus two script/interop helps) and ten training decks, including
`Day 2 - Method Development.pptx`, `Day 3 - Method Optimization.pptx` and
`C# Data Management.pptx`. Cyrus pointed at these on 2026-12-29. They are the
best grounding available for the command vocabulary and should be mined before
guessing at a parameter -- but deliberately not all at once.

## What this settles

| Open question | Answer |
| --- | --- |
| 3. Does Test mode run with no instrument? | **Yes.** No initialization needed. |
| 4. What does the log record per step? | Step index, command, start/complete, and device detail with named locations, mm coordinates and motion profile. Per-channel volumes still unseen. |
| 5. Can anything outside the GUI start a run? | **Still open.** The TCP server is off and turning it on is Cyrus's call. |
| 6. LO5042 or a practice workspace? | **Use LO5042 for now.** It opens, runs and has a complete deck; a new workspace would need labware we do not have. Revisit if practice methods start colliding with real ones. |
