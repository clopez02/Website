# 14 -- What runs without a person, and what cannot

Cyrus, 2026-12-31: *"eventually with all these functions, we need to
make sure we can get to a solution or set of questions/clarifications
without user intervention"*.

So this is the audit: of everything the MM4 agent does, what can run
unattended, what cannot, and what the agent should do when it meets
the difference. The answer is not "all of it", and the useful part is
knowing exactly where the line is.

## The remote API's whole vocabulary

Read off `MethodMgr4Client.MM4Client`, so this is the list and not a
summary of one:

    ClearErrors              GetProcessPausedFormActive  SetExecuteMode
    CloseActiveProcessPausedForm  GetVariable            SetVariable
    Connect / Disconnect     GetWorktablePersistModeOn   SetWorktablePersistModeOn
    ConnectHardware          InitializeHardware          StartMethod
    GetApplicationState      MethodWatch                 StartMethodAtStep
    GetExecuteMode           PauseMethod                 StartMethodSingleStep
    GetInput                 QueryWorktableBarcode       StartScheduledMethod
    GetLastError             QueryWorktableLocation      StopMethod
    GetLastErrorMessage      QueryWorktablePlate         VariableWatch
    GetLastMethodResult      StartMethod
    GetMethodState

**There is no Open and no Save.** Nothing in the API opens a method in
the editor or makes MM4 write one out. That single absence is what
decides most of what follows.

## Unattended: everything except MM4's own save

| step | how |
| --- | --- |
| write the method | `tools/met.py`, no MM4 involved |
| check its structure | `tools/methodcheck.py`, exit code |
| check the protocols | the script's own `Validate`, at init, before any work |
| start it in Test mode | `StartMethod` over the API |
| know it was *this* build | the `build <hash>` comment against the `.stamp` |
| know what it did | `tools/runlog.py` + `examples/task12_check.py` |
| clear a run that error-paused | `-StopOnly`, which is `CloseActiveProcessPausedForm` |
| compare two methods | `tools/compare_met.py` |
| judge MM4's save | `tools/saveparity.py` |

That covers the loop the whole ladder rests on -- write, run, read back
-- with no screen and nobody watching.

## Not unattended: making MM4 save

Check 5 of every task is "open it in MM4, save it there, run it
again", because MM4 rewrites a method on save and end users will edit
these. With no save command, the only way to make MM4 write a method
is the GUI, and the GUI has three traps:

1. **MM4's Save As will not overwrite the method it has open.** The
   Save button simply stays disabled, with no message. The copy has to
   go to another name -- `AGENT Task11 Driver resave.met` here.
2. **Pasted text does not enable it either.** The field accepts the
   text; the button stays grey until the name differs from the open
   method's.
3. **A modal file dialog cannot be reached in the background.** The
   background window tools cannot capture it -- "no capture path
   produced pixels" -- and once it is up they cannot capture the main
   window either. An agent that opens one while nobody is at the
   screen has wedged MM4's GUI and cannot undo it. The remote API
   keeps working, which makes it easy to miss.

**The rule, then: never open an MM4 dialog from the background.** If a
step needs the GUI, take the screen for it deliberately, do the whole
sequence while holding it, and give it back. If nobody is there to
approve that, the step is deferred and said so -- not attempted.

## What was done about it

The save still needs one trip to the GUI per method shape. What used
to need a person's judgement afterwards does not:
`tools/saveparity.py` reads our build and MM4's copy and sorts every
difference into three kinds.

* **Dropped default** -- we wrote `False`, `0` or empty and MM4 left it
  out. Harmless, and it is the value that makes it harmless, not the
  parameter's name: a name list would go stale the moment a command
  gains a parameter.
* **Added default** -- MM4 wrote something we did not
  (`tipLoadForceString` 75, the mix params, `remainingTransfersSuffix`).
  Reported, not failed.
* **A real change** -- both files carry it with different values, or a
  declared .NET type changed, or a step moved, or the count differs.
  **That is the only thing that fails**, and `test_saveparity.py` holds
  it to that with one test per kind.

On the task 12 driver: **22 harmless, nothing that matters.**

## Check 5, done

`AGENT Task11 Driver resave.met`, written by MM4 itself from the open
driver, run over the API: `result=Success`, and
`task12_check.py --method="AGENT Task11 Driver resave.met"` passes --
the same 15 transfers, the same split volumes, the same 4 tip loads.
The stamp still matched, because MM4 keeps a Comment's text.

So MM4's save survives everything task 12 added: the pass loop, the
two-delimiter lists, the VI fed from a variable.

## The questions this leaves

Where the agent cannot proceed alone, it should arrive at a *question*
rather than a stall. The ones outstanding are all of that kind, and
none of them blocks a run:

1. ~~The small last pass.~~ **Answered 2026-12-31: even splits.**
2. **`TIP_CAPACITY = 1000`** is a placeholder, and not merely because
   the labware definition is: Cyrus expects DD's real cap to sit below
   the box's 1250 as a function of airgaps, and which figure is not yet
   known. 1000 stands for now.
3. **The fixtures** `BROKEN`, `MASK8`, `BIG1` and `BIG2` live in the
   shipped library and should come out before an instrument sees it.
