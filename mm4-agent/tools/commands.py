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
                delimiter: str = "+") -> Step:
    """Split a ``+`` list and take the entry the loop counter points at."""
    return _step("ListParser", ListVariable=(STR, list_variable),
                 Delimiter=(STR, delimiter), ParsingOption=(INT, "0"),
                 BeginsWith=(STR, ""), ListIndex=(INT, "0"),
                 SelectionVariableName=(STR, index_variable),
                 OutputVariable=(STR, out), FailMethodOnError=(BOOL, "False"))


def if_(variable: str, value: str = "", operator: str = "==",
        value_variable: str = "") -> Step:
    return _branch("If", variable, value, operator, value_variable)


def else_if(variable: str, value: str = "", operator: str = "==",
            value_variable: str = "") -> Step:
    return _branch("Else If", variable, value, operator, value_variable)


def _branch(name, variable, value, operator, value_variable) -> Step:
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
