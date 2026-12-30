"""Task 10: what three real failures do to a run, and how it ends.

Three things are forced, one per run, chosen by the `scenario` input:

1. the tip rack is empty: the tip sequence is wound past its last position
   before the 384 head reaches for tips,
2. the plate cannot be reached: the iSWAP is sent to site 5 of the transfer
   carrier, deck Y 71.5, below the gripper's reach,
3. the operator aborts: `t10_check.py` calls the WebAPI's abort while the
   strokes are still running.

Nothing here pretends to recover. What the run does when nobody is at the PC
is the thing being measured, and the trace is the answer.
"""
from __future__ import annotations

import sys
from pathlib import Path

import hslnative
import t09_native as t09

METHOD_DIR = Path(r"C:\Program Files (x86)\Hamilton\Methods\VenusAgent")
STROKES = 60            # long enough to abort in the middle of


def build() -> hslnative.NativeMethod:
    m = hslnative.NativeMethod("T10_Native", t09.WORKCELL)
    m.declare("automated")
    m.declare("scenario")
    with m.if_then("automated != 1"):
        m.variable("scenario", "1")
        m.custom_dialog("Which failure", [
            ("scenario", "1 empty rack, 2 out of reach, 3 abort", "1", "0"),
        ], timeout="5")

    m.step("Initialize")

    # 1. The rack is empty. Winding the sequence past its last position is
    # what an already-used rack looks like to the next step.
    with m.if_then("scenario == 1"):
        m.set_position("Tips384_1", "385")
        m.step_demo("Head384TipPickUp", {t09.TIPS: t09.TIPS})
        m.step_demo("Head384TipEject")

    # 2. A site the gripper cannot reach, with no check in front of it.
    with m.if_then("scenario == 2"):
        m.step_demo("iSWAPTransport", {t09.ACTIVE: t09.OUT_OF_REACH})

    # 3. Long enough to be interrupted part way through.
    with m.if_then("scenario == 3"):
        m.step_demo("iSWAPTransport", {t09.UV_PLATE: t09.UV_PLATE, t09.ACTIVE: t09.ACTIVE})
        m.step_demo("Head384TipPickUp", {t09.TIPS: t09.TIPS})
        with m.loop("intStroke", str(STROKES)):
            m.set_position("MP01", "1")
            m.set_position("UV_OD_01", "1")
            m.step_demo("Head384Aspirate", {t09.SOURCE_PLATE: t09.SOURCE_PLATE}, volume="20")
            m.step_demo("Head384Dispense", {t09.UV_PLATE: t09.UV_PLATE}, volume="20")
        eject = m.step_demo("Head384TipEject")
        m.step_demo("iSWAPTransport", {t09.UV_PLATE: t09.UV_PLATE, t09.ACTIVE: t09.HANDOFF},
                    values={"3ParkISwapAfterUse": "1"})
        # An aborted run keeps whatever is on the head. VENUS calls OnAbort
        # and the handler it writes is empty, so the eject goes in there, by
        # the guid of the step above: its parameters are already in the .stp.
        m.on_abort.append(
            f'\tML_STAR._F80572BC_ED64_4dc5_8D51_2BB7EA308DCD("{eject}"); // tips off')
    return m


if __name__ == "__main__":
    print("wrote", build().write(METHOD_DIR / "T10_Native"))
