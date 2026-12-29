"""Task 6: sample count and volume asked once at the start, with limits.

Two things shape this method.

MM4's `If` has `==`, `>`, `>=`, `Contains`, `Matches` and `Omits` in the
methods here -- no `<` or `<=` -- so an upper limit is written as
"If over the limit, refuse", with the work in the Else.

`Expression` is floating point: (8+7)/8 is 1.875, not 2, so there is no
integer ceiling to divide a sample count into columns with.  Instead the
loop counts *samples done*, starting at 0 and stepping by 8, and stops
when that reaches the sample count.  8 -> 1 pass, 20 -> 3, 96 -> 12, and
the column index is samples/8, which is exact because samples is always a
multiple of 8.
"""
import sys
sys.path.insert(0, r"C:\dev\Website\mm4-agent\tools")
from met import Method, Step, METHOD_DEFAULTS, TYPE_STRING, TYPE_BOOL, TYPE_DOUBLE, TYPE_INT
from worktable import Workspace, Placement

WS      = r"C:\MethodManager4\Workspaces\LO5042"
LOGIC   = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
COMMENT = "b373a8f8-2f99-4c10-aece-1b9a9273f5f1"
SETTIP  = "6d780e53-2cc5-c0be-42fc-636b5f1c7709"
ASP     = "453a73f0-be3e-0038-26c9-a717cfa4bcfb"
DISP    = "36d4aadc-134e-1706-4d47-6169e0b808cb"
BEGIN   = "565c02ef-0d8e-40bd-8906-4cc50e02fcb7"
UNTIL   = "a56d7718-7464-4af5-b9f7-3b50cbcefee0"
IF      = "e4119c3d-b767-4700-b7a3-968fa667c2fd"
ELSE    = "eb3ab4a0-fa69-4d9b-a892-4875907ed89d"
ENDIF   = "b5c4e057-0ae6-4466-a5cf-a770d7ca736d"
EXPR    = "b4f16c93-0793-414b-b8c7-fdc6b1953142"
USERIN  = "f5d23139-89eb-489c-ad09-87bcefd9ed5d"
TYPE_BYTE = "System.Byte, mscorlib"

COUNT_MIN, COUNT_MAX = 8, 96
VOL_MIN, VOL_MAX = 2.0, 85.0        # 85 = a 100 uL tip less the 10/5 air gaps
COLUMN = [f"{r}01" for r in "ABCDEFGH"]
MARKER = "AGENT TASK6 MARKER 1d7a04"

ws = Workspace(WS)
vvp = next(s.device_id for s in Method.read(WS + r"\Methods\NGS Multiple Column Types_GN.met").steps
           if s.command_name == "Aspirate(VVP96)")


def comment(text):
    return Step("Comment", COMMENT, LOGIC,
                {"Comment": (TYPE_STRING, text), "OutputLog": (TYPE_BOOL, "True")})


def refuse(text):
    """Says why, in the log and on screen, and closes itself so a run in
    Test mode is not left waiting on a dialog nobody is watching."""
    return [comment(text),
            Step("Show Message", "dd2b1af1-b1b1-4041-a176-6cb8831567b5", LOGIC, {
                "Message": (TYPE_STRING, text),
                "AutoClose": (TYPE_BOOL, "True"),
                "AutoCloseTime": (TYPE_INT, "3"),
                "AutoClearError": (TYPE_BOOL, "False")})]


def guard_at_least(var, value, body, why):
    """If var >= value do body, else refuse."""
    return ([Step("If", IF, LOGIC, {
                "VariableName": (TYPE_STRING, var), "Operator": (TYPE_STRING, ">="),
                "VariableValue": (TYPE_STRING, str(value)),
                "UseValueVariable": (TYPE_BOOL, "False"), "ValueVariable": (TYPE_STRING, "")})]
            + body
            + [Step("Else", ELSE, LOGIC, {})] + refuse(why)
            + [Step("End If", ENDIF, LOGIC, {})])


def guard_at_most(var, value, body, why):
    """If var > value refuse, else do body.  MM4 has no <= here."""
    return ([Step("If", IF, LOGIC, {
                "VariableName": (TYPE_STRING, var), "Operator": (TYPE_STRING, ">"),
                "VariableValue": (TYPE_STRING, str(value)),
                "UseValueVariable": (TYPE_BOOL, "False"), "ValueVariable": (TYPE_STRING, "")})]
            + refuse(why)
            + [Step("Else", ELSE, LOGIC, {})] + body
            + [Step("End If", ENDIF, LOGIC, {})])


def channels(wells):
    """One column, volume taken from the operator's answer at run time."""
    out = {}
    for w in wells:
        out[f"{w}.volume"] = (TYPE_DOUBLE, "10")          # only a fallback
        out[f"{w}.volumeVariable"] = (TYPE_STRING, "AgentVolume")
        out[f"{w}.enable"] = (TYPE_BOOL, "True")
        out[f"{w}.flags"] = (TYPE_BYTE, "0")
        out[f"{w}.clogErrorAction"] = (TYPE_STRING, "Off")
        out[f"{w}.shortSampleErrorAction"] = (TYPE_STRING, "Off")
    return out


common = {
    "height": (TYPE_DOUBLE, "2"), "aspirateHeight": (TYPE_DOUBLE, "2"),
    "dispenseHeight": (TYPE_DOUBLE, "2"),
    "motionProfileName": (TYPE_STRING, "Fast Speed"),
    "flowrateOrPressure": (TYPE_STRING, "Mid-Range Volumes"),
    "flowrateOrPressure1": (TYPE_STRING, "Default"),
    "clogErrorAction": (TYPE_STRING, "Off"),
    "shortSampleErrorAction": (TYPE_STRING, "Off"),
    "disposeTips": (TYPE_BOOL, "False"), "useTipBoxListFile": (TYPE_BOOL, "False"),
    "columnOffset": (TYPE_INT, "0"),
}
asp = dict(common); asp["plate"] = (TYPE_STRING, "Source_Res"); asp.update(channels(COLUMN))
dsp = dict(common); dsp["plate"] = (TYPE_STRING, "Dest_Plate")
dsp["columnOffsetVariable"] = (TYPE_STRING, "AgentCol")
dsp.update(channels(COLUMN))

work = [
    Step("Set Tip Type(VVP96)", SETTIP, vvp, {
        "tipTypeName": (TYPE_STRING, "Teach96_DDX"),
        "height": (TYPE_DOUBLE, "2"), "motionProfileName": (TYPE_STRING, "Fast Speed")}),
    Step("Begin Loop", BEGIN, LOGIC, {
        "VariableName": (TYPE_STRING, "AgentDone"),
        "VariableValue": (TYPE_STRING, "0"),
        "VariableValueVariable": (TYPE_STRING, "")}),
    # exact: AgentDone is always a multiple of 8
    Step("Expression", EXPR, LOGIC, {
        "Expression": (TYPE_STRING, "#AgentDone#/8"),
        "AssignToVariable": (TYPE_STRING, "AgentCol"),
        "ClearVariable": (TYPE_BOOL, "True")}),
    Step("Aspirate(VVP96)", ASP, vvp, asp),
    Step("Dispense(VVP96)", DISP, vvp, dsp),
    Step("Loop Until", UNTIL, LOGIC, {
        "VariableName": (TYPE_STRING, "AgentDone"),
        "VariableValue": (TYPE_STRING, str(COUNT_MAX)),
        "Operator": (TYPE_STRING, ">="),
        "UseValueVariable": (TYPE_BOOL, "True"),
        "ValueVariable": (TYPE_STRING, "AgentSampleCount"),
        "StepSize": (TYPE_STRING, "8")}),
]

body = guard_at_least("AgentVolume", VOL_MIN,
        guard_at_most("AgentVolume", VOL_MAX, work,
                      f"Refused: volume above {VOL_MAX:g} uL."),
        f"Refused: volume below {VOL_MIN:g} uL.")
body = guard_at_least("AgentSampleCount", COUNT_MIN,
        guard_at_most("AgentSampleCount", COUNT_MAX, body,
                      f"Refused: more than {COUNT_MAX} samples."),
        f"Refused: fewer than {COUNT_MIN} samples.")

steps = [
    comment(MARKER),
    Step("User Input", USERIN, LOGIC, {
        "UserPrompt": (TYPE_STRING, f"How many samples? Enter {COUNT_MIN} to {COUNT_MAX}."),
        "UserPromptVariable": (TYPE_STRING, ""),
        "VariableName": (TYPE_STRING, "AgentSampleCount")}),
    Step("User Input", USERIN, LOGIC, {
        "UserPrompt": (TYPE_STRING, f"Volume per sample in uL? Enter {VOL_MIN:g} to {VOL_MAX:g}."),
        "UserPromptVariable": (TYPE_STRING, ""),
        "VariableName": (TYPE_STRING, "AgentVolume")}),
] + body

m = Method(steps=steps, properties=dict(METHOD_DEFAULTS))
m.properties["UserPermission"] = "True"
m.properties["Description"] = "Task 6: sample count and volume asked at the start, with limits."
m.worktable_maps = [ws.resource_map([
    Placement("Loc_01", "Source_Res", "Reservoir"),
    Placement("Loc_02", "Dest_Plate", "96 Well Plate"),
    Placement("Loc_03", "Tips_01",    "Teach96_DDX"),
])]
print("settle:", m.settle())
dst = WS + r"\Methods\AGENT Task6 Start Input.met"
m.write(dst)
print("wrote", dst)
print("%d steps | %d of them the work" % (len(steps), len(work)))
