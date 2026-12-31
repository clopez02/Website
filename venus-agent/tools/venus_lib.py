"""The agent's own HSL library, and the step that calls into it.

Cyrus's rule, 2026-12-31: both shapes are worth knowing. A library is for a
long linear method that wants the same block of work several times without
breaking into submethods; an independent method with its own parameters is
for a workcell, where a scheduler calls something already validated.

This is the library half. It follows the shape every Hamilton library uses:
the signatures with empty bodies under `#ifndef HSL_RUNTIME`, which is what
the Method Editor reads, and the real code under `#ifdef HSL_RUNTIME`, which
the compiler takes when the method runs.

    python venus_lib.py        # write and sign the library
"""
from __future__ import annotations

import sys
from pathlib import Path

import hslgen

# The Method Editor refuses a token over 80 characters, and the include is
# one token, so the library sits as high up as it can and the path is
# written with single backslashes.
LIB_DIR = hslgen.METHOD_DIR
LIB = LIB_DIR / "VenusAgentLib.hsl"

WATER_JET = hslgen.WATER_JET
ABORT = 1
AUTO_COUNTING, MANUAL_COUNTING = 1, 0
CHANNEL_PATTERN = 2
JET_EMPTY = 1          # 0 is "jet, part volume" and the liquid class refuses it

SIGNATURES = {
    "Channels": ("function Channels(variable samples) variable", "{return(0);}"),
    "Transfer": ("""function Transfer(device&   dev,
                      sequence& tips,
                      sequence& source,
                      sequence& target,
                      sequence& waste,
                      variable  volume,
                      variable  samples,
                      variable& nextTip) void""", "{}"),
    "PrepareUVPlate": ("""function PrepareUVPlate(device&   dev,
                            sequence& tips,
                            sequence& buffer,
                            sequence& source,
                            sequence& uv,
                            sequence& waste,
                            variable  volBuffer,
                            variable  volSample,
                            variable  samples,
                            variable& nextTip) void""", "{}"),
}

BODIES = {
    "Channels": """    {
        variable pattern;
        variable i;
        // the pattern has one character per channel on the arm, not one per
        // sample: a short pattern is refused with "cannot be executed on a
        // device with 8 channels"
        pattern = "";
        for (i = 1; i <= 8; i++)
        {
            if (i <= samples)
                pattern = pattern + "1";
            else
                pattern = pattern + "0";
        }
        return(pattern);
    }""",
    "Transfer": """    {
        variable pattern;
        pattern = Channels(samples);
        // the tip rack keeps its own count and walks on by itself; setting
        // its count to the sample number leaves it empty after one pick-up
        source.SetCount(samples);
        source.SetCurrentPosition(1);
        target.SetCount(samples);
        target.SetCurrentPosition(1);
        // manual counting: automatic advances the rack by the width of the
        // pattern, eight at a time, so a one-channel transfer would burn a
        // whole row of tips per pick-up
        tips.SetCurrentPosition(nextTip);
        MlStar::StepTipPickup(dev, tips, %(manual)d, pattern, %(pat)d, %(abort)d, 60);
        MlStar::StepAspirate(dev, source, 0, volume, 0, 0, 0, 0, 2.0, 0, pattern,
                             %(pat)d, 0, 0, 0, 0.0, "%(liquid)s", %(abort)d, 60);
        MlStar::StepDispense(dev, target, 0, volume, %(jet)d, 0, 0, 2.0, pattern,
                             %(pat)d, 0, 0, 0, 0.0, "%(liquid)s", %(abort)d, 60);
        MlStar::StepTipEject(dev, 1, waste, 0, pattern, %(pat)d, %(abort)d, 60);
        nextTip = nextTip + samples;
    }""" % {"auto": AUTO_COUNTING, "pat": CHANNEL_PATTERN, "abort": ABORT,
            "liquid": WATER_JET, "jet": JET_EMPTY, "manual": MANUAL_COUNTING},
    "PrepareUVPlate": """    {
        // buffer first, so the sample goes into liquid and not onto dry plastic
        if (volBuffer > 0.0)
            Transfer(dev, tips, buffer, uv, waste, volBuffer, samples, nextTip);
        if (volSample > 0.0)
            Transfer(dev, tips, source, uv, waste, volSample, samples, nextTip);
    }""",
}

ORDER = ("Channels", "Transfer", "PrepareUVPlate")


def text() -> str:
    out = ["// The VENUS agent's own library. Written by tools/venus_lib.py;",
           "// edit that, not this.", "",
           "#ifndef __VenusAgentLib_hsl__", "#define __VenusAgentLib_hsl__ 1", "",
           "// ---------------------------------------------- what the editor reads",
           "#ifndef HSL_RUNTIME", "namespace VenusAgentLib", "{"]
    for name in ORDER:
        head, empty = SIGNATURES[name]
        out += ["    " + head.strip(), "    " + empty, ""]
    out += ["}", "#endif // HSL_RUNTIME", "",
            "// ---------------------------------------------- what the run uses",
            "#ifdef HSL_RUNTIME", "#ifndef __HSLMlStarStepLib_hsl__",
            '    #include "HSLMlStarStepLib.hs_"', "#endif", "",
            "namespace VenusAgentLib", "{"]
    for name in ORDER:
        head, _ = SIGNATURES[name]
        out += ["    " + head.strip(), BODIES[name], ""]
    out += ["}", "#endif // HSL_RUNTIME", "", "#endif // __VenusAgentLib_hsl__", ""]
    # every line CRLF: a stray LF inside a body breaks the checksum VENUS
    # computes over the file, and the error it gives names the file, not the line
    return "\r\n".join("\r\n".join(part.splitlines()) for part in out)


def write() -> Path:
    from venus_bridge.hsl_sign import sign_bytes
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    LIB.write_bytes(sign_bytes(text().encode("cp1252"), "//"))
    return LIB


def include(method) -> None:
    """Put this library into a method, the way the editor writes an include."""
    # relative to the method's own folder, for the same 80-character reason
    path = "..\\" + LIB.name
    if path not in method.libs:
        method.libs.append(path)


if __name__ == "__main__":
    print("wrote", write())
    if "--show" in sys.argv:
        print(text())
