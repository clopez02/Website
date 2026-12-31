# Opening a generated method in the Method Editor

Until 2026-12-31 every method the agent wrote had been verified by running it
and reading its trace, and **none had ever been opened in the Method Editor**.
Cyrus granted the editor and the first method failed to open at once. Three
things the runtime accepts and the editor does not, all now fixed, and one
still open.

## 1. The editor opens the `.med`, not the `.hsl`

Handing `HxMetEd.exe` the `.hsl` gives

> Found #include'...' 'globaldeviceML_STAR(...)' on line 2 ... while looking
> for HxCfgFile keyword.

It is reading the file as a configuration file, because the document it opens
is the `.med`. The `.hsl` is the code the `.med` points at.

## 2. No token may be longer than 80 characters

> The name, number, or similar token, at position 81 in line 4 ... has too
> many characters.

A full path is one token, and
`"C:\\Program Files (x86)\\Hamilton\\Methods\\VenusAgent\\VenusAgentPractice.lay"`
is 80 characters on its own. Hamilton's own methods never write one: they name
the layout `"DNA_Formulation_Workcell.lay"`, relative to the method's folder.
The generator now writes the layout and our own library the same way,
`"..\\VenusAgentPractice.lay"` and `"..\\VenusAgentLib.hsl"`, and the runtime
is just as happy with them.

## 3. The file starts with its own `.res`, and libraries go further down

An editor-native method begins

    #include "<name>.res"
    global device ML_STAR ("<layout>.lay", "ML_STAR", hslTrue);

and every library include sits inside the `TemplateIncludeBlock` lower down,
next to `HSLMETEDLib.hs_`. The generator used to put library includes above
the `.res` line, which made the editor fail the same way as (1).

## What the editor shows now

`T14_Native` opens and draws as a method a scientist can read: numbered rows,
`Assignment` with its `X=0` icon, `File: Open`, `File: Read`, `File: Close`,
`Loop` and `End Loop`, `If, Else` and `End If` with their nesting lines,
`User Output`, `Abort`, `Initialize (Single Step) on ML_STAR`,
`Sequence: Set Current Position`, and
`1000ul Channel Tip Pick Up (Single Step) on ML_STAR`. The `OnAbort` tab is
there beside `Method`. Nothing is a code block: every step is a real step.

## The Submethod Call step, learned from the editor

A method that calls a submethod would not open either. The editor asked for
one missing key at a time - `ReturnValue`, then `FunctionPars`, then
`-534642685` - and those keys live in the step's own DLL, so guessing them
one error at a time was the wrong way round. Cyrus gave the screen for a few
minutes instead, and the step was made once in the editor and read back.

Two things were missing, not one.

**The `.med` has to register the submethod.** Writing the function into the
`.sub` is not enough: a submethod the `.med` does not list is invisible, it
gets no tab, and a call to it cannot be opened. The register is the
`HxMetEd_Submethods` block, one entry per submethod, each carrying its
parameter names and their directions (`3-533725166`: 1 input, 2 in and out,
3 output), with `OnAbort` last and marked `3-533725172 1`.

**The call step carries the call, not just the code.** Beside the code it
holds `1FunctionName`, `3FieldCount`, a `FunctionPars` group with one entry
per parameter (its name, its direction and the `.sub` it lives in), a
`ParamValue` group holding the arguments as `Value.0`, `Value.1`, and a
`Variables` group binding each argument to its `ParamValue` slot. That last
group is what makes the editor show the arguments, and what lets a rename
follow the call.

Both are in `tools/hslnative.py` now, taken from a step the editor wrote.
`T11_Native` opens with its `DilutionStages` tab and the call drawn as
*DilutionStages of T11_Native*, with the green arrow a submethod call has.

`T12_M1_PrepareUV` opens as well, and its library call draws as
*PrepareUVPlate of T12_M1_PrepareUV*. The editor believes the function is a
local submethod, because that is the `.sub` the step names; the call runs and
reads correctly, but a Library function call step would be the honest one.
That step's parameters can be learned the same way whenever it matters.

Every method the agent has written now opens: tasks 2 to 14, the five
modules and the reuse method.

## How to learn the next step this way

`T15_CallProbe` is the probe. Make the step in the editor, save, and read
the `.med`: the step's own `DataDef` holds exactly what the generator has to
write. It is cheaper than reading errors one at a time, and it is what Cyrus
suggested in the first place.
