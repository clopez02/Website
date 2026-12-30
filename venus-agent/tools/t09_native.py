"""Task 9: the workcell's own movements, as native steps.

The DNA formulation workcell moves a UV plate with the iSWAP and fills it with
the CO-RE 384 head. `methods/T01_Native/Demo_Movements` is the method VENUS
itself wrote for those movements; the SmartStep library has no block for either
device, so each step here is a copy of Demo's, with its labware and its volume
swapped. See `hslnative.step_demo`.

Three things the task asks for:

* the pick and place positions match the workcell's,
* a volume over one stroke of the 50 uL tips is split into several strokes,
* a move to a site the iSWAP cannot reach is refused before the run.

The reach limit is a property of the deck, so `deck_y()` reads every labware's
Y out of the layout file and the generator writes those numbers into the
method's settings. Nothing in the method is a number this file invented.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import hslnative
import venusrun

HAM = Path(r"C:\Program Files (x86)\Hamilton")
WORKCELL = HAM / "Methods" / "VenusAgent" / "T01_Native" / "DNA_Formulation_Workcell.lay"
METHOD_DIR = HAM / "Methods" / "VenusAgent"

# What Demo_Movements used, and what this method uses in its place.
SOURCE_PLATE = "ML_STAR.MP01"        # the deep-well plate the head draws from
UV_PLATE = "ML_STAR.UV_OD_01"        # the plate the iSWAP carries
TIPS = "ML_STAR.Tips384_1"
HANDOFF = "ML_STAR.Handoff_Read"     # where the workcell leaves the plate
ACTIVE = "ML_STAR.OD_Active"         # where the head fills it
OUT_OF_REACH = "ML_STAR.Phosphate_Trough"   # site 5 of the transfer carrier

STROKE_UL = 50.0                     # one stroke of the 384 head's 50 uL tips
MIN_GRIPPER_Y = 115.0                # below this the iSWAP cannot reach, task 0
MAX_STROKES = 20


def deck_y(layout: Path = WORKCELL) -> dict[str, float]:
    """Every labware on the layout, and the deck Y it sits at."""
    text = [m.decode("cp1252") for m in
            re.findall(rb"[\x20-\x7e]{3,}", layout.read_bytes())]
    found: dict[str, dict[str, str]] = {}
    for line in text:
        m = re.match(r"Labware\.(\d+)\.(Id|TForm\.3\.Y), \"([^\"]*)\",", line)
        if m:
            n, key, value = m.groups()
            found.setdefault(n, {})[key] = value
    return {v["Id"]: float(v["TForm.3.Y"]) for v in found.values()
            if "Id" in v and "TForm.3.Y" in v}


def build() -> hslnative.NativeMethod:
    y = deck_y()
    m = hslnative.NativeMethod("T09_Native", WORKCELL)
    m.declare("automated")
    m.declare("volTransfer")
    m.declare("target")
    with m.if_then("automated != 1"):
        m.variable("volTransfer", "120")
        m.variable("target", "1")
        m.custom_dialog("Workcell run setup", [
            ("volTransfer", "Volume into the UV plate (uL)", "120", "1"),
            ("target", "Fill the plate at 1 = OD_Active, 2 = site 5", "1", "0"),
        ], timeout="5")

    # SETTINGS. The deck Y of each site comes from the layout file itself.
    m.variable("volStroke", f"{STROKE_UL}")
    m.variable("minGripperY", f"{MIN_GRIPPER_Y}")
    m.variable("yActive", f'{y[ACTIVE.split(".")[1]]}')
    m.variable("ySite5", f'{y[OUT_OF_REACH.split(".")[1]]}')
    m.variable("yTarget", "yActive")
    with m.if_then("target == 2"):
        m.variable("yTarget", "ySite5")

    # STROKES. The head cannot take more than one tip-full at a time, so the
    # volume is spread over as few equal strokes as will hold it.
    m.variable("dblVol", "volTransfer * 1.0")
    m.variable("strokes", "1")
    m.variable("volPerStroke", "dblVol")
    with m.loop("intFit", str(MAX_STROKES)):
        with m.if_then("volPerStroke > volStroke"):
            m.variable("strokes", "strokes + 1")
            m.variable("volPerStroke", "dblVol / strokes")

    # REFUSAL, before anything is initialized.
    m.variable("strErr", '""')
    with m.if_then("dblVol <= 0.0"):
        m.variable("strErr", '"The transfer volume has to be more than 0."')
    with m.if_then('strErr == "" && yTarget < minGripperY'):
        m.variable("strErr",
                   '"The iSWAP cannot reach a site at deck Y " + FStr(yTarget) '
                   '+ " mm. The lowest it reaches on this deck is " '
                   '+ FStr(minGripperY) + " mm."')
    with m.if_then('strErr == "" && volPerStroke > volStroke'):
        m.variable("strErr",
                   '"A volume of " + FStr(dblVol) + " uL needs more than " '
                   f'+ IStr({MAX_STROKES}) + " strokes of " + FStr(volStroke) + " uL."')
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This run cannot start", timeout="20")
        m.abort()

    m.step("Initialize")
    # The plate goes to the site the head fills it at. Only the destination
    # differs between the two targets, so there is one step for each.
    with m.if_then("target == 1"):
        m.step_demo("iSWAPTransport", {UV_PLATE: UV_PLATE, ACTIVE: ACTIVE})
    with m.if_then("target == 2"):
        m.step_demo("iSWAPTransport", {ACTIVE: OUT_OF_REACH})

    m.step_demo("Head384TipPickUp", {TIPS: TIPS})
    with m.loop("intStroke", "strokes"):
        # A 384 head step walks its sequence on by 384, so a second stroke
        # finds the plate used up unless the position is put back first.
        m.set_position(SOURCE_PLATE.split(".")[1], "1")
        m.set_position(UV_PLATE.split(".")[1], "1")
        m.step_demo("Head384Aspirate", {SOURCE_PLATE: SOURCE_PLATE}, volume="volPerStroke")
        m.step_demo("Head384Dispense", {UV_PLATE: UV_PLATE}, volume="volPerStroke")
    m.step_demo("Head384TipEject")

    # The workcell leaves the filled plate on the reader handoff, which is
    # where the next instrument picks it up. Nothing is left in the gripper.
    park = {"3ParkISwapAfterUse": "1"}
    with m.if_then("target == 1"):
        m.step_demo("iSWAPTransport", {UV_PLATE: UV_PLATE, ACTIVE: HANDOFF}, values=park)
    with m.if_then("target == 2"):
        m.step_demo("iSWAPTransport", {ACTIVE: HANDOFF}, values=park)
    return m


if __name__ == "__main__":
    path = build().write(METHOD_DIR / "T09_Native")
    print("wrote", path)
    if "--run" in sys.argv:
        for label, inputs in (("v120", {"volTransfer": 120.0, "target": 1}),
                              ("v50", {"volTransfer": 50.0, "target": 1}),
                              ("v20", {"volTransfer": 20.0, "target": 1}),
                              ("site5", {"volTransfer": 20.0, "target": 2})):
            rec = venusrun.run(path, inputs={"automated": 1, **inputs},
                               label=f"T09_Native_{label}")
            print(venusrun.summarise(rec))
