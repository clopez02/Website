# The MM4 remote API

Every command `MethodMgr4Client.dll`'s `MM4Client` class offers, read from the
assembly on 2026-12-29 (MM4 1.4.9557.23773). Out-parameters are marked `&`.
Tags are the playbook's: **Ran** means used successfully here.

Connect with `Connect(addr, 47000, addr, 47001, <key>, out error)`. The key is
not in this repo; ask Cyrus, or read it from the password box in the DLL's own
demo form.

## Running a method

| Command | |
| --- | --- |
| `StartMethod(name)` | **Ran.** Name is relative to the workspace's `Methods` folder. |
| `StartMethodAtStep(name, stepIndex)` | **Untested.** Starts part-way in. |
| `StartMethodSingleStep(name, stepIndex)` | **Untested.** One step only -- likely the cheapest way to probe a single command's behaviour. |
| `StartScheduledMethod(name, param)` | **Untested.** |
| `StopMethod()` | **Ran.** Returns `ApplicationError` on an error-paused method and does nothing; see the playbook. |
| `PauseMethod()` | **Untested.** |
| `GetMethodState(out name, out state)` | **Ran.** `NoActiveMethod`, `Busy`, `ErrorPaused`. Already `NoActiveMethod` seconds after a short run, so polling for "running" is a race. |
| `GetLastMethodResult(out name, out result)` | **Ran.** For a submethod the name holds **both** files: `Submethods\Sub.met[3] , Parent.met[2]`. Do not trust it alone as proof a run happened -- see the playbook. |
| `MethodWatch(bool)` | **Untested.** With the `OnMethodComplete` / `OnMethodPausedOrError` events, a push alternative to polling. |

## Errors

| Command | |
| --- | --- |
| `GetLastError(out error)` | **Untested.** |
| `GetLastErrorMessage(out message)` | **Ran.** Text of the last error, so a failure can be reported without parsing the log. |
| `ClearErrors()` | **Untested.** |
| `GetProcessPausedFormActive(out active, out continue, out retry)` | **Ran.** |
| `CloseActiveProcessPausedForm(continue, retry)` | **Ran.** `($false, $false)` is the remote Quit All and is the only thing that clears an error pause. |

## Variables

| Command | |
| --- | --- |
| `SetVariable(name, value)` | **Ran.** How a VI string reaches a method without any C#. |
| `GetVariable(name, out value)` | **Ran.** Reads a workspace variable after a run, which makes a one-step probe method a complete experiment. |
| `VariableWatch(name, bool)` | **Untested.** With `OnVariableChanged`, lets an outside agent follow a running method. |

## Worktable

| Command | |
| --- | --- |
| `QueryWorktablePlate(worktable, plateName, out results)` | **Untested.** |
| `QueryWorktableLocation(worktable, locationName, out results)` | **Untested.** |
| `QueryWorktableBarcode(worktable, barcode, out results)` | **Untested.** |
| `GetWorktablePersistModeOn(out on)` / `SetWorktablePersistModeOn(on)` | **Untested.** The status bar shows `Worktable: Persist`. |

## Application

| Command | |
| --- | --- |
| `GetApplicationState(out state, out workspace, out worktables)` | **Ran.** `WorkspaceLoaded`, `SimulationMode`, `ApplicationBlocked`. |
| `GetExecuteMode(out mode)` / `SetExecuteMode(mode)` | **Ran.** `false` is Test mode. **Never pass `true`**: that is the real instrument. |
| `InitializeHardware()` / `ConnectHardware()` | **Not to be used here.** No instrument on this network. |
| `GetInput(name, out active)` | **Untested.** A digital input on the machine. |

## What is not there

**There is no command to open, save or close a method in the editor.** That
matters: an editor tab with unsaved changes blocks every remote start (see the
playbook), and nothing in this list can clear it. Only a person at the machine
can, which is a hard limit on unattended running.
