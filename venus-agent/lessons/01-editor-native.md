# Task 1: what an editor-native method is made of

Ran on 2026-12-28, VENUS 6.4.0.1914, on copies of Hamilton's own
`Demo_Movements` and `TraceLevel Demo`. Nothing vendor-supplied was changed.

## The three files have to agree

| File | Holds | Form |
| --- | --- | --- |
| `.hsl` | the code, and the order of the steps: one marker block per step | plain text |
| `.stp` | the parameters of every **instrument** step, keyed by the step's guid | binary HxCfgFile |
| `.med` | the diagram picture, plus the parameters of every **general** step (set variable, loop, sequence position) | binary HxCfgFile |

A step is a marker block in the `.hsl`:

```
// {{ 4 1 0 "5f1eab6d_20b8_47c9_99c47bfc231f6061" "ML_STAR:{149227F1-42F6-45d3-A8D9-5B97230BA8FF}"
{
	variable arrRetValues[];
	arrRetValues = ML_STAR._149227F1_42F6_45d3_A8D9_5B97230BA8FF("5f1eab6d_20b8_47c9_99c47bfc231f6061"); // Head384Aspirate
}
// }} ""
```

The guid is the key into `.stp` (instrument steps) or `.med` (general steps);
the CLSID says which step it is. A general step carries its code inline
instead, so a loop is two blocks that share one guid, one opening `for(...) {`
and one closing `}`.

The binaries are length-prefixed strings, key then value: one length byte, or
`0xFF` and a little-endian uint16. A key starts with a type tag, `1` text or
`3` number; `(name` opens a group and a lone `)` closes it. Each step is a
top-level key `HxPars,<guid>` whose value is `\x03\x00` and a uint32 count of
the tokens under it. `tools/hxbin.py` reads and patches both.

## What was tried, and what came back

| Test | Result |
| --- | --- |
| Open a `.hsl` in the Method Editor with no `.med` | Refused: "Invalid File". A `.med` is required |
| Delete one step's marker block from the `.hsl`, keep the 7-step `.med` | The editor listed 6 steps. **The `.hsl` is what the editor reads**; the `.med` only has to hold an entry per step |
| Rename a step's guid in the `.hsl` alone, or in `.hsl` + `.stp` | "Unable to find a Data Definition whose name and instance match HxPars and ..." |
| Rename it in `.hsl` + `.stp` + `.med` | Opened clean, and ran: Finished, 0 errors |
| Add a step: a new marker block plus a cloned `.stp` section with a new guid | The editor listed 8 steps, the new Tip Eject among them |
| Change a volume: `5-534183924` from `20` to `37.5` in the `.stp` | The trace said `37.50 uL`. Finished, 0 errors |
| Add a variable, a loop of 2, and two sequence-position steps by hand | Ran: Finished, 0 errors, 2 aspirates. The editor drew the loop indented with its own End Loop row |
| Save it from the Method Editor under a new name | The saved `.hsl` was **byte for byte** what was written by hand, apart from the footer. It ran again: Finished, 0 errors |

## Mistakes that cost a run

- **A section does not end at the next `HxPars,`.** A method file also holds
  `HxPars,HxMetEdData`, `HxPars,HxMetEd_MainDefinition`, `HxPars,HxMetEd_Outlining`
  and `HxPars,HxMetEd_Submethods`, whose keys are shorter than a guid. A clone
  that ran to the next guid carried those along and planted a second copy of
  them. Use the section's own token count to find its end.
- **Append a section beside the others, not at the end of the file.** The group
  that holds them closes with its own tokens; anything after those is outside
  it, where the editor does not look. Count it in by raising the uint32 just
  before the first section.
- **The run and the editor want different things.** `execution/analyze` takes
  the `.hsl` path, never the `.med`, and it never asked for the general steps'
  `.med` entries. The editor does. A method that runs is not yet a method a
  scientist can open.
- **Automatic sequence counting runs out.** A loop over a single 384 plate
  aborted on its second pass with "No more positions available in sequence
  ML_STAR.MP01". A Sequence: Set Current Position step at the top of the loop
  body fixed it.

## Still open

A native **Custom Dialog** step was not built: no installed method has one to
copy, and the only way to get the template is to drag one in once in the
Method Editor and read its `.med` section. Task 6's menus run today through
`InputBox` in hand-written HSL, which works but shows the editor nothing.

## What it means

Three of the four tests pass outright and the fourth, the loop, passes with a
sequence reset. The route is the first one in the task: **the agent writes
complete native methods.** It writes the `.hsl` itself and clones step
sections from methods VENUS wrote, because every parameter name in the
binaries is a number like `-534183924` and only a real step knows its defaults.
