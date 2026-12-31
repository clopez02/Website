# 12. A library of callable modules

Five modules, each able to run on its own, each handing the next one a file
with a named format rather than a global. Built in both of the shapes Cyrus
named on 2026-12-31: a library function for a long linear method that wants
the same block of work more than once, and an independent method with its own
parameters for a scheduler to call once it is validated.

| # | Module | Shape | Method |
|---|---|---|---|
| 1 | prepare a UV plate | library function | `T12_M1_PrepareUV` |
| 2 | read the plate (off deck) | marker plus the reader's file | `T12_M2_ReadPlate` |
| 3 | normalization volumes | submethod, no labware | `T12_Normalize` |
| 4 | normalize the plate | method of its own, file-driven | `T12_M4_Normalize` |
| 5 | UV on the daughter plate | module 1's function again | `T12_M5_DaughterUV` |

The library is `tools/venus_lib.py`, which writes and signs
`Methods/VenusAgent/library/VenusAgentLib.hsl`. It holds `Channels`,
`Transfer` and `PrepareUVPlate`.

## The files, which are the interface

    uv-plate.csv        well, dilutionFactor, volSample, volBuffer
    reader-od.csv       well, od                       (from the plate reader)
    readings.csv        well, od, dilutionFactor
    normalization.csv   well, volSample, volBuffer, conc, status
    daughter.csv        well, volSample, volBuffer

No module reads another's variables. Module 2 reads two files in step, row
for row, so the order of the rows is part of the format; it compares the well
names as it goes and refuses the pair if they drift:

> Row 2: the plate says B1 and the reader says C1.

## What ran

All five in sequence, each fed by the file the one before it wrote, then a
sixth method calling two of the library's functions unchanged:

| Run | Result |
|---|---|
| `T12_M1_PrepareUV` | Finished, UV plate filled 195 + 5 uL on 8 channels |
| `T12_M2_ReadPlate` | Finished, 8 readings paired with their factors |
| `T12_M3_Normalize` | Finished, volumes matching `tools/normalize.py` |
| `T12_M4_Normalize` | Finished, 7 usable wells pipetted, 1 skipped |
| `T12_M5_DaughterUV` | Finished, daughter UV plate and its file |
| `T12_Reuse` | Finished, `PrepareUVPlate` and `Transfer` unchanged |

Alone on made-up inputs: module 4 on a hand-written three-row volumes file
gave 4 aspirates for its 2 usable wells and wrote all 3 rows; module 2 on a
reader file naming the wrong well aborted with the message above.

## What this taught

- **A library of our own works, and the editor can still read it.** Same
  shape as Hamilton's own: signatures with empty bodies under
  `#ifndef HSL_RUNTIME`, the real code under `#ifdef HSL_RUNTIME`. The
  compiler defines `HSL_RUNTIME` for a run, so one file serves both.
- **Include it by absolute path.** A bare name is looked for in the Library
  folder only, and a copy beside the method is not found.
- **A library file must be CRLF throughout.** A stray LF inside one function
  body makes VENUS say *"Check sum verification of file ... failed"*, which
  points at the file and not at the line. The checksum our own signer writes
  verified fine; the file still has to be written the way VENUS reads it.
- **The channel pattern has one character per channel on the arm, not one
  per sample.** Four samples is `"11110000"`, and `"1111"` is refused with
  *"cannot be executed on a device with 8 channels"*.
- **Automatic tip counting advances the rack by the width of the pattern.**
  A one-channel transfer burns eight tips a pick-up and the rack is empty
  after twelve. The library counts tips itself instead, taking the next
  position as a `variable&` the caller keeps, so a method that pipettes one
  well at a time uses one tip at a time.
- **`SetCount` on a tip rack is a trap.** Setting it to the sample count
  leaves the rack empty after the first pick-up; the rack keeps its own
  count and the method should leave it alone.
- **Jet dispense is mode 1.** Mode 0 is jet part-volume, and the water jet
  liquid class refuses it: *"Different dispense mode used."*

## Still open

- A library call is written as a Submethod Call step, because the parameter
  layout of the Library function call step is not known yet. It runs and
  reads correctly in the trace; how it draws in the Method Editor has not
  been seen, since the editor is still ungranted.
