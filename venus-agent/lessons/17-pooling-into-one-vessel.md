# Pooling: many wells into one vessel

Task 16. `tools/t16_pooling.py` writes and checks the method,
`tools/build_pooling_deck.py` writes the worktable it runs on.

The case, from the Logistics agent: 200 uL from A1 and A7, 300 uL from B5
and C6, 100 uL from H2 and H4 of a 96-well 2.2 mL deep-well plate, into one
well of a new deep-well plate. 1,200 uL in all.

## What makes pooling its own task

A transfer with a constant target would be a one-line change to task 7. What
is actually different is the vessel:

* it **fills as the run goes on**, so the dispense has to stay out of what is
  already there, and any mix at the end is measured against a volume that did
  not exist when the method was written,
* it **has a capacity the picks can exceed**, and the method is the only
  thing in a position to notice before liquid moves,
* it is **one well**, and one well can only be reached by one channel.

## A tip per source well

The picks are meant to meet in the pool and nowhere else. A tip that has been
in A1 and then goes into A7 leaves some of A1 behind in A7's well, which is
contamination of the *source*, and the source plate usually outlives the
pool. So: six picks, six tips, plus one more for the mix. Seven on and seven
off, checked in the trace.

This is playbook rule 13, and `tools/check_plan.py` runs over the plan before
a line of the method is written. The generator refuses to build a plan the
checker rejects, which is why the rule cannot quietly rot.

## The vessel is checked before anything moves

The picks file is read twice. The first pass sums it, validates every well
name and every volume, and compares the total with the vessel's working
volume - all before the Initialize step. `python t16_pooling.py --run
--overflow` builds the same method with a 1,000 uL vessel and the same 1,200
uL of picks: the run ends **Aborted** with no tip pickup and no aspirate, and
no pool log is written. VENUS also logs "Instrument not initialized" on that
path, which is true and harmless: nothing was initialized, because nothing
was meant to move.

The working volume is a setting, not the labware's brim. `Qia_96_DW` holds
about 2.7 mL to the rim; `build_pooling_deck.POOL_VESSEL_UL` is 2,000. A pool
filled to the rim cannot be mixed.

## The dispense does not touch the pool

`HighVolume_Water_DispenseJet_Empty`, with liquid following off. The tip
stays above the surface and the liquid falls in. A contact dispense into a
pool would put every earlier well onto the outside of every later tip, which
is the same contamination the fresh tips were bought to avoid.

## A pick bigger than the tip

Same rule as task 14: equal cycles, none over the tip's working volume, all
adding back to the pick. None of these six picks needs it at 900 uL, so the
rule is proved by shrinking the tip instead of inventing a bigger pick.
`--split` sets `volTipMax` to 150: the 200s become 2 x 100, the 300s 2 x 150,
the 100s stay whole. Ten transfers, still 1,200 uL, still seven tips - a
split never costs a tip, because it never changes the source well.

## The mix, and how big it may be

Three cycles of 500 uL, aspirated and dispensed in the pool itself on a tip
of its own, after the last pick. 500 is below the 1,200 that is in the well
by then, which is playbook rule 14; the method refuses to start if
`volMix >= volTotal`. Explicit cycles rather than the step's own MixVolume
and MixCycles parameters, because the cycles show up in the trace as
aspirates and dispenses and the parameters do not. Giving our generator the
native mix parameters is worth a later probe.

## One well means one channel

The channels are 9 mm apart and a well is 9 mm wide, so eight of them cannot
share one well. Pooling into a well is serial, and no amount of method
writing changes that. Channels can pool together only when the vessel spans
the column they sit on - a trough, or a reservoir the width of a plate. That
is a property of the geometry, and it is the first thing to establish when
someone asks for a faster pool.

## The runs

| run | what it shows | result |
| --- | --- | --- |
| `--run` | the pool itself | Finished, 103 trace lines, 0 errors; 6 picks, 1,200 uL, 7 tips. PASS |
| `--run --split` | a 150 uL tip forces splitting | Finished, 119 trace lines, 0 errors; 10 transfers, still 1,200 uL and 7 tips. PASS |
| `--run --overflow` | a 1,000 uL vessel | Aborted before any pipetting, no log written. PASS |

The method also writes `modules/pool-log.csv`: one row per cycle with the
source, the pick, the cycle number and the running total, ending at 1,200,
and a last row for the mix. The trace proves what moved; the log proves what
the method believed about the pool while it was moving.

## What was not checked

Accuracy. Simulation says nothing about whether 200 uL left A1. It also says
nothing about foaming, which is the real risk of jetting 1,200 uL into one
deep well, or about whether three 500 uL cycles actually homogenize a pool of
six unequal picks. Those are bench questions.
