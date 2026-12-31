"""A plate reader step for the agent, with no plate reader behind it.

There is no absorbance reader in this VENUS: the installed device libraries
are a barcode reader, the Hamilton heater shaker, a VacuuBrand pump,
DeckWatch and the Nimbus gripper, and the Method Editor's toolbox offers
only ML_STAR, Scheduler and dialog steps. So there is nothing native to
mimic, and no driver to add to the step list.

What a method can have instead is one honest seam. `PlateReaderLib` gives
the agent a `ReadPlate` the method calls with a plate, a wavelength and a
file to write, and everything a reader would decide lives inside it. Today
it waits out a timer and writes made-up absorbances. The day a real reader
arrives - PyLabRobot over USB, a SiLA server, a serial driver - only the
body of `ReadPlate` changes, and no method that calls it has to.

The invented values are marked as invented: every file it writes carries a
`source` column saying `simulated`, so nothing downstream can mistake them
for measurements.

    python reader_lib.py        # write and sign the library
    python reader_lib.py --show # print it
"""
from __future__ import annotations

import sys
from pathlib import Path

import hslgen

LIB_DIR = hslgen.METHOD_DIR
LIB = LIB_DIR / "PlateReaderLib.hsl"

OD_MIN, OD_MAX, OD_STEP = 0.1, 2.5, 0.1
STEPS = int(round((OD_MAX - OD_MIN) / OD_STEP)) + 1
ROWS = 16                       # a 384 plate, read down the column

SIGNATURES = {
    "StartRead": ("function StartRead(timer& tmr, variable seconds) void", "{}"),
    "FinishRead": ("""function FinishRead(timer&    tmr,
                         variable  plateId,
                         variable  wavelength,
                         variable  wells,
                         variable& outFile) void""", "{}"),
    "ReadSeconds": ("function ReadSeconds(variable plateId) variable",
                    "{return(0);}"),
}

BODIES = {
    # How long the reader holds the plate. A real one answers this itself;
    # until then it is the number Cyrus asked for, one to five minutes.
    "ReadSeconds": """    {
        return(120);
    }""",
    # The read has two halves on purpose. A reader holds a plate for
    # minutes, and a method that starts it and waits in one call cannot do
    # anything else meanwhile; split, the arm fills the next plate in between.
    "StartRead": """    {
        tmr.SetTimer(seconds, hslTrue);
    }""",
    "FinishRead": """    {
        file  fil;
        variable colWell;
        variable colOd;
        variable colWavelength;
        variable colSource;
        variable strWell;
        variable dblOd;
        variable intWell;
        variable intRow;
        variable intCol;
        variable strLetters;

        // ---- what is left of the read. A real reader would be polled
        // or waited on here; the timer stands in for it.
        tmr.WaitTimer(0, 0);

        colWell = "well";
        colOd = "od";
        colWavelength = "wavelength";
        colSource = "source";
        fil.AddField(colWell, strWell, hslString, 255);
        fil.AddField(colOd, dblOd, hslFloat, 255);
        fil.AddField(colWavelength, wavelength, hslInteger, 255);
        fil.AddField(colSource, strSource, hslString, 255);
        fil.SetDelimiter(",");
        if( 0 == fil.Open(outFile, hslWrite) )
        {
            MECC::RaiseRuntimeErrorEx(-1523711743, MECC::IDS::stepNameFileOpen,
                MECC::IDS::errorStepFileOpenFailed, outFile, "HxMetEdCompCmd");
        }

        strLetters = "ABCDEFGHIJKLMNOP";
        for (intWell = 1; intWell <= wells; intWell++)
        {
            intRow = intWell - (intWell - 1) / ROWS_PER_COLUMN * ROWS_PER_COLUMN;
            intCol = (intWell - 1) / ROWS_PER_COLUMN + 1;
            strWell = StrMid(strLetters, intRow - 1, 1) + IStr(intCol);
            // invented, not measured: a value in the range a reader gives,
            // the same every run so a check can rely on it
            dblOd = OD_FLOOR + ((plateId * 7 + intWell * 13)
                    - (plateId * 7 + intWell * 13) / OD_STEPS * OD_STEPS) * OD_RISE;
            if( 0 == fil.WriteRecord() )
            {
                MECC::RaiseRuntimeErrorEx(-1490157312, MECC::IDS::stepNameFileWrite,
                    MECC::IDS::errorStepFailed, "", "HxMetEdCompCmd");
            }
        }
        fil.Close();
    }""",
}

ORDER = ["ReadSeconds", "StartRead", "FinishRead"]


def od_for(plate: int, well: int) -> float:
    """The same value the library writes, for a checker to compare against."""
    return round(OD_MIN + ((plate * 7 + well * 13) % STEPS) * OD_STEP, 2)


def well_name(well: int) -> str:
    row = (well - 1) % ROWS
    return "ABCDEFGHIJKLMNOP"[row] + str((well - 1) // ROWS + 1)


def text() -> str:
    out = ["// The agent's plate reader. Written by tools/reader_lib.py;",
           "// edit that, not this. There is no reader on this machine: the",
           "// read is a timer and the values are invented, which is why every",
           "// file it writes says so in its source column.", "",
           "#ifndef __PlateReaderLib_hsl__", "#define __PlateReaderLib_hsl__ 1", "",
           "// ---------------------------------------------- what the editor reads",
           "#ifndef HSL_RUNTIME", "namespace PlateReaderLib", "{"]
    for name in ORDER:
        head, empty = SIGNATURES[name]
        out += ["    " + head.strip(), "    " + empty, ""]
    out += ["}", "#endif // HSL_RUNTIME", "",
            "// ---------------------------------------------- what the run uses",
            "#ifdef HSL_RUNTIME", "#ifndef __HSLMlStarStepLib_hsl__",
            '    #include "HSLMlStarStepLib.hs_"', "#endif", "",
            "namespace PlateReaderLib", "{",
            f"    static variable strSource(\"simulated\");", ""]
    for name in ORDER:
        head, _ = SIGNATURES[name]
        body = (BODIES[name]
                .replace("ROWS_PER_COLUMN", str(ROWS))
                .replace("OD_FLOOR", f"{OD_MIN}")
                .replace("OD_RISE", f"{OD_STEP}")
                .replace("OD_STEPS", str(STEPS)))
        out += ["    " + head.strip(), body, ""]
    out += ["}", "#endif // HSL_RUNTIME", "", "#endif // __PlateReaderLib_hsl__", ""]
    # every line CRLF: a single LF anywhere fails the file's checksum
    return "\r\n".join("\r\n".join(part.splitlines()) for part in out)


def write() -> Path:
    from venus_bridge.hsl_sign import sign_bytes
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    LIB.write_bytes(sign_bytes(text().encode("cp1252"), "//"))
    return LIB


def include(method) -> None:
    path = "..\\" + LIB.name
    if path not in method.libs:
        method.libs.append(path)


if __name__ == "__main__":
    print("wrote", write())
    if "--show" in sys.argv:
        print(text())
