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

## Still open: the Submethod Call step

A method that calls a submethod or a library function still refuses to open.
The editor asks for keys the generated step does not carry, one at a time:

| Key added | Next complaint |
|---|---|
| - | `could not find a value for key ReturnValue` |
| `1ReturnValue` | `... key FunctionPars` |
| `1FunctionName`, `(FunctionPars )` | `... key -534642685` |

The keys are the step's own, held in its DLL, so guessing them one error at a
time is the wrong way round. The right way is the one Cyrus suggested in
December: make the step once in the editor and read what it wrote.
`T15_CallProbe` is the method to do it in - it opens, and it already has a
local submethod `AddTwo` waiting in its `.sub` for a call step to be dropped
beside it. Inserting that step needs the mouse on the toolbox, which the
background tools are not allowed to do.

Until then, tasks 11 and 12, and any method calling the library, run
correctly but cannot be opened. Tasks 2 to 10, 13 and 14 open.
