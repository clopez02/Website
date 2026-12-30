# Lesson 01 -- driving MM4 from outside the GUI

Run on 2026-12-29, straight after
[lesson 00](00-simulation-route.md), on Cyrus's PC with MM4 1.4.9557.23773 and
workspace LO5042. Cyrus approved turning the TCP server on. Tags are the
playbook's: **Ran**, **Read**, **Untested**.

This answers open question 5. **A method can be started from outside the GUI,
in Test mode, and its result read back.** It was done at 12:16 on 2026-12-29,
and the method that ran was one `tools/met.py` had written.

## Turning the server on

**Ran.** `C:\ProgramData\MethodManager4\methodmanager.server.config`, backed up
first as `methodmanager.server.config.pre-tcp-20261229`:

```xml
<Simple name="TcpServerEnabled" value="True" />
<Simple name="TcpServerAddress" value="127.0.0.1" />
<Simple name="TcpServerPort" value="47000" />
```

`TcpServerAddress` is the bind address and it honours `127.0.0.1`, so the server
can be kept off the network entirely. That is how it is set here, and it is how
it should stay on any machine where the agent does not need to reach MM4 from
another host.

MM4 reads this file **at startup only**; the running instance had to be
restarted. It then logs the one line that confirms it:

```
12/29/2026 12:01:04.3 The command server is monitoring the workspace 'LO5042' and is available on 127.0.0.1/47000
```

When the server is off, the startup line is `The remote server is not
configured` instead. Those two lines are the quickest way to tell which state a
machine is in.

## Do not hand-roll the protocol

**Ran.** `MethodMgr4Client.dll`, beside the executable, is a plain .NET assembly
that can be loaded and called directly -- from PowerShell in about ten lines.
`MM4Client` exposes one method per command with ordinary arguments, so there is
no reason to write a JSON client by hand, and every reason not to: the vendor's
client is the definition of the wire format.

For the record, the wire message is a JSON `MM4InteropCommand` with four
properties -- `Command`, `ItemName`, `ItemValue`, `Password` -- and the reply is
an `MM4InteropResponse` carrying `Error`, `ApplicationState`, `MethodState`,
`LastMethodResult`, `Item` and `Result`.

**Ran.** The real `MM4RemoteCommand` values, read from the assembly rather than
guessed (the playbook warned against the guess, rightly):

| | | | |
| --- | --- | --- | --- |
| 0 Unknown | 7 GetVariable | 14 InitializeHardware | 21 StartMethodAtStep |
| 1 StartMethod | 8 VariableWatch | 15 ConnectHardware | 22 StartMethodSingleStep |
| 2 StopMethod | 9 MethodWatch | 16 ClearErrors | 23 GetWorktablePersistModeOn |
| 3 GetMethodState | 10 GetInput | 17 StartScheduledMethod | 24 SetWorktablePersistModeOn |
| 4 GetLastMethodResult | 11 QueryWorktablePlate | 18 GetLastErrorMessage | 25 GetProcessPausedFormActive |
| 5 GetApplicationState | 12 QueryWorktableBarcode | 19 GetExecuteMode | 26 CloseActiveProcessPausedForm |
| 6 SetVariable | 13 QueryWorktableLocation | 20 SetExecuteMode | 27 PauseMethod |

`Connect` takes `(serverAddr, serverPort, clientAddr, notificationPort,
password, out error)`. The notification port is a second socket the client
*listens* on, for MM4's method-complete and variable-changed callbacks.

## Test mode, remotely

**Ran.** This is the important one.

```
SetExecuteMode(false): OK
GetExecuteMode:        OK  executeMode=False
GetApplicationState:   OK  state=WorkspaceLoaded, SimulationMode
```

`SetExecuteMode(false)` puts MM4 in Test mode and `GetApplicationState` then
reports `SimulationMode`. `ApplicationState` is a **flags** enum, so an agent
can read the mode back from a different field than the one it set, which is
exactly the independent confirmation a safety check wants.

> **The rule for every script in this repo:** read `GetApplicationState`, refuse
> to call `StartMethod` unless `SimulationMode` is present, and never call
> `SetExecuteMode(true)` -- `true` is Execute mode, the real instrument.
>
> `scratchpad/mm4_remote_run.ps1` does the first two. Nothing here has ever
> called `SetExecuteMode(true)`.

## What a remote start needs

**Ran.** Four conditions, each learned from the error it produced.

1. **The method must exist**, by a path relative to the workspace's `Methods`
   folder. `StartMethod("ThisMethodDoesNotExist.met")` returns `UnknownMethod`,
   and the log names the full path it tried.

2. **The method's `UserPermission` property must be `True`.** It is a boolean,
   not a level name, and in this workspace 50 of 51 methods have it `False`.
   Starting one of those returns `MethodPermissionLevelNotUser`. This is a
   property `tools/met.py` already reads and writes, so a method the agent means
   to drive remotely must be written with it set.

3. **The method's labware must resolve**, as for any open. A method that fails
   resource validation also reports `UnknownMethod`, which is **misleading** --
   the file was found and rejected. The workspace log is the only place that
   says which it was.

4. **MM4's own login level must be accepted.** The remote API wants level
   `User`, and MM4 auto-grants Administrator from the Windows account
   (lesson 00), so `StartMethod` returned `PermissionLevelNotUser` -- note the
   name, distinct from the `MethodPermissionLevelNotUser` of condition 2.
   `EnableAllUserLevels` in `methodmanager.server.config` is the switch, set to
   `True` with Cyrus's approval on 2026-12-29. MM4 has to be restarted for it.

5. **No modal dialog may be open.** See the hazard below. In practice this means
   closing the Initialize Workspace Hardware dialog that every workspace open
   raises, before any remote command.

## It works

**Ran, 2026-12-29 12:16.** With all five satisfied:

```
SetExecuteMode(false): OK
GetApplicationState:   OK  state=WorkspaceLoaded, SimulationMode
StartMethod('AGENT Reagent Drain user.met'): OK
GetLastMethodResult:   OK  method='AGENT Reagent Drain user.met'  result=Success
```

and in the workspace log:

```
12/29/2026 12:16:22.2 Process 'AGENT Reagent Drain user.met' MethodStarted
...
12/29/2026 12:16:23.1 Process 'AGENT Reagent Drain user.met' MethodCompleted
1 of 1 method(s) completed successfully.
  Concurrent method 'Main' (Main) started at 12/29/2026 12:16:22.1 and finished at 12/29/2026 12:16:23.1
```

One second, eleven steps, no instrument, no click. **The whole loop the task
ladder needs -- write a method, start it, read back whether it worked -- is
closed.**

`GetLastMethodResult` returns `Success` here and `None` when nothing has run,
so it is the programmatic equivalent of the log's
`N of M method(s) completed successfully`. Prefer it over `GetMethodState`,
which was already back to `NoActiveMethod` three seconds later -- a short method
can finish before the first poll, so polling for "running" is a race.

**Ran.** Loop iterations are visible in the log as **repeated step indices**:
this method's first loop logged steps 1, 2, 3, 4 and then 1, 2, 3, 4 again. A
check for task 4 can count passes that way without the method announcing them.

## The hazard: a modal dialog deadlocks the remote API

**Ran, and the most important thing in this lesson.** A remote `StartMethod`
for a method that fails resource validation made MM4 raise a modal
**Worktable Resource Map Errors** window on the PC. The remote call did not
return an error -- it **did not return at all**, for over two minutes, until the
dialog was dismissed by hand. Then the reply arrived.

MM4's command server answers on the UI thread. Anything modal stops it dead.

There is a way to see it coming: while a dialog is up, `GetApplicationState`
reports **`ApplicationBlocked`** in its flags, and every command returns the
`ApplicationBlocked` error rather than hanging -- the hang is specific to the
command that *causes* the dialog.

So the contract for any unattended script is:

- Check `GetApplicationState` for `ApplicationBlocked` **before** starting, and
  stop if it is set.
- Put a timeout on every call. The vendor client does not appear to.
- `GetProcessPausedFormActive` / `CloseActiveProcessPausedForm` handle MM4's own
  process-paused form, but **not** dialogs like this one, which stayed up and
  reported `pausedForm=False` throughout.
- Prefer validating a method by opening it with `tools/met.py` and checking its
  labware ids against the workspace configs first. Cheaper than deadlocking.

## A second missing tip box

**Ran.** `Archive\test 2.met` fails to load for a tip box that is *not* the one
fixed on 2026-12-29:

```
Labware category 'Tipbox' named 'DDX-96-1250NF' (Id f56a45c8-bc7a-4a3e-82af-2cfecebea2f7)
```

`NF` where the other was `F`: the non-filtered version of the same box. Only an
archived method references it, which is why the earlier sweep over live methods
and worktables came back clean. It belongs on the list Cyrus is sourcing from
Dynamic Devices, and `MACHINE.md` now records it.

## A file written by met.py

**Ran.** `AGENT Reagent Drain user.met` was written by `tools/met.py` from
`Reagent Drain.met` with `Name` and `UserPermission` changed. MM4 loaded it,
resolved its worktable resource map, ran all eleven steps including both loops,
and reported `Success`.

So **MM4 runs a method this writer produced.** That is most of open question 1,
and it was not the point of this lesson, which makes it better evidence than a
test designed to pass. What task 1 still owes: opening it in the editor and
saving it from MM4, to see whether the file comes back unchanged.

That file is in the LO5042 workspace, not in this repo. Delete it when task 1
supersedes it.

## What this settles

| Open question | Answer |
| --- | --- |
| 5. Can anything outside the GUI start a method in Test mode? | **Yes.** Done, with the result read back. Five conditions, all known and all checkable in advance. |
