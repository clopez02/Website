"""MM4's software commands, as steps.

Every id here was **copied from a method that runs** -- Cyrus's
``Train_Agent_Concurrent_Await``, which uses all of them. None was
invented. An invented CommandId gives a method MM4 refuses to load, and a
refusal is indistinguishable from nothing happening, so this file is the
only place ids are written down and nothing else should hand-roll one.

The declared .NET type matters as much as the value: MM4 reads the type and
does not infer it. ``ParsingOption`` is an Int32 and ``ClearVariable`` a
Boolean, and writing either as a plain string is a method that loads and
then misbehaves.
"""
from met import Step

SOFTWARE = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"

STR = "System.String, mscorlib"
BOOL = "System.Boolean, mscorlib"
INT = "System.Int32, mscorlib"

_IDS = {
    "Expression": "b4f16c93-0793-414b-b8c7-fdc6b1953142",
    "String Builder": "d495d744-9ac3-4845-94f2-42e459af7b39",
    "Begin Loop": "565c02ef-0d8e-40bd-8906-4cc50e02fcb7",
    "Loop Until": "a56d7718-7464-4af5-b9f7-3b50cbcefee0",
    "ListParser": "faa20257-70bb-4970-834b-04594887e9b7",
    "If": "e4119c3d-b767-4700-b7a3-968fa667c2fd",
    "Else If": "43d67381-fcc9-4f21-93ec-413906594897",
    "Else": "eb3ab4a0-fa69-4d9b-a892-4875907ed89d",
    "End If": "b5c4e057-0ae6-4466-a5cf-a770d7ca736d",
    "Comment": "b373a8f8-2f99-4c10-aece-1b9a9273f5f1",
    "Run Sub": "4a90f3a3-434f-492a-84b6-c7ef0d34b1e4",
    "Wait For Variable": "62f22693-1d98-4546-9661-35b35a3f246e",
    "Run Script": "d0c5a4f4-d8f0-496c-a957-3231fec42ea9",
    "Wait": "0dd20305-2731-4248-9fb1-83ee6e02560a",
}


def _step(name: str, **params) -> Step:
    return Step(command_name=name, command_id=_IDS[name],
                device_id=SOFTWARE, parameters=params)


def assign(value: str, to: str) -> Step:
    """``String Builder``: assign text, interpolating ``#variable#``.

    Not ``Expression``, which is arithmetic. Assigning to a name that does
    not exist yet is also how a workspace variable gets created.
    """
    return _step("String Builder", Expression=(STR, value),
                 AssignToVariable=(STR, to), ClearVariable=(BOOL, "True"))


def expression(formula: str, to: str) -> Step:
    """``Expression``: arithmetic, interpolating ``#variable#``.

    The counterpart to :func:`assign`, which is text. Give it a bare
    variable name and it has nothing to work with -- names are spelled
    ``#PrioMax#``, so this refuses a formula with none, which is almost
    always a formula written as if it were code.
    """
    if "#" not in formula:
        raise ValueError(
            f"{formula!r} interpolates nothing. MM4 reads a variable as "
            f"#name#, so 'PrioMax - pr' is the literal text, not a sum."
        )
    return _step("Expression", Expression=(STR, formula),
                 AssignToVariable=(STR, to), ClearVariable=(BOOL, "True"))


def comment(text: str) -> Step:
    return _step("Comment", Comment=(STR, text), OutputLog=(BOOL, "True"))


def begin_loop(counter: str, start: str = "0") -> Step:
    return _step("Begin Loop", VariableName=(STR, counter),
                 VariableValue=(STR, start), VariableValueVariable=(STR, ""))


def loop_until(counter: str, bound: str, operator: str = ">=",
               step_size: int = 1) -> Step:
    """The counter goes in ``VariableName``, the bound in ``ValueVariable``.

    Getting these the wrong way round is not an error: the loop runs, and
    increments the thing it was supposed to be comparing against. That is
    what step 51 of Cyrus's template did before it was swapped.
    """
    if step_size < 1:
        # Cyrus, 2026-12-30: "we can't step -1 even if it accepts it".
        # MM4 takes a negative StepSize without complaint and then does
        # not count down, so a max-to-min sweep written the obvious way
        # looks correct and silently does the wrong thing. Count up over
        # the range instead and derive the value: for priorities,
        # priority = maxPrio - counter.
        raise ValueError(
            f"StepSize {step_size}: MM4 accepts a non-positive step and "
            f"does not honour it. Count up over the range and derive the "
            f"value instead -- see protocol.priority_sweep.")
    return _step("Loop Until", VariableName=(STR, counter),
                 VariableValue=(STR, ""), Operator=(STR, operator),
                 UseValueVariable=(BOOL, "True"), ValueVariable=(STR, bound),
                 StepSize=(INT, str(step_size)))


def list_parser(list_variable: str, index_variable: str, out: str,
                delimiter: str = "+", index: int | None = None) -> Step:
    """Split a ``+`` list and take one entry.

    Normally the entry a loop counter points at: ``index_variable`` is the
    counter's **name**. Pass ``index`` instead for a fixed position, which
    needs no counter -- MM4 reads ``ListIndex`` when
    ``SelectionVariableName`` is empty, and reads a literal ``"0"`` in the
    name field as a variable called ``0``, which does not exist.
    """
    if index is not None and index_variable:
        raise ValueError("give a counter name or a fixed index, not both")
    return _step("ListParser", ListVariable=(STR, list_variable),
                 Delimiter=(STR, delimiter), ParsingOption=(INT, "0"),
                 BeginsWith=(STR, ""), ListIndex=(INT, str(index or 0)),
                 SelectionVariableName=(STR, index_variable),
                 OutputVariable=(STR, out), FailMethodOnError=(BOOL, "False"))


def if_(variable: str, value: str = "", operator: str = "==",
        value_variable: str = "") -> Step:
    return _branch("If", variable, value, operator, value_variable)


def else_if(variable: str, value: str = "", operator: str = "==",
            value_variable: str = "") -> Step:
    return _branch("Else If", variable, value, operator, value_variable)


#: MM4 takes an operator it does not know without complaint and
#: evaluates the test FALSE every time, so an invented one is a branch
#: that never fires -- a method that runs, ends Success, and quietly
#: does the wrong work. ``<>`` cost a whole run before this check
#: existed.
#:
#: ``!=`` is real and works on numbers (Cyrus, 2026-12-30); ``<>`` is
#: not. The six after it are the ones the workspace's own methods use.
OPERATORS = ("==", "!=", ">", ">=", "Matches", "Contains", "Omits")

#: Numeric operators. A variable holding a non-numeric marker -- ``&``
#: for a slot with no step left -- stops the method on these, so a
#: ``Matches`` test for the marker has to come first.
NUMERIC = ("==", "!=", ">", ">=")


def _branch(name, variable, value, operator, value_variable) -> Step:
    if operator not in OPERATORS:
        extra = (" MM4 spells not-equal '!=', not '<>'."
                 if operator in ("<>", "~=", "/=") else "")
        raise ValueError(
            f"{operator!r} is not an MM4 operator. Use one of "
            f"{', '.join(OPERATORS)}.{extra} An unknown operator does not "
            f"fail -- the branch simply never fires."
        )
    return _step(name, VariableName=(STR, variable),
                 VariableValue=(STR, value), Operator=(STR, operator),
                 UseValueVariable=(BOOL, str(bool(value_variable))),
                 ValueVariable=(STR, value_variable))


def else_() -> Step:
    return _step("Else")


def end_if() -> Step:
    return _step("End If")


def wait_for_variable(variable: str, equals: str,
                      timeout: int = 1000) -> Step:
    """Hold until the variable reads ``equals``.

    The variable's **name** cannot be interpolated -- ``VacStatus#p#`` does
    not resolve -- which is why waiting per slot needs a branch per slot
    rather than one step. Cyrus's template does the same.
    """
    return _step("Wait For Variable", _variableName=(STR, variable),
                 _operator=(STR, "Matches"), _compareWith=(STR, equals),
                 _compareWithVariable=(STR, ""),
                 _timeoutSec=(INT, str(timeout)),
                 _timestampVariable=(STR, ""), _errorOnTimeout=(BOOL, "True"),
                 _hideTimer=(BOOL, "False"))


def run_sub(filename_variable: str = "", filename: str = "",
            wait: bool = True, inherit_worktable: bool = True) -> Step:
    """Call a submethod, by name or by a name built at run time.

    ``filename_variable`` is what makes one step call any slot's vacuum.
    ``wait=False`` only runs concurrently where the **workspace** allows
    it: ``RunConcurrentSubAsSequential`` overrides this parameter silently.
    """
    if bool(filename_variable) == bool(filename):
        raise ValueError("give exactly one of filename_variable, filename")
    return _step("Run Sub", Filename=(STR, filename),
                 WaitForExecution=(BOOL, str(wait)),
                 InheritWorktable=(BOOL, str(inherit_worktable)),
                 StatusVariable=(STR, ""), MethodLabel=(STR, ""),
                 FilenameVariable=(STR, filename_variable))


def run_script(filename: str) -> Step:
    """Run a C# script from the workspace's Scripts folder.

    Cyrus, 2026-12-30: *"we can parse lists in MM4, but emit the list from
    C# -- makes troubleshooting a bit easier"*. The script logs what it
    emitted and why; thirty `String Builder` steps behind an `If` chain log
    nothing and have to be read in the editor one at a time.
    """
    return _step("Run Script", Filename=(STR, filename),
                 FilenameVariable=(STR, ""))


DOUBLE = "System.Double, mscorlib"


def wait(seconds: float) -> Step:
    """Hold for a fixed time. ``Duration`` is a Double, not a string."""
    return _step("Wait", Duration=(DOUBLE, str(seconds)),
                 DurationVariable=(STR, ""), TimestampVariable=(STR, ""),
                 HideTimer=(BOOL, "False"))


UINT = "System.UInt32, mscorlib"

_IDS["Set Output"] = "72f1aa93-92ca-4ab9-8a4b-ffc3b4d00329"
_IDS["Aspirate(VVP96)"] = "453a73f0-be3e-0038-26c9-a717cfa4bcfb"
_IDS["Dispense(VVP96)"] = "36d4aadc-134e-1706-4d47-6169e0b808cb"

#: The pipetting commands belong to the head, not to the software device.
VVP96 = "2776287b-aaeb-4fcc-9481-c994542e4ade"

#: Outputs, from WorkspaceIoLabels.config. The stations are **1-based**
#: while slots are 0-based, which is the kind of difference that produces
#: a working method that vacuums the wrong plate.
VACUUM_PUMP = "VacPump"


def vacuum_station(slot: int) -> str:
    """``VacStation1`` for slot 0. One-based; see above."""
    if not 0 <= slot < SLOTS_ON_DECK:
        raise ValueError(f"slot {slot} is outside 0-{SLOTS_ON_DECK - 1}")
    return f"VacStation{slot + 1}"


SLOTS_ON_DECK = 4


def set_output(name: str = "", name_variable: str = "",
               active: bool = True) -> Step:
    """Turn an output on or off, by name or by a name held in a variable.

    ``stateActive`` absent or False is off -- which is how the workspace's
    own methods write it, and why ``active`` is spelled out here rather
    than left to a default.
    """
    if bool(name) == bool(name_variable):
        raise ValueError("give exactly one of name, name_variable")
    step = Step(command_name="Set Output", command_id=_IDS["Set Output"],
                device_id=VVP96, parameters={
                    "outputName": (STR, name or "VacStation1"),
                    "stateActive": (BOOL, str(active))})
    if name_variable:
        step.parameters["outputNameVariable"] = (STR, name_variable)
    return step


def _transfer(command: str, *, plate_variable: str, vi_variable: str,
              height: float, profile: str, flowrate: str,
              column_offset_variable: str = "",
              column_offset: int = 0, row_offset: int = 0,
              row_offset_variable: str = "") -> Step:
    params = {
        "plate": (STR, "Buffer_01"),
        "plateVariable": (STR, plate_variable),
        "height": (DOUBLE, str(height)),
        "aspirateHeight": (DOUBLE, "2"),
        "dispenseHeight": (DOUBLE, "2"),
        "motionProfileName": (STR, profile),
        "flowrateOrPressure": (STR, flowrate),
        "flowrateOrPressure1": (STR, "Default"),
        "clogErrorAction": (STR, "Off"),
        "shortSampleErrorAction": (STR, "Off"),
        "disposeTips": (BOOL, "False"),
        "useTipBoxListFile": (BOOL, "False"),
        # The Aspirate dialog's top line is Plate | Column | Row, and the
        # log prints "column/row offset (c, r)" for every transfer. The
        # offset moves the HEAD against the plate: channel (i, j)
        # addresses well (i + row, j + column). Row offset is what makes
        # one channel able to reach a well outside its own row, which is
        # the whole of pooling -- see lesson 16.
        "columnOffset": (INT, str(column_offset)),
        "rowOffset": (INT, str(row_offset)),
        # inputDataType 2 with ",,;Name" is how the workspace's own
        # methods feed a VI from a variable instead of per-well numbers.
        "inputDataType": (INT, "2"),
        "inputDataName": (STR, f",,;{vi_variable}"),
        "commandFlagsSrc": (UINT, "15"),
        "commandFlagsDst": (UINT, "15"),
    }
    if column_offset_variable:
        params["columnOffsetVariable"] = (STR, column_offset_variable)
    if row_offset_variable:
        params["rowOffsetVariable"] = (STR, row_offset_variable)
    return Step(command_name=command, command_id=_IDS[command],
                device_id=VVP96, parameters=params)


def aspirate(plate_variable: str, vi_variable: str = "AspVI",
             height: float = 2, profile: str = "Fast Speed",
             flowrate: str = "Mid-Range Volumes",
             column_offset: int = 0, row_offset: int = 0,
             column_offset_variable: str = "",
             row_offset_variable: str = "") -> Step:
    return _transfer("Aspirate(VVP96)", plate_variable=plate_variable,
                     vi_variable=vi_variable, height=height,
                     profile=profile, flowrate=flowrate,
                     column_offset=column_offset, row_offset=row_offset,
                     column_offset_variable=column_offset_variable,
                     row_offset_variable=row_offset_variable)


def dispense(plate_variable: str, vi_variable: str = "DispVI",
             height: float = 2, profile: str = "Fast Speed",
             flowrate: str = "Mid-Range Volumes",
             column_offset_variable: str = "",
             column_offset: int = 0, row_offset: int = 0,
             row_offset_variable: str = "",
             height_variable: str = "") -> Step:
    step = _transfer("Dispense(VVP96)", plate_variable=plate_variable,
                     vi_variable=vi_variable, height=height,
                     profile=profile, flowrate=flowrate,
                     column_offset=column_offset, row_offset=row_offset,
                     column_offset_variable=column_offset_variable,
                     row_offset_variable=row_offset_variable)
    if height_variable:
        # Dispensing above a pool that is rising: the height has to move
        # with it, so it comes from a variable the driver raises.
        step.parameters["heightVariable"] = (STR, height_variable)
    return step


_IDS["Load Tips(VVP96)"] = "1d04aba5-dc42-e044-e57e-311ff530b30f"
_IDS["Eject Tips(VVP96)"] = "6ba4bf72-4115-3e40-0495-ad84983cf2e8"

#: Cyrus's profiles. Not the workspace's most common choice for eject
#: (that is "Mid Speed", 79 steps against 27) -- his, because he said so.
LOAD_PROFILE = "Tip Load"
EJECT_PROFILE = "Tip Eject"


def load_tips(plate_variable: str, column_offset: int = 0) -> Step:
    """Load tips. NOTE: this fills the whole head.

    `Load Tips(VVP96)` has no `<well>.enable` in any of the 120 tip
    steps the workspace's own methods contain -- the channel mask lives
    on Aspirate and Dispense, not here. So "six tips" is not a thing
    the head can be asked for: it takes 96 and six of them are used.
    What the constraint "a tip per source well" really needs is that no
    two sources share a CHANNEL, which the VI masks deliver.
    """
    return _tips("Load Tips(VVP96)", plate_variable, LOAD_PROFILE,
                 {"loadZForceFraction": (DOUBLE, "0.3")},
                 column_offset=column_offset)


def eject_tips(plate_variable: str, column_offset: int = 0) -> Step:
    """Eject back to the box the tips came from, so buffer tips are reused.

    Not to waste: these are buffer tips and the buffer has not changed.
    Disposable sample tips are the other case and get their own box and
    counter.
    """
    return _tips("Eject Tips(VVP96)", plate_variable, EJECT_PROFILE, {},
                 column_offset=column_offset)


def _tips(command: str, plate_variable: str, profile: str, extra,
          column_offset: int = 0) -> Step:
    params = {
        "plate": (STR, "TipsBuff_01"),
        "plateVariable": (STR, plate_variable),
        # A tip load that needs fresh tips needs a fresh box COLUMN.
        # Only columnOffset: the harvest of 120 Load Tips steps across
        # the workspace's own methods shows `columnOffset` and no
        # `rowOffset`, and writing a parameter MM4's own methods never
        # write is how a method passes every check and then surprises
        # somebody. Aspirate and Dispense are the commands that take a
        # row offset.
        "columnOffset": (INT, str(column_offset)),
        "motionProfileName": (STR, profile),
        "commandFlags": (UINT, "11"),
        "commandFlagsSrc": (UINT, "15"),
        "commandFlagsDst": (UINT, "15"),
        "collisionAvoidanceDisabled": (BOOL, "False"),
    }
    params.update(extra)
    return Step(command_name=command, command_id=_IDS[command],
                device_id=VVP96, parameters=params)


_IDS["Set Tip Type(VVP96)"] = "6d780e53-2cc5-c0be-42fc-636b5f1c7709"


def clear_tip_type() -> Step:
    """Forget whatever tip the head thinks it is holding.

    **Not** a substitute for Load Tips and Eject Tips -- Cyrus was clear
    that the pair is how tips are handled, and this is not that. It is
    recovery: the *simulated* head keeps its tip type between runs, so a
    run that fails with tips on leaves the next one unable to load, with
    an error about an existing tip type that has nothing to do with the
    new method. One of these at the top of a method makes it startable
    from a dirty simulator.

    On the instrument the head is physically empty at the start, so this
    costs nothing there.
    """
    return Step(command_name="Set Tip Type(VVP96)",
                command_id=_IDS["Set Tip Type(VVP96)"], device_id=VVP96,
                parameters={"tipTypeName": (STR, "None")})


_IDS["Label"] = "b373a8f8-2f99-4c10-aecc-1b9a9273f5f8"
_IDS["Go To Label"] = "e4119c3d-b767-4711-b7a6-068fa667c2fe"


def label(name: str) -> Step:
    """A jump target. The name goes in ``Data``, not in a ``Name`` field.

    Both ids are copied from ``Submethods\\Initial Reagent Fill.met``, the
    one method in the workspace that uses them. They sit one character
    away from Comment and If respectively (``...aecc`` against
    ``...aece``, ``...4711`` against ``...4700``), so a transcription
    slip gives a method MM4 loads and runs as something else entirely.
    """
    return _step("Label", Data=(STR, name))


def go_to_label(name: str = "", name_variable: str = "") -> Step:
    """Jump to a :func:`label`, by name or by a name held in a variable.

    MM4 has no Continue, so a label placed at the end of a loop body,
    immediately before its ``Loop Until``, is how a pass is skipped.
    """
    if bool(name) == bool(name_variable):
        raise ValueError("give exactly one of name, name_variable")
    return _step("Go To Label", TargetLabel=(STR, name),
                 TargetLabelVariable=(STR, name_variable))


INT16 = "System.Int16, mscorlib"

_IDS["Move Plate(Gripper)"] = "83cc8443-a5a0-ea8f-bb94-c31d1cb44721"

#: The gripper's motion settings, copied whole from
#: ``NGS Multiple Column Types_GN.met`` step 49 -- a step that runs. Every
#: one of these is a real axis figure on an instrument, so none is guessed
#: and none is tuned here: the plate reading task needs the gripper to
#: *move*, not to move differently.
_GRIP = {
    "_acceleration": (DOUBLE, "10"),
    "_capacity": (INT16, "0"),
    "_customZCarryCoord": (DOUBLE, "18"),
    "_customZCoordXYTravel": (DOUBLE, "18"),
    "_endPos": (DOUBLE, "-45"),
    "_force": (DOUBLE, "70"),
    "_gripperTimeDelayMsec": (INT, "500"),
    "_motionProfileName": (STR, "Mid Speed"),
    "_searchVelocity": (DOUBLE, "5"),
    "_secondSearchVelocity": (DOUBLE, "3"),
    "_speedProfileName": (STR, "Gripper Speed"),
    "_startPos": (DOUBLE, "-20"),
    "_topClearanceMM": (DOUBLE, "25"),
    "_triggerLevel": (DOUBLE, "50"),
    "_velocity": (DOUBLE, "10"),
}


def move_plate(source_variable: str, destination_variable: str,
               plate_number: int = 1, wait: bool = True) -> Step:
    """Move a plate from one deck location to another, both named by variables.

    ``_destinationByLocation`` True means the two variables hold **location**
    names (``Loc_38``), not plate names. That is what makes one step able to
    move any plate anywhere: the driver writes the variables and the step
    does not change.

    ``plate_number`` picks within a stack, counting from the bottom, so a
    plate under another is still reachable -- the elution plates sit under
    their column plates.

    ``wait=False`` would return before the move finishes. It is not offered
    as a default and should stay False only where something else waits for
    the gripper, because two overlapping moves are one gripper and a crash.
    """
    return Step(command_name="Move Plate(Gripper)",
                command_id=_IDS["Move Plate(Gripper)"], device_id=VVP96,
                parameters=dict(
                    _GRIP,
                    # BOTH ends. The example copied from
                    # NGS Multiple Column Types_GN.met sets only
                    # _destinationByLocation, and leaving the source one
                    # out is not "the same as the example" -- MM4 then
                    # reads _sourceVariable as a PLATE name and fails
                    # with "The source plate 'Loc_38' can not be located
                    # on the Worktable", which reads like the location is
                    # missing when in fact it is being asked for as a
                    # plate. 2026-12-31, one run.
                    _sourceByLocation=(BOOL, "True"),
                    _destinationByLocation=(BOOL, "True"),
                    _sourceVariable=(STR, source_variable),
                    _destinationVariable=(STR, destination_variable),
                    _plateNumber=(INT16, str(plate_number)),
                    _waitForCompletion=(BOOL, str(wait))))
