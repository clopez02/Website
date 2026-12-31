# A plate reader step, with no plate reader

Cyrus asked, on 2026-12-31, for a native plate reader in the VENUS install
to mimic the read with, and for open SiLA drivers if there was none.

## There is none

The installed device libraries are `HSLBarcodeReader`, the Hamilton heater
shaker, `HSLVacuuBrandPump`, DeckWatch and the Nimbus gripper proxies. The
Method Editor's toolbox offers Custom Dialog Steps, Microlab Power Steps,
Scheduler Steps and ML_STAR, and nothing else. There is no absorbance
reader to drive, and nothing to add to the native step list.

Of the open drivers, SiLA 2 has almost nothing for absorbance: the only
reader on the SiLA Awesome list is a PerkinElmer EnVision server with a
Windows REST bridge. PyLabRobot is the live one, driving a BMG CLARIOstar
over USB with a v1 rewrite in progress. Neither makes a VENUS step; both
are Python on the outside, so either would be reached through PyBridge or a
small service, not through the toolbox.

Cyrus chose between them on 2026-12-31: no hardware is picked yet, this is
a proof of concept to pitch, so whichever has the most documentation wins.
That is PyLabRobot. `FinishRead` takes a plate, a wavelength and an output
file on purpose - the same vocabulary as PyLabRobot's
`read_absorbance(plate, wavelength)` - so filling the seam is a PyBridge
call inside that one function.

## What to do instead: one seam, honestly marked

`PlateReaderLib` is the agent's reader. A method calls

    PlateReaderLib::StartRead(tmrRead, readSeconds);
    ... fill the next plate ...
    PlateReaderLib::FinishRead(tmrRead, plateId, wavelength, wells, outFile);

and everything a reader decides lives inside those two: how long it holds
the plate, how the wells are named, what the file looks like. Today the
read is a timer and the values are invented. The day a reader arrives, the
body of `FinishRead` changes and no method that calls it does.

Two halves rather than one call, because a reader holds a plate for
minutes: split, the arm fills the next plate in between. See
[15-reading-while-the-arm-works.md](15-reading-while-the-arm-works.md).

**Everything it writes says it is invented.** Every row carries
`source,simulated`, and the checker fails if a row does not. An invented
number that travels without that column is the one way this work could
mislead someone later.

## What it is not

Our libraries are not toolbox steps. A Hamilton library gets its own icons
in the toolbox from a `.stp` file and a bitmap per function; ours have
neither, so a call appears in the method as a call, not as a named step
with a dialog. Giving the agent's library real toolbox steps is its own
task, and the probe for it is the same as for any other step: make one in
the editor and read what it wrote.
