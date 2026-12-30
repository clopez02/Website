# Lesson 11 -- tips, after being corrected

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, Test mode, no
instrument. Tags are the playbook's: **Ran**, **Read**, **Untested**.

Cyrus read the practice methods and found that **every one of tasks 1-9
handled tips wrongly**, in two ways at once. Both ran clean and reported
success, so nothing in the ladder caught them. This is the fifth and sixth
entry in the list of things on this platform that pass while being wrong.

## What was wrong

**1. `Set Tip Type` is not how you pick up tips.** The real commands are
**Load Tips** with motion profile `Tip Load`, and **Eject Tips** with
`Tip Eject`. The workspace says so plainly once you count: **120 `Load Tips`
steps against 6 `Set Tip Type`**, and all six of those set `tipTypeName` to
`None`.

That is what `Set Tip Type` is actually for -- **clearing the head**, not
loading it. `900 DDX96 VVP LiquidOQ 150uL` has `Set Tip Type(None)` at step 3
and `Load Tips` at step 4, which is the whole pattern in two lines.

**2. The tip box was teach labware.** Every practice method placed
`Teach96_DDX`, which exists for **physically teaching coordinates** and is
not meant to be aspirated or dispensed from. The workspace's tipbox
definitions mark it `Display=false`, and the only real one defined here is
`DDX-96-1250F` -- which is still the **placeholder** from task 0.

Together these meant the practice methods **never picked up a tip at all**.
`Set Tip Type(Teach96_DDX)` simply told the simulator the head was already
holding teach tips, and it pipetted happily with them.

## The pattern that is right

```
Set Tip Type(None)        <- clear the head
Load Tips  (Tip Load)     <- from a real tip box
Aspirate / Dispense
Eject Tips (Tip Eject)
```

**Ran**, as `AGENT Tips Clean 9f2d.met`:

```
[Load Tips] No current tip.
[Load Tips] Tip loading depth for tip type 'DDX-96-1250F' is 26.0 mm.
[Load Tips] Current tip 'DDX-96-1250F'.
Aspirate  {'A01': 30.0, 'B01': 30.0}
Dispense  {'A01': 30.0, 'B01': 30.0}
[Eject Tips] ... using motion profile 'Tip Eject'.
[Eject Tips] No current tip.
```

## Which box, and where the tips go afterwards

**Read, from Cyrus.** Two kinds, and they differ in where the tips are
ejected:

- **Buffer tips** are named by reagent -- `TipsBuff_01`, `TipsBuff_02` -- and
  **ejected back into their own box**, because the same tips can serve the
  same buffer all run.
- **Disposable sample tips** come from boxes `TipsDisp_1 ... X` with a
  counter stepped `t += 1`, so a contaminated tip is never picked up twice,
  and they are **ejected to waste**.

In a method the box is usually chosen by **`plateVariable`**, not by name:
the workspace uses `TipSource` 183 times against naming a box outright. That
is what makes the counter possible.

## Waste at Loc_36

**Cyrus, 2026-12-29:** *"let's make Loc_36 Waste on our worktable for
TipsDisp"*. The workspace defines exactly one waste labware, `Waste`, and
**none of its 67 locations had `IsWaste` set**. `Loc_36` now does.

**Ran**, as `AGENT Tips Waste 4a10.met` -- disposable tips loaded from
`TipsDisp_1` at `Loc_04` and ejected to `Waste_01`:

```
[Eject Tips] Plate 'Waste_01' ... height: 15.00 mm.
[Eject Tips] Plate is at location 'Loc_36' (-726.98, -530.97, -218.82)
[Eject Tips] No current tip.
```

**Honest limit:** the run does not prove the `IsWaste` flag was read. The
ejection needed the *labware* placed at `Loc_36`, and that alone may be
enough; MM4 caches workspace configuration while a workspace is loaded, as
lesson 09 found for variables. The flag is set correctly for whenever MM4
next reads the file.

`WasteHeight` is left at `0`, and it is a **real Z value**. It belongs with
the other task 0 placeholders that must be settled before this workspace
goes near an instrument.

## The simulated head keeps its tips between runs

**Ran, the hard way.** The first corrected method failed:

```
Command 'Load Tips(VVP96)': Command 'Load Tips(VVP96)' can not have an
existing tip type
```

Nothing was wrong with it. The *previous* run had set a tip type and never
ejected, and that state **survived into the next run**. This is why
`Set Tip Type(None)` belongs at the top of a method rather than being
optional tidiness, and why "tips loaded and never ejected" is now a
check rather than a style note.

## And a stale method, again

The second attempt failed the same way, reporting the error at **line 2** --
but line 2 of the corrected file is `Set Tip Type`, not `Load Tips`. MM4 had
run the **old version from its open tab**. Writing to a filename MM4 had
never opened ran the new one first time.

Cyrus's rule, and it is now in the playbook: **save and close a method in MM4
after generating it, before generating the next**, and look in MM4 to check
the version is the one you think it is.

## What is checked now

`tools/tipfix.py` and `methodcheck.py` catch all of it:

| | |
| --- | --- |
| pipetting from teach labware | caught |
| pipetting with no `Load Tips` before it | caught, once |
| `Set Tip Type` to anything but `None` | caught |
| the wrong motion profile on load or eject | caught |
| tips loaded and never ejected | caught |

Pointed at my own work it finds the bug in **15 of the methods** written
during tasks 1-9 that pipette at all. They are left as they are, as fixtures: a checker that
cannot fail on real input has not been tested.
