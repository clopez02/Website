# Lesson 16 -- task 14: pooling six wells into one

**Built on 2027-01-01 and NOT yet run.** MM4 was closed by the time
the build finished, so the remote API refused the connection. By the
standing rule this task is not done: a method counts as verified only
once it has executed. Everything below that describes a *run* is
marked as outstanding.

The task: 200 uL from A1 and A7, 300 uL from B5 and C6, 100 uL from
H2 and H4 of a 96-well 2.2 mL deep-well plate, combined into one well
of a second deep-well plate. 1200 uL in total.

## One fact decides the whole shape

A 96-channel head puts channel (i, j) over well (i, j). **One
destination well can therefore be reached by exactly one channel.**

That is not a limitation to work around; it is the geometry. Six picks
into one well is six serial aspirate/dispense pairs by channel A01,
and no arrangement of masking makes it parallel. Masking turns
channels off -- it does not move their liquid sideways.

So the question becomes: can one channel reach a source outside its
own row and column? It can, and MM4 has had the answer all along.

## rowOffset exists, beside the columnOffset from lesson 05

Lesson 05 found `columnOffset` by binding a variable in the Aspirate
dialog and diffing the saved file, and noted in passing that the
dialog's top line is **Plate | Column | Row**. The Row half was never
followed up.

Two pieces of evidence, neither of them a run:

The log has been printing it on every transfer since task 4 --

    [Lynx.Aspirate(VVP96).VVP96] Plate 'Buffer_01',
    column/row offset (0, 0), X/Y offset (0.00 mm,0.00 mm),
    height: 2.00 mm.

-- and the parameter block inside `MMHardware.dll` reads, in order:

    plate, plateVariable, rowOffset, rowOffsetVariable,
    columnOffset, columnOffsetVariable, xOffset, yOffset,
    xOffsetVariable, yOffsetVariable, height, heightVariable,
    motionProfileName, motionProfileNameVar

So `rowOffset` is real, it pairs with `rowOffsetVariable` by the same
rule as every other parameter, and there is a finer `xOffset`/`yOffset`
in millimetres underneath it. **This is read evidence, not run
evidence.** `AGENT Probe Offset.met` is built and waiting: one channel,
six offsets, and the log prints both what MM4 was told and the robot's
X/Y coordinates, so honouring the offset and ignoring it look
different. Wells are 9 mm apart, so a row offset of 7 should move Y by
63 mm.

The offset moves the head against the plate: channel (i, j) addresses
well (i + rowOffset, j + columnOffset). Channel A01 walks to each
source and always comes back to the same destination.

## What the method does

| | |
| --- | --- |
| Head | VVP96, channel A01 only, masked by the VI string |
| Tips | six, one per source well, each from its own box column |
| Transfers | six aspirate/dispense pairs, serial |
| Mix | 3 x 600 uL at the end, with the sixth tip, before ejecting |

## The four checks, and what each one found

**The pool against the vessel.** MM4's labware file stores *no maximum
volume* -- every definition in this workspace leaves the field out --
so the only honest capacity is the one the dimensions give. A square
8.25 mm well, 38.5 mm deep with 6.5 mm of V-bottom, holds

    8.25^2 x (38.5 - 6.5)  +  8.25^2 x 6.5 / 3  =  2325.5 uL

which is a good match for a plate sold as 2.2 mL. The build refuses
anything over 90% of that, so 1200 uL passes with room. Note the
definition used is `Abgene Storage 96 DWP`, not `96 DWP 2200uL Plate`
-- the latter carries the default shallow plate's geometry.

**Volumes over the tip.** Every pick goes through `split_volume`
against the 1000 uL working cap. The largest here is 300 uL, so every
pick is one pass and the loop that handles passes runs once. The check
is in the build rather than in my head: a pick of 2500 uL is refused
with "needs 3 passes" before a method is written.

**Dispensing without touching the pool.** This is the one that needed
real arithmetic. The pool rises as it fills, so a fixed dispense height
is wrong by the third pick. Each dispense height is computed from what
is *already* in the well -- before that pick, not after -- plus 3 mm:

| pick | volume | pool before | stands | dispense at |
| --- | --- | --- | --- | --- |
| A01 | 200 | 0 | 0.00 mm | 3.00 mm |
| A07 | 200 | 200 | 7.27 mm | 10.27 mm |
| B05 | 300 | 400 | 10.21 mm | 13.21 mm |
| C06 | 300 | 700 | 14.62 mm | 17.62 mm |
| H02 | 100 | 1000 | 19.03 mm | 22.03 mm |
| H04 | 100 | 1100 | 20.49 mm | 23.49 mm |

The finished pool stands 21.96 mm in a 38.5 mm well. The height is a
cube root inside the 6.5 mm taper and linear above it, which matters:
the first 147 uL buys far more height than the next 147.

**Mixing at the end.** 3 cycles of 600 uL, half the pool. Below the
pool volume, as asked, which keeps the tip in liquid for the whole
stroke. The mix is the one place the clearance rule is deliberately
*not* applied -- going into the liquid is the point of it -- and it
uses the sixth pick's tip, before that tip is ejected.

## What is outstanding

1. Run `AGENT Probe Offset.met` and confirm the log reports
   `column/row offset (6, 0)`, `(4, 1)`, `(1, 7)` and so on, with the
   robot Y coordinate moving 9 mm per row.
2. Run `AGENT Task14 Pool.met` and check the six aspirates name
   channel A01 at the right volumes, the six dispenses all land on the
   same destination offset, and the deck ends initialised.
3. Check 5, MM4's own save of this shape.

`methodcheck.py` passes on the 61-step method and 598 tests pass,
which says the method is well formed -- not that it pools anything.
