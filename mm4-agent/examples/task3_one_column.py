"""Build the task 3 method: one column, one transfer."""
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
TYPE_BYTE = "System.Byte, mscorlib"

VOLUME  = 100.0
COLUMN1 = [f"{row}01" for row in "ABCDEFGH"]
MARKER  = "AGENT TASK3 MARKER 4b82de"

ws = Workspace(WS)
# the VVP96's device id, taken from a real pipetting step rather than guessed
vvp = None
for s in Method.read(WS + r"\Methods\NGS Multiple Column Types_GN.met").steps:
    if s.command_name == "Aspirate(VVP96)":
        vvp = s.device_id
        break
assert vvp, "no Aspirate step to read the VVP96 device id from"

def channels(wells, volume):
    """Per-channel parameters for exactly these wells.

    Wells not listed get no entries at all, which is how the workspace's own
    methods do it -- the NGS aspirate lists 16 wells, not 96.
    """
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

asp = dict(common); asp["plate"] = (TYPE_STRING, "Source_Res")
asp.update(channels(COLUMN1, VOLUME))
dsp = dict(common); dsp["plate"] = (TYPE_STRING, "Dest_Plate")
dsp.update(channels(COLUMN1, VOLUME))

m = Method(
    steps=[
        Step("Comment", COMMENT, LOGIC, {
            "Comment": (TYPE_STRING, MARKER), "OutputLog": (TYPE_BOOL, "True")}),
        Step("Set Tip Type(VVP96)", SETTIP, vvp, {
            "tipTypeName": (TYPE_STRING, "Teach96_DDX"),
            "height": (TYPE_DOUBLE, "2"),
            "motionProfileName": (TYPE_STRING, "Fast Speed")}),
        Step("Aspirate(VVP96)", ASP, vvp, asp),
        Step("Dispense(VVP96)", DISP, vvp, dsp),
    ],
    properties=dict(METHOD_DEFAULTS),
)
m.properties["UserPermission"] = "True"
m.properties["Description"] = "Task 3: one column, one transfer."
m.worktable_maps = [ws.resource_map([
    Placement("Loc_01", "Source_Res", "Reservoir"),
    Placement("Loc_02", "Dest_Plate", "96 Well Plate"),
    Placement("Loc_03", "Tips_01",    "Teach96_DDX"),
])]
print("settle:", m.settle())

dst = WS + r"\Methods\AGENT Task3 One Column v2.met"
m.write(dst)
shutil.copy(dst, r"C:\Users\cyrus\AppData\Local\Temp\claude\s\451512770432\scratchpad\task1\i_task3_v2.met")
print("wrote", dst)
print("steps", len(m.steps), "| channels per pipetting step", len(COLUMN1), "| volume", VOLUME)
