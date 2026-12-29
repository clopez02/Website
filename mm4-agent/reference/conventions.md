# House conventions

Cyrus's own conventions for MM4 work. These are not MM4 rules -- they are how
this lab's methods are written, so agent-written methods should match them.
Recorded 2026-12-29, from Cyrus.

## Variables

**Clear before you read.** Workspace variables are shared across methods and
persist between runs (see [`lessons/05`](../lessons/05-twelve-columns-one-loop.md)),
so a method that reads one before writing it can pick up a value from a
different method months ago. Cyrus's four-plate design calls a single C# script
with **modes**, and an `init` mode clears the variables it is about to use
before any step mode runs.

**Init also declares, not only clears.** It sets the locations a run will
iterate over, for example:

```
Locs_Vacs = 25+32+37+40
```

so the active slots for this run are fixed in one place at the start.

## Lists

**The delimiter is `+`.** Chosen because it is the least common character in
the files these methods parse, so it does not collide with worklist or barcode
content the way `,`, `;`, `|` or tab do.

**A skipped element is `&`.** A list is positional -- element *n* belongs to
slot *n* -- so an empty slot has to hold something rather than shorten the
list. When slot 2 is finished and slots 1, 3 and 4 are still going:

```
reqReagents = 02+&+03+02
```

Reading it: slot 1 wants reagent 02, slot 2 is done, slot 3 wants 03, slot 4
wants 02. Never collapse the gap, and never write an empty string for it: both
silently shift every slot after it.

MM4's own `ListBuilder` and `ListParser` steps take a `Delimiter` parameter, so
`+` goes there rather than being hand-split.
