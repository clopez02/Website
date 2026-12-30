"""Task 5: volumes from a worklist -- the training deck's normalization.

The deck's own exercise (slide 47) is a daughter-plate normalization driven
by a per-plate worklist.  Its Training Workspace is not installed here, so
this does the same work in LO5042 with a worklist in the same shape: one
row per well, with the well and its measured concentration.

Target: 2000 ng of DNA in each destination well.  Sample volume is
mass / concentration, held between 2 and 100 uL, which is what makes the
volumes differ well by well and the check worth running.
"""
import sys, csv, json, random, shutil
sys.path.insert(0, r"C:\dev\Website\mm4-agent\tools")
from met import Method, Step, METHOD_DEFAULTS, TYPE_STRING, TYPE_BOOL, TYPE_DOUBLE, TYPE_INT
from worktable import Workspace, Placement
from vistring import vi_string, check_capacity, WELLS_96

WS      = r"C:\MethodManager4\Workspaces\LO5042"
SCRATCH = r"C:\Users\cyrus\AppData\Local\Temp\claude\s\451512770432\scratchpad\task5"
LOGIC   = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
COMMENT = "b373a8f8-2f99-4c10-aece-1b9a9273f5f1"
SETTIP  = "6d780e53-2cc5-c0be-42fc-636b5f1c7709"
ASP     = "453a73f0-be3e-0038-26c9-a717cfa4bcfb"
DISP    = "36d4aadc-134e-1706-4d47-6169e0b808cb"
TYPE_BYTE = "System.Byte, mscorlib"

TARGET_NG = 2000.0
# The Teach96_DDX tip holds 100 uL, and MM4 counts the air gaps toward that
# maximum -- a flat 100 uL fails with a 10/5 air gap. So the usable ceiling
# is what is left after them.
TIP_MAX_UL, LAG_UL, TAG_UL = 100.0, 10.0, 5.0
MIN_UL, MAX_UL = 2.0, TIP_MAX_UL - LAG_UL - TAG_UL
MARKER = "AGENT TASK5 MARKER c40f8b"

# ---- the worklist, in the shape the deck's exercise uses -----------------
random.seed(5042)
rows = []
for w in WELLS_96:
    # a spread wide enough that the cap and the floor both bite
    conc = round(random.uniform(8.0, 1200.0), 1)
    rows.append({"Well": w, "Barcode": "LJ40003456", "Conc_ng_per_uL": conc})

worklist = SCRATCH + r"\NormalizationInput_LJ40003456.csv"
with open(worklist, "w", newline="", encoding="utf-8") as fh:
    writer = csv.DictWriter(fh, fieldnames=["Well", "Barcode", "Conc_ng_per_uL"])
    writer.writeheader()
    writer.writerows(rows)

# ---- the normalization ---------------------------------------------------
def sample_volume(conc_ng_per_ul: float) -> float:
    """Microlitres of sample holding TARGET_NG, within what the tip can do."""
    raw = TARGET_NG / conc_ng_per_ul
    return round(min(max(raw, MIN_UL), MAX_UL), 1)

volumes = {r["Well"]: sample_volume(r["Conc_ng_per_uL"]) for r in rows}
capped  = sum(1 for r in rows if TARGET_NG / r["Conc_ng_per_uL"] > MAX_UL)
floored = sum(1 for r in rows if TARGET_NG / r["Conc_ng_per_uL"] < MIN_UL)

check_capacity(volumes, tip_max_ul=TIP_MAX_UL,
               airgap_or_blowout=LAG_UL, trailing_airgap=TAG_UL)
asp_vi  = vi_string(volumes, airgap_or_blowout=LAG_UL, trailing_airgap=TAG_UL)
disp_vi = vi_string(volumes, airgap_or_blowout=LAG_UL, trailing_airgap=TAG_UL)

with open(SCRATCH + r"\expected.json", "w", encoding="utf-8") as fh:
    json.dump(volumes, fh, indent=1, sort_keys=True)
with open(SCRATCH + r"\AspVI.txt", "w", encoding="utf-8") as fh:
    fh.write(asp_vi)

# ---- the method ----------------------------------------------------------
ws = Workspace(WS)
vvp = None
for s in Method.read(WS + r"\Methods\NGS Multiple Column Types_GN.met").steps:
    if s.command_name == "Aspirate(VVP96)":
        vvp = s.device_id
        break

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
    "columnOffset":      (TYPE_INT, "0"),
}

# Every static volume is 1.0 uL.  The deck says a VI string overwrites what
# was set statically; if that is true, not one channel will move 1.0 uL.
STATIC = 1.0
asp = dict(common); asp["plate"] = (TYPE_STRING, "Source_Plate")
asp["inputDataType"] = (TYPE_INT, "2")
asp["inputDataName"] = (TYPE_STRING, ",,;AspVI")
asp.update(channels(WELLS_96, STATIC))

dsp = dict(common); dsp["plate"] = (TYPE_STRING, "Dest_Plate")
dsp["inputDataType"] = (TYPE_INT, "2")
dsp["inputDataName"] = (TYPE_STRING, ",,;DispVI")
dsp.update(channels(WELLS_96, STATIC))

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
m.properties["Description"] = "Task 5: normalization, volumes from a worklist."
m.worktable_maps = [ws.resource_map([
    Placement("Loc_01", "Source_Plate", "96 Well Plate", barcode="LJ40003456"),
    Placement("Loc_02", "Dest_Plate",   "96 Well Plate"),
    Placement("Loc_03", "Tips_01",      "Teach96_DDX"),
])]
print("settle:", m.settle())

dst = WS + r"\Methods\AGENT Task5 Normalization.met"
m.write(dst)
print("wrote", dst)
print("worklist", worklist)
print("96 wells | %d capped at %g uL | %d floored at %g uL | %d distinct volumes"
      % (capped, MAX_UL, floored, MIN_UL, len(set(volumes.values()))))
print("AspVI is %d chars; first wells:" % len(asp_vi), ",".join(asp_vi.split(",")[:4]))
