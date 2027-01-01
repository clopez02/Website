"""Task 7: the method stays fixed and a worklist file carries the work.

A worklist is the third of the shapes a method can be handed over in: the
operator edits a CSV, not the method. This one reads

    source,target,volume
    A1,A1,50
    B1,B1,0
    C1,C3,25

and makes one transfer per row, skipping rows whose volume is zero. It reads
the file twice: the first pass checks every row and counts them, and it
happens before Initialize, so a bad file costs nothing but a message. The
second pass pipettes.

    python t07_native.py            # write the method and the sample files
    python t07_native.py --run      # write it, then run each worklist
"""
import sys
from pathlib import Path

import hslgen
import hslnative
import venusrun

WORKLISTS = hslgen.METHOD_DIR / "worklists"
MAX_ROWS = 384
# one transfer at a time, so the row's own wells are the ones that are used
LIQUID = "HighVolume_Water_DispenseJet_Empty"
VAR = {"TipPickUp": "tipPickupSequence", "Aspirate": "aspirateSequence",
       "Dispense": "dispenseSequence", "TipEject": "tipEjectSequence"}


def one(kind, m, sequence, volume=None):
    """One channel, on whatever position the sequence is standing at."""
    full = f"ML_STAR.{sequence}"
    values = {"1SequenceObject": full, "1SequenceName": full,
              "1ChannelPattern": hslnative.CHANNELS}
    if kind in ("Aspirate", "Dispense"):
        values["1LiquidName"] = LIQUID
    return m.step(kind, values, {full: "SequenceObject"}, volume=volume,
                  sequences_by_var={VAR[kind]: full})


def well_to_position(m, well_var, out, prefix):
    """The steps that turn a well name like 'C4' into a position on a 96 plate.

    A sequence made in column order runs A1..H1, A2..H2, so the position is
    (column - 1) * 8 + row. Doing it here, rather than asking for a number in
    the file, is what lets the method reject 'I3' or 'A13'.
    """
    m.variable(f"{prefix}Letter", f"StrLeft({well_var}, 1)")
    m.variable(f"{prefix}Row", f"StrFind(strLetters, {prefix}Letter) + 1")
    m.variable(f"{prefix}ColText",
               f"StrMid({well_var}, 1, StrGetLength({well_var}) - 1)")
    m.variable(f"{prefix}Col", f"StrIVal({prefix}ColText)")
    m.variable(out, f"({prefix}Col - 1) * 8 + {prefix}Row")


def check_well(m, well_var, prefix, what, counter="rows"):
    """Reject anything that is not a well of a 96 plate."""
    bad = (f"{prefix}Row < 1 || {prefix}Row > 8 || {prefix}Col < 1 || {prefix}Col > 12"
           f" || {well_var} != {prefix}Letter + IStr({prefix}Col)")
    with m.if_then(f"strErr == \"\" && ({bad})"):
        m.variable("strErr", f'"Row " + IStr({counter}) + ": the {what} well \'" + '
                             f'{well_var} + "\' is not a well of a 96 plate."')


def build():
    m = hslnative.NativeMethod("T07_Native", hslgen.LAYOUT)
    m.libs.append("HSLStrLib.hsl")

    # ----------------------------------------------------------- pass one
    m.variable("strWorklist", f'"{WORKLISTS}\\\\worklist.csv"')
    m.variable("strLetters", '"ABCDEFGH"')
    m.variable("strErr", '""')
    m.variable("strSeen", '","')
    m.variable("rows", "0")
    m.variable("kept", "0")
    m.variable("used", "0")

    # The File: Open step matches the file's header line by name, so the
    # order of the columns in the file does not matter. A file that is
    # missing one of them cannot be opened at all, and VENUS stops the run
    # there, before Initialize; everything else below is checked by the
    # method itself, which can say plainly what is wrong and with which row.
    columns = [("source", "strSource", "string"),
               ("target", "strTarget", "string"),
               ("volume", "strVolume", "string")]
    m.file_open("file1", "strWorklist", columns)
    with m.loop("check", str(MAX_ROWS)):
        with m.if_then('0 == file1.Eof() && strErr == ""'):
            m.file_read("file1")
            m.variable("rows", "rows + 1")
            m.variable("dblVolume", "StrFVal(strVolume)")
            well_to_position(m, "strSource", "posSource", "src")
            check_well(m, "strSource", "src", "source")
            well_to_position(m, "strTarget", "posTarget", "tgt")
            check_well(m, "strTarget", "tgt", "target")
            m.variable("strKey", '"," + strTarget + ","')
            with m.if_then('strErr == "" && StrFind(strSeen, strKey) >= 0'):
                m.variable("strErr", '"Row " + IStr(rows) + ": the target well " + '
                                     'strTarget + " is filled twice."')
            m.variable("strSeen", "strSeen + strTarget + \",\"")
            with m.if_then('strErr == "" && dblVolume < 0'):
                m.variable("strErr", '"Row " + IStr(rows) + ": the volume " + '
                                     'FStr(dblVolume) + " is below zero."')
            with m.if_then("dblVolume > 0"):
                m.variable("kept", "kept + 1")
    m.file_close("file1")

    with m.if_then(f'strErr == "" && rows >= {MAX_ROWS}'):
        m.variable("strErr", f'"The worklist has more than {MAX_ROWS} rows."')
    with m.if_then('strErr == "" && rows == 0'):
        m.variable("strErr", '"The worklist has no rows."')
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This worklist cannot be run", timeout="20")
        m.abort()

    # ----------------------------------------------------------- pass two
    m.step("Initialize")
    m.file_open("file2", "strWorklist", columns)
    with m.loop("row", "rows"):
        m.file_read("file2")
        m.variable("dblVolume", "StrFVal(strVolume)")
        with m.if_then("dblVolume > 0"):
            well_to_position(m, "strSource", "posSource", "src")
            well_to_position(m, "strTarget", "posTarget", "tgt")
            m.variable("used", "used + 1")
            m.set_position("PlateRear", "posSource")
            m.set_position("PlateFront", "posTarget")
            # one channel takes one tip, and the waste takes them all, so both
            # sequences are told where to stand instead of stepping by eight
            m.set_position("Tips1000_1", "used")
            m.set_position("Waste", "1")
            one("TipPickUp", m, "Tips1000_1")
            one("Aspirate", m, "PlateRear", volume="dblVolume")
            one("Dispense", m, "PlateFront", volume="dblVolume")
            one("TipEject", m, "Waste")
    m.file_close("file2")
    return m


SAMPLES = {
    # every row reconciles to one transfer, and the zero is skipped
    "worklist.csv": "source,target,volume\nA1,A1,50\nB1,B1,0\nC1,C3,25\nD1,E7,40\n",
    "bad-well.csv": "source,target,volume\nA1,A1,50\nI3,B1,20\n",
    "duplicate.csv": "source,target,volume\nA1,B2,50\nC1,B2,20\n",
    "no-column.csv": "source,target\nA1,A1\nB1,B1\n",
    "empty.csv": "source,target,volume\n",
}


def main():
    WORKLISTS.mkdir(parents=True, exist_ok=True)
    for name, text in SAMPLES.items():
        (WORKLISTS / name).write_text(text, newline="\n")
    m = build()
    out = m.write(hslgen.METHOD_DIR / "T07_Native")
    print(out)
    if "--run" not in sys.argv:
        return
    for name in SAMPLES:
        (WORKLISTS / "worklist.csv").write_text(SAMPLES[name], newline="\n")
        print("\n=====", name)
        try:
            venusrun.run(out)
        except Exception as exc:                      # a rejected file is a pass
            print("  stopped:", exc)
    (WORKLISTS / "worklist.csv").write_text(SAMPLES["worklist.csv"], newline="\n")


if __name__ == "__main__":
    main()
