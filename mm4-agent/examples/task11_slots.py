"""Build task 11's submethods and driver: four slots that take turns.

Cyrus's design, 2026-12-30. Each slot gets its own vacuum submethod and its
own status variable; the driver skips a slot that is active rather than
queueing behind it.

The status variable name is a parameter because **a workspace variable
cannot be created from outside MM4** (lesson 09). Until ``VacStatus0`` ..
``3`` exist in the editor, the same methods can be generated against
variables that already do, which proves the pattern without waiting.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

from met import Method, Step                                    # noqa: E402
from slots import ACTIVE, IDLE, read_slots                      # noqa: E402
from tipfix import _DEVICE_ID                                   # noqa: E402

_STR = "System.String, mscorlib"
_DBL = "System.Double, mscorlib"
_INT = "System.Int32, mscorlib"
_BOOL = "System.Boolean, mscorlib"

#: Every id here is copied from a method in this workspace that runs. An
#: invented one gives a method MM4 refuses to load, and the refusal is
#: indistinguishable from nothing happening (lesson 10).
SOFTWARE_DEVICE_ID = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
COMMENT_ID = "b373a8f8-2f99-4c10-aece-1b9a9273f5f1"
RUN_SUB_ID = "4a90f3a3-434f-492a-84b6-c7ef0d34b1e4"
EXPRESSION_ID = "b4f16c93-0793-414b-b8c7-fdc6b1953142"
WAIT_ID = "0dd20305-2731-4248-9fb1-83ee6e02560a"
WAIT_FOR_VARIABLE_ID = "62f22693-1d98-4546-9661-35b35a3f246e"


#: **Corrected 2026-12-30 by Cyrus's template.** I had concluded the status
#: must be a number, because ``Expression`` rejected both ``idle`` and
#: ``"idle"``. That was true of ``Expression`` and false of MM4: the command
#: for assigning a string is **``String Builder``**, which takes the same
#: three parameters and also interpolates ``#variable#``. His
#: ``Train_Agent_Concurrent_Await`` writes ``Idle`` with it directly.
#:
#: The lesson is not about MM4. I found that one command could not do a
#: thing and concluded the platform could not, without looking for the
#: command that could.
#:
#: Capitalised to match his template, which compares against ``Idle``.
STATUS_VALUE = {IDLE: "Idle", ACTIVE: "Active"}

STRING_BUILDER_ID = "d495d744-9ac3-4845-94f2-42e459af7b39"


def string_builder(value: str, assign_to: str) -> Step:
    """Assign a **string**, with ``#variable#`` interpolated.

    This is what ``Expression`` is not: ``Expression`` evaluates arithmetic,
    ``String Builder`` builds text. Cyrus's template uses it for every
    status, list and built name -- ``TipsBuff_#cur_reagent#`` and the rest.
    """
    return Step(command_name="String Builder", command_id=STRING_BUILDER_ID,
                device_id=SOFTWARE_DEVICE_ID, parameters={
                    "Expression": (_STR, value),
                    "AssignToVariable": (_STR, assign_to),
                    "ClearVariable": (_BOOL, "True")})


def expression(value: str, assign_to: str) -> Step:
    """Put a value in a variable. Parameters copied from a method that runs."""
    return Step(command_name="Expression", command_id=EXPRESSION_ID,
                device_id=SOFTWARE_DEVICE_ID, parameters={
                    "Expression": (_STR, value),
                    "AssignToVariable": (_STR, assign_to),
                    "ClearVariable": (_BOOL, "True")})


def wait(seconds: float) -> Step:
    """Stand in for the vacuum itself, which no instrument here can do."""
    return Step(command_name="Wait", command_id=WAIT_ID,
                device_id=SOFTWARE_DEVICE_ID, parameters={
                    "Duration": (_DBL, str(seconds)),
                    "DurationVariable": (_STR, ""),
                    "TimestampVariable": (_STR, ""),
                    "HideTimer": (_BOOL, "False")})


def wait_for(variable: str, value: str = "Idle",
             timeout: int = 1000) -> Step:
    """Wait for one slot's status. The driver uses this as late as it can."""
    return Step(command_name="Wait For Variable",
                command_id=WAIT_FOR_VARIABLE_ID,
                device_id=SOFTWARE_DEVICE_ID, parameters={
                    "_variableName": (_STR, variable),
                    "_operator": (_STR, "Matches"),
                    "_compareWith": (_STR, value),
                    "_compareWithVariable": (_STR, ""),
                    "_timeoutSec": (_INT, str(timeout)),
                    "_timestampVariable": (_STR, ""),
                    "_errorOnTimeout": (_BOOL, "True"),
                    "_hideTimer": (_BOOL, "False")})


def comment(text: str) -> Step:
    return Step(command_name="Comment", command_id=COMMENT_ID,
                device_id=SOFTWARE_DEVICE_ID,
                parameters={"Comment": (_STR, text)})


def run_sub(filename: str, *, concurrent: bool, status_variable: str = "",
            inherit: bool = True) -> Step:
    return Step(command_name="Run Sub", command_id=RUN_SUB_ID,
                device_id=SOFTWARE_DEVICE_ID, parameters={
                    "Filename": (_STR, filename),
                    "WaitForExecution": (_BOOL,
                                         "False" if concurrent else "True"),
                    "InheritWorktable": (_BOOL, str(inherit)),
                    "StatusVariable": (_STR, status_variable),
                    "MethodLabel": (_STR, ""),
                    "FilenameVariable": (_STR, "")})


def build_vacuum_submethod(slot_index: int, status_variable: str,
                           seconds: float, template: Method) -> Method:
    """active -> vacuum -> idle, which is all a vacuum submethod has to do.

    Setting the status **inside** the submethod is what makes the driver's
    skip honest: the status changes when the work really starts and really
    ends, not when the driver thinks it did.
    """
    m = Method()
    m.properties = dict(template.properties)
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    m.steps = [
        comment(f"AGENT VAC SLOT {slot_index}"),
        string_builder(STATUS_VALUE[ACTIVE], status_variable),
        wait(seconds),
        string_builder(STATUS_VALUE[IDLE], status_variable),
    ]
    for step in m.steps:
        step.ensure_vid()
    return m


def build_driver(slots, status_name, template: Method,
                 marker: str = "AGENT TASK11", tag: str = "",
                 inherit: bool = True) -> Method:
    """The driver: start each slot's vacuum, skipping one that is active.

    The order of the steps is the whole argument. For each occupied slot it

    1. waits for **that slot alone** to be idle, and only then
    2. starts that slot's vacuum submethod **concurrently**,

    so the wait for slot 1 happens while slot 0 is already vacuuming. A
    driver that waited for slot 0 to finish before starting slot 1 would
    have the same steps in the other order, and would take as long as the
    sum rather than the longest.

    The last thing it does is wait for every slot to be idle again --
    Cyrus's rule about leaving the instrument as you found it.
    """
    m = Method()
    m.properties = dict(template.properties)
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    steps = [comment(marker)]

    occupied = [s for s in slots if not s.empty]

    # Every status starts idle. Without this the first Wait For Variable
    # compares against an empty string and times out -- and the method would
    # look like the vacuum never finished, rather than never started. It is
    # the same init-before-you-run point as task 8, arrived at from the
    # other direction.
    for slot in occupied:
        steps.append(string_builder(STATUS_VALUE[IDLE],
                                    status_name(slot.index)))
    for slot in occupied:
        variable = status_name(slot.index)
        steps.append(comment(f"AGENT SLOT {slot.index} READY CHECK"))
        steps.append(wait_for(variable, STATUS_VALUE[IDLE]))
        steps.append(run_sub(f"Submethods\\AGENT {slot.submethod}{tag}.met",
                             concurrent=True, status_variable="",
                             inherit=inherit))

    steps.append(comment("AGENT TASK11 ALL STARTED"))
    for slot in occupied:                    # leave nothing running
        steps.append(wait_for(status_name(slot.index), STATUS_VALUE[IDLE]))
    steps.append(comment("AGENT TASK11 ALL IDLE"))

    m.steps = steps
    for step in m.steps:
        step.ensure_vid()
    return m


def generate(workspace: Path, slot_file: Path, status_name,
             template_name: str, seconds=(9, 6, 3, 3),
             tag: str = "", inherit: bool = True) -> list[Path]:
    """Write the submethods and the driver. Returns what it wrote.

    ``tag`` goes in every filename. MM4 runs what is in its **tab**, not what
    is on disk, and a method it has open keeps its old content however many
    times the file is rewritten -- so a run that has failed once is best
    retried under a name MM4 has never seen (lesson 11).
    """
    methods = workspace / "Methods"
    template = Method.read(str(methods / template_name))
    written = []

    slots = read_slots(slot_file)
    for slot in slots:
        if slot.empty:
            continue
        sub = build_vacuum_submethod(slot.index, status_name(slot.index),
                                     seconds[slot.index], template)
        path = methods / "Submethods" / f"AGENT {slot.submethod}{tag}.met"
        sub.write(str(path))
        written.append(path)

    driver = build_driver(slots, status_name, template,
                          marker=f"AGENT TASK11{tag}", tag=tag,
                          inherit=inherit)
    path = methods / f"AGENT Task11 Slots{tag}.met"
    driver.write(str(path))
    written.append(path)
    return written


if __name__ == "__main__":
    workspace = Path(r"C:\MethodManager4\Workspaces\LO5042")
    #: Cyrus created VacStatus0..3 on 2026-12-30, so the real names are now
    #: the default. The stand-ins stay for a workspace that lacks them.
    STAND_INS = {0: "AgentDone", 1: "AgentVolume", 2: "AgentCol",
                 3: "AgentSampleCount"}
    standin = "--standin" in sys.argv
    name = (STAND_INS.get if standin else (lambda i: f"VacStatus{i}"))
    extra = [a for a in sys.argv[1:] if not a.startswith("--")]
    tag = f" {extra[0]}" if extra else ""
    for path in generate(workspace, workspace / "Scripts" / "AGENT_Slots.txt",
                         name, "AGENT Tips Clean 9f2d.met", tag=tag,
                         inherit="--no-inherit" not in sys.argv):
        print("wrote", path.name)
    print("status variables:", "stand-ins" if standin else "VacStatus0..3")
