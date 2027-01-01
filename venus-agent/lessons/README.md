# Lessons

One note per task, named `NN-short-name.md`, including tasks that
failed:

- **Tried:** what was built, in one or two lines
- **Failed:** the exact error or wrong trace line
- **Cause:** what was wrong, and how that was confirmed
- **Do next time:** the rule, copied into the playbook if it is general
- **Not checked:** what this run did not prove

| Note | What it covers |
| --- | --- |
| [00-practice-deck.md](00-practice-deck.md) | building the practice layout, and how channels address wells |
| [01-editor-native.md](01-editor-native.md) | what an editor-native method is made of, and how to write one |
| [02-06-writing-hsl.md](02-06-writing-hsl.md) | writing HSL that runs: sequences, liquid classes, arrays, inputs |
| [02-06-editor-native.md](02-06-editor-native.md) | the same five tasks written as methods the editor opens: where the step templates come from, key tags, variable bindings |
| [07-worklists.md](07-worklists.md) | a fixed method driven by a CSV: the File steps, reading the file twice so a bad one is refused before Initialize, one tip per transfer |
| [08-dilution.md](08-dilution.md) | a UV plate from one dilution factor: how many stages, every volume from three settings, and the integer-division trap |
| [09-head384-iswap.md](09-head384-iswap.md) | the CO-RE 384 head and the iSWAP as native steps: where their blocks come from, the Variables group that decides the target, splitting a volume into strokes |
| [10-errors.md](10-errors.md) | what an empty rack, a wrong target and an operator abort do to a headless run, and why the tips come off in the abort handler |
| [11-submethods.md](11-submethods.md) | a function of the method's own: where it lives, how results come back, and what it keeps out of the variable list |
| [12-modules.md](12-modules.md) | the five-module workflow in both shapes, our own HSL library, and the tip counting that goes with it |
| [13-workcell-file.md](13-workcell-file.md) | a whole workcell run out of a parameter file, with no dialog, and why a file needs more checking than a menu |
| [14-big-volumes-and-tips.md](14-big-volumes-and-tips.md) | splitting a row too big for the tip, and the rule for when one tip carries on to the next row |
| [15-reading-while-the-arm-works.md](15-reading-while-the-arm-works.md) | overlapping a device's wait with the next plate's pipetting, the timer type, and having the method write down its own evidence |
| [16-a-reader-we-do-not-have.md](16-a-reader-we-do-not-have.md) | what the install has instead of a plate reader, and the one seam a method should see |
| [17-pooling-into-one-vessel.md](17-pooling-into-one-vessel.md) | many wells into one vessel: a tip per source, the capacity check before anything moves, and why one well means one channel |
| [opening-in-the-editor.md](opening-in-the-editor.md) | what the Method Editor refuses that the runtime accepts, and what a generated method looks like once it opens |
| [general-steps.md](general-steps.md) | every general step and the class that names it, read out of the registry |
