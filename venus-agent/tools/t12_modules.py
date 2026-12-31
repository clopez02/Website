"""Task 12: the five-module workflow, in both of the shapes Cyrus named.

    1  prepare a UV plate        library function, called by a method
    2  read the plate            off deck: a marker, and the reader's file
    3  normalization volumes     tools/t12_normalize.py, already running
    4  normalize the plate       a method of its own, parameters from a file
    5  UV on the daughter plate  the same library function as module 1

Module 1 is a library call because preparing a plate is a block a long linear
method wants more than once. Module 4 is an independent method because a
scheduler should be able to call something already validated with its own
parameters. Cyrus, 2026-12-31: knowing both is the point.

Nothing passes through a global. Each module reads the file the one before it
wrote:

    uv-plate.csv        well, dilutionFactor, volSample, volBuffer
    reader-od.csv       well, od                     (from the plate reader)
    readings.csv        well, od, dilutionFactor
    normalization.csv   well, volSample, volBuffer, conc, status
    daughter.csv        well, volSample, volBuffer

Two files are read row for row in step, so the order of the rows is part of
the format: module 1 writes the wells in the order module 2 expects them.

    python t12_modules.py           # write every module
    python t12_modules.py --run     # write them, then run the chain
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import hslgen
import hslnative
import normalize
import t12_normalize
import venus_lib
import venusrun

FILES = t12_normalize.FILES
UV_PLATE = FILES / "uv-plate.csv"
READER = FILES / "reader-od.csv"
READINGS = t12_normalize.READINGS
VOLUMES = t12_normalize.VOLUMES
DAUGHTER = FILES / "daughter.csv"
UV_PLATE_2 = FILES / "uv-plate-2.csv"

SAMPLES = 8
TOTAL_UV_UL = 200.0
FACTOR = 40.0
LETTERS = "ABCDEFGH"

# what the plate reader gives back, standing in for the off-deck read
READER_OD = [0.400, 0.250, 2.000, 0.020, 0.100, 0.080, 0.300, 0.500]
# the daughter plate, read again at the end of the workflow
READER_OD_2 = [0.102, 0.098, 0.000, 0.000, 0.101, 0.099, 0.103, 0.097]


def q(path: Path) -> str:
    return '"' + str(path).replace("\\", "\\\\") + '"'


def well_loop(m, count: str, body) -> None:
    """Walk A1..H1, giving the body the well name in `strWell`."""
    m.variable("strLetters", f'"{LETTERS}"')
    with m.loop("intWell", count):
        m.variable("strWell", "StrMid(strLetters, intWell - 1, 1) + \"1\"")
        body()


# --------------------------------------------------------------- module 1
def module1() -> hslnative.NativeMethod:
    """Prepare a UV plate, and write down what went into it."""
    m = hslnative.NativeMethod("T12_M1_PrepareUV", hslgen.LAYOUT)
    m.libs.append("HSLStrLib.hsl")
    venus_lib.include(m)

    m.variable("samples", f"{SAMPLES}")
    m.variable("volTotalUV", f"{TOTAL_UV_UL}")
    m.variable("dilutionFactor", f"{FACTOR}")
    m.variable("volSample", "volTotalUV / dilutionFactor")
    m.variable("volBuffer", "volTotalUV - volSample")

    m.variable("nextTip", "1")
    m.step("Initialize")
    m.call("VenusAgentLib::PrepareUVPlate(ML_STAR, ML_STAR.Tips1000_1, ML_STAR.Trough, "
           "ML_STAR.PlateRear, ML_STAR.PlateFront, ML_STAR.Waste, "
           "volBuffer, volSample, samples, nextTip);",
           "prepare the UV plate, from the library")

    m.variable("strOut", q(UV_PLATE))
    m.variable("strWell", '""')
    m.file_open("fileOut", "strOut",
                [("well", "strWell", "string"), ("dilutionFactor", "dilutionFactor", "float"),
                 ("volSample", "volSample", "float"), ("volBuffer", "volBuffer", "float")],
                mode="write")
    well_loop(m, "samples", lambda: m.file_write("fileOut"))
    m.file_close("fileOut")
    return m


# --------------------------------------------------------------- module 2
def module2() -> hslnative.NativeMethod:
    """The off-deck read. The plate goes to the reader and its file comes back."""
    m = hslnative.NativeMethod("T12_M2_ReadPlate", hslgen.LAYOUT)
    m.libs.append("HSLStrLib.hsl")
    m.variable("strPlate", q(UV_PLATE))
    m.variable("strReader", q(READER))
    m.variable("strOut", q(READINGS))

    # the marker: on a real deck this is where the plate leaves and comes back
    m.user_output('"Read the UV plate, then put it back."',
                  "Off deck: the plate reader", timeout="5")

    m.file_open("filePlate", "strPlate",
                [("well", "strPlateWell", "string"), ("dilutionFactor", "dblFactor", "float"),
                 ("volSample", "dblSample", "float"), ("volBuffer", "dblBuffer", "float")])
    m.file_open("fileReader", "strReader",
                [("well", "strReadWell", "string"), ("od", "dblOd", "float")])
    m.variable("strWell", '""')
    m.file_open("fileOut", "strOut",
                [("well", "strWell", "string"), ("od", "dblOd", "float"),
                 ("dilutionFactor", "dblFactor", "float")], mode="write")
    m.variable("rows", "0")
    m.variable("strErr", '""')
    with m.loop("intRow", "384"):
        with m.if_then('0 == filePlate.Eof() && 0 == fileReader.Eof() && strErr == ""'):
            m.file_read("filePlate")
            m.file_read("fileReader")
            m.variable("rows", "rows + 1")
            # the two files are read in step, so a mismatch means the plate
            # came back from the reader in a different order
            with m.if_then("strPlateWell != strReadWell"):
                m.variable("strErr", '"Row " + IStr(rows) + ": the plate says " + '
                                     'strPlateWell + " and the reader says " + strReadWell + "."')
            with m.if_then('strErr == ""'):
                m.variable("strWell", "strPlateWell")
                m.file_write("fileOut")
    m.file_close("filePlate")
    m.file_close("fileReader")
    m.file_close("fileOut")
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "The reader's file does not match the plate", timeout="20")
        m.abort()
    return m


# --------------------------------------------------------------- module 4
def module4() -> hslnative.NativeMethod:
    """Normalize a plate from the volumes file. A method of its own, for a scheduler."""
    m = hslnative.NativeMethod("T12_M4_Normalize", hslgen.LAYOUT)
    m.libs.append("HSLStrLib.hsl")
    venus_lib.include(m)

    m.variable("volMin", f"{normalize.MIN_UL}")
    m.variable("strVolumes", q(VOLUMES))
    m.variable("strOut", q(DAUGHTER))
    m.variable("strLetters", f'"{LETTERS}"')
    m.variable("strErr", '""')
    m.variable("rows", "0")
    m.variable("done", "0")

    columns = [("well", "strWell", "string"), ("volSample", "dblSample", "float"),
               ("volBuffer", "dblBuffer", "float"), ("conc", "dblConc", "float"),
               ("status", "strStatus", "string")]

    # pass one: the file is checked before anything initializes
    m.file_open("file1", "strVolumes", columns)
    with m.loop("check", "384"):
        with m.if_then('0 == file1.Eof() && strErr == ""'):
            m.file_read("file1")
            m.variable("rows", "rows + 1")
            with m.if_then('strErr == "" && dblSample > 0.0 && dblSample < volMin'):
                m.variable("strErr", '"Row " + IStr(rows) + ": " + FStr(dblSample) + '
                                     '" uL of sample is under the floor."')
    m.file_close("file1")
    with m.if_then('strErr == "" && rows == 0'):
        m.variable("strErr", '"The volumes file has no rows."')
    with m.if_then('strErr != ""'):
        m.user_output("strErr", "This plate cannot be normalized", timeout="20")
        m.abort()

    # pass two: one well at a time, because every well has its own two volumes
    m.step("Initialize")
    m.variable("nextTip", "1")
    m.variable("strOutWell", '""')
    m.variable("dblOutSample", "0.0")
    m.variable("dblOutBuffer", "0.0")
    m.file_open("file2", "strVolumes", columns)
    m.file_open("fileOut", "strOut",
                [("well", "strOutWell", "string"), ("volSample", "dblOutSample", "float"),
                 ("volBuffer", "dblOutBuffer", "float")], mode="write")
    with m.loop("row", "rows"):
        m.file_read("file2")
        m.variable("posWell", "StrFind(strLetters, StrLeft(strWell, 1)) + 1")
        m.variable("strOutWell", "strWell")
        m.variable("dblOutSample", "dblSample")
        m.variable("dblOutBuffer", "dblBuffer")
        with m.if_then("dblSample > 0.0"):
            m.variable("done", "done + 1")
            m.set_position("PlateFront", "posWell")
            m.set_position("PlateRear2", "posWell")
            m.set_position("Trough", "1")
            m.call("VenusAgentLib::PrepareUVPlate(ML_STAR, ML_STAR.Tips1000_1, "
                   "ML_STAR.Trough, ML_STAR.PlateFront, ML_STAR.PlateRear2, "
                   "ML_STAR.Waste, dblBuffer, dblSample, 1, nextTip);",
                   "buffer then sample into this well")
        m.file_write("fileOut")
    m.file_close("file2")
    m.file_close("fileOut")
    return m


# --------------------------------------------------------------- module 5
def module5() -> hslnative.NativeMethod:
    """UV on the daughter plate: the same library call as module 1, then the read."""
    m = hslnative.NativeMethod("T12_M5_DaughterUV", hslgen.LAYOUT)
    m.libs.append("HSLStrLib.hsl")
    venus_lib.include(m)

    m.variable("samples", f"{SAMPLES}")
    m.variable("volTotalUV", f"{TOTAL_UV_UL}")
    m.variable("dilutionFactor", f"{FACTOR}")
    m.variable("volSample", "volTotalUV / dilutionFactor")
    m.variable("volBuffer", "volTotalUV - volSample")

    m.variable("nextTip", "1")
    m.step("Initialize")
    m.call("VenusAgentLib::PrepareUVPlate(ML_STAR, ML_STAR.Tips1000_1, ML_STAR.Trough, "
           "ML_STAR.PlateRear2, ML_STAR.PlateFront2, ML_STAR.Waste, "
           "volBuffer, volSample, samples, nextTip);",
           "prepare the daughter's UV plate, the same library call as module 1")

    m.variable("strOut", q(UV_PLATE_2))
    m.variable("strWell", '""')
    m.file_open("fileOut", "strOut",
                [("well", "strWell", "string"), ("dilutionFactor", "dilutionFactor", "float"),
                 ("volSample", "volSample", "float"), ("volBuffer", "volBuffer", "float")],
                mode="write")
    well_loop(m, "samples", lambda: m.file_write("fileOut"))
    m.file_close("fileOut")
    m.user_output('"Read the daughter UV plate."', "Off deck: the plate reader", timeout="5")
    return m


# ------------------------------------------- a second method, same modules
def reuse() -> hslnative.NativeMethod:
    """Two of the library's functions, unchanged, in a method of a different shape.

    Nothing here knows about the workflow: it fills one plate twice from
    different sources, which is what a library is for.
    """
    m = hslnative.NativeMethod("T12_Reuse", hslgen.LAYOUT)
    venus_lib.include(m)
    m.variable("nextTip", "1")
    m.step("Initialize")
    m.call("VenusAgentLib::PrepareUVPlate(ML_STAR, ML_STAR.Tips1000_1, ML_STAR.Trough, "
           "ML_STAR.PlateRear, ML_STAR.PlateFront2, ML_STAR.Waste, 150.0, 50.0, 4, nextTip);",
           "module 1's function, four wells")
    m.call("VenusAgentLib::Transfer(ML_STAR, ML_STAR.Tips1000_1, ML_STAR.PlateRear2, "
           "ML_STAR.PlateFront2, ML_STAR.Waste, 25.0, 4, nextTip);",
           "and the transfer underneath it, on its own")
    return m


MODULES = [("1", "T12_M1_PrepareUV", module1), ("2", "T12_M2_ReadPlate", module2),
           ("4", "T12_M4_Normalize", module4), ("5", "T12_M5_DaughterUV", module5),
           ("reuse", "T12_Reuse", reuse)]


def write_reader(values) -> None:
    FILES.mkdir(parents=True, exist_ok=True)
    with READER.open("w", newline="", encoding="ascii") as fh:
        w = csv.writer(fh)
        w.writerow(["well", "od"])
        w.writerows((f"{LETTERS[i]}1", od) for i, od in enumerate(values))


def rows_of(path: Path) -> list[dict]:
    return [{k: v.strip('"') for k, v in row.items()}
            for row in csv.DictReader(path.open(encoding="ascii"))]


def build_all() -> dict:
    venus_lib.write()
    out = {}
    for _n, name, maker in MODULES:
        out[name] = maker().write(hslgen.METHOD_DIR / name)
    return out


def main() -> int:
    paths = build_all()
    for name in paths:
        print("wrote", name)
    if "--run" not in sys.argv:
        return 0

    for path in (UV_PLATE, READINGS, VOLUMES, DAUGHTER, UV_PLATE_2):
        if path.exists():
            path.unlink()
    write_reader(READER_OD)
    bad = []

    # ---- the five in sequence, each one fed by the file before it
    rec = venusrun.run(paths["T12_M1_PrepareUV"], label="T12_M1_PrepareUV")
    print(venusrun.summarise(rec))
    if not UV_PLATE.exists() or len(rows_of(UV_PLATE)) != SAMPLES:
        bad.append("module 1 did not write its plate file")

    rec = venusrun.run(paths["T12_M2_ReadPlate"], label="T12_M2_ReadPlate")
    print(venusrun.summarise(rec))
    read_rows = rows_of(READINGS) if READINGS.exists() else []
    if len(read_rows) != SAMPLES:
        bad.append("module 2 did not pair the reader's file with the plate")

    t12_normalize.READINGS = READINGS
    rec = venusrun.run(t12_normalize.build().write(hslgen.METHOD_DIR / "T12_Normalize"),
                       label="T12_M3_Normalize")
    print(venusrun.summarise(rec))
    vol_rows = rows_of(VOLUMES) if VOLUMES.exists() else []
    want = [normalize.well(od, FACTOR) for od in READER_OD]
    if len(vol_rows) != SAMPLES or any(
            abs(float(got["volSample"]) - w["volSample"]) > 0.001
            for got, w in zip(vol_rows, want)):
        bad.append("module 3's volumes do not match the readings it was given")

    rec = venusrun.run(paths["T12_M4_Normalize"], label="T12_M4_Normalize")
    print(venusrun.summarise(rec))
    pipetted = sum(1 for t in rec["trace"] if t["status"] == "complete" and t["step"]
                   and "Aspirate" in t["step"])
    usable = sum(1 for w in want if w["volSample"] > 0)
    if pipetted != usable * 2:
        bad.append(f"module 4 made {pipetted} aspirates, expected {usable * 2}")
    if not DAUGHTER.exists() or len(rows_of(DAUGHTER)) != SAMPLES:
        bad.append("module 4 did not write the daughter file")

    rec = venusrun.run(paths["T12_M5_DaughterUV"], label="T12_M5_DaughterUV")
    print(venusrun.summarise(rec))
    if not UV_PLATE_2.exists() or len(rows_of(UV_PLATE_2)) != SAMPLES:
        bad.append("module 5 did not write its plate file")

    # ---- and a second method calling two of them unchanged
    rec = venusrun.run(paths["T12_Reuse"], label="T12_Reuse")
    print(venusrun.summarise(rec))
    if rec["state"] != "Finished":
        bad.append("the reuse method did not finish")

    print("\n" + ("PASS: the five ran in sequence and the reuse method ran unchanged"
                  if not bad else "FAIL"))
    for line in bad:
        print("  ", line)
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
