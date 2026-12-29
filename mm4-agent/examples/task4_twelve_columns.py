"""Build the task 4 method: the same transfer across 12 columns, in one loop.

One transfer block, not twelve.  The column comes from a loop variable
bound to the Dispense step's ``columnOffsetVariable`` -- a parameter the
step's own dialog in MM4 offers and the harvested reference did not list.
"""
import sys, shutil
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
TYPE_BYTE = "System.Byte, mscorlib"

VOLUME  = 100.0
COLUMN  = [f"{row}01" for row in "ABCDEFGH"]
COLUMNS = 12
LOOPVAR = "ColVar"
MARKER  = "AGENT TASK4 MARKER 9e51c7"

ws = Workspace(WS)
vvp = None
for s in Method.read(WS + r"\Methods\NGS Multiple Column Types_GN.met").steps:
    if s.command_name == "Aspirate(VVP96)":
        vvp = s.device_id
        break
assert vvp, "no Aspirate step to read the VVP96 device id from"


def channels(wells, volume):
    out = {}
    for w in wells:
        out[f"{w}.volume"] = (TYPE_DOUBLE, str(volume))
        out[f"{w}.enable"] = (TYPE_BOOL, "True")
        out[f"{w}.flags"] = (TYPE_BYTE, "0")
        out[f"{w}.clogErrorAction"] = (TYPE_STRING, "Off")
        out[f"{w}.shortSampleErrorAction"] = (TYPE_STRING, "Off")
    return out


common = {
    "height":            (TYPE_DOUBLE, "2"),
    "aspirateHeight":    (TYPE_DOUBLE, "2"),
    "dispenseHeight":    (TYPE_DOUBLE, "2"),
    "motionProfileName": (TYPE_STRING, "Fast Speed"),
    "flowrateOrPressure":  (TYPE_STRING, "Mid-Range Volumes"),
    "flowrateOrPressure1": (TYPE_STRING, "Default"),
    "clogErrorAction":       (TYPE_STRING, "Off"),
    "shortSampleErrorAction": (TYPE_STRING, "Off"),
    "disposeTips":       (TYPE_BOOL, "False"),
    "useTipBoxListFile": (TYPE_BOOL, "False"),
}

# The reservoir is one trough, so the aspirate stays at column 0 and only
# the destination walks across the plate.  That is also what makes the
# check meaningful: the dispense column must change, the aspirate must not.
asp = dict(common)
asp["plate"] = (TYPE_STRING, "Source_Res")
asp["columnOffset"] = (TYPE_INT, "0")
asp.update(channels(COLUMN, VOLUME))

dsp = dict(common)
dsp["plate"] = (TYPE_STRING, "Dest_Plate")
dsp["columnOffset"] = (TYPE_INT, "0")
dsp["columnOffsetVariable"] = (TYPE_STRING, LOOPVAR)
dsp.update(channels(COLUMN, VOLUME))

m = Method(
    steps=[
        Step("Comment", COMMENT, LOGIC, {
            "Comment": (TYPE_STRING, MARKER), "OutputLog": (TYPE_BOOL, "True")}),
        Step("Set Tip Type(VVP96)", SETTIP, vvp, {
            "tipTypeName": (TYPE_STRING, "Teach96_DDX"),
            "height": (TYPE_DOUBLE, "2"),
            "motionProfileName": (TYPE_STRING, "Fast Speed")}),
        # Begin Loop seeds the variable; Loop Until steps it and tests it.
        Step("Begin Loop", BEGIN, LOGIC, {
            "VariableName":  (TYPE_STRING, LOOPVAR),
            "VariableValue": (TYPE_STRING, "0"),
            "VariableValueVariable": (TYPE_STRING, "")}),
        Step("Aspirate(VVP96)", ASP, vvp, asp),
        Step("Dispense(VVP96)", DISP, vvp, dsp),
        # Copied from Reagent Drain: Operator '>' with StepSize 1 means the
        # pass at COLUMNS-1 runs, then the variable goes past it and stops.
        Step("Loop Until", UNTIL, LOGIC, {
            "VariableName":  (TYPE_STRING, LOOPVAR),
            "VariableValue": (TYPE_STRING, str(COLUMNS - 1)),
            "Operator":      (TYPE_STRING, ">"),
            "UseValueVariable": (TYPE_BOOL, "False"),
            "ValueVariable": (TYPE_STRING, ""),
            "StepSize":      (TYPE_STRING, "1")}),
    ],
    properties=dict(METHOD_DEFAULTS),
)
m.properties["UserPermission"] = "True"
m.properties["Description"] = "Task 4: one transfer block across 12 columns."
m.worktable_maps = [ws.resource_map([
    Placement("Loc_01", "Source_Res", "Reservoir"),
    Placement("Loc_02", "Dest_Plate", "96 Well Plate"),
    Placement("Loc_03", "Tips_01",    "Teach96_DDX"),
])]
print("settle:", m.settle())

dst = WS + r"\Methods\AGENT Task4 Twelve Columns.met"
m.write(dst)
shutil.copy(dst, r"C:\Users\cyrus\AppData\Local\Temp\claude\s\451512770432\scratchpad\task1\j_task4.met")
print("wrote", dst)
print("steps", len(m.steps), "| one transfer block |", COLUMNS, "columns expected")
