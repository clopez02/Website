# Task 7: the method stays fixed, a file carries the work

A worklist is the third shape a method can be handed over in. The scientist
writes a CSV, the operator edits it, and the method never changes:

    source,target,volume
    A1,A1,50
    B1,B1,0
    C1,C3,25
    D1,E7,40

`T07_Native` makes one transfer per row, skips the rows whose volume is zero,
and refuses a file it cannot run before it initialises the instrument.

## Reading a file is a step, not code

The editor's General Steps toolbox has a File family, and `File: Open` does
far more than open:

    file1.AddField(colsource, strSource, hslString, 255);
    file1.AddField(coltarget, strTarget, hslString, 255);
    file1.AddField(colvolume, strVolume, hslString, 255);
    file1.SetDelimiter(",");
    if( 0 == file1.Open(strWorklist, hslRead) ) { ... }

Each `AddField` ties a **column of the file** to a **variable of the method**,
matched by the name in the header line, so the order of the columns in the
file does not matter. After that every `File: Read` fills those variables with
the next row. `File: Close` closes the handle and drops the fields.

Three things about it are easy to get wrong:

- **The column name is an expression, not a literal.** `AddField(source, ...)`
  reads a *variable* called `source`. The editor notices and offers to declare
  it, which is why it asks "Add the following variables?" and then puts
  "initialize Variable source before usage" on the to-do list. The builder
  gives each column a variable of its own (`colsource = "source";`) and sets it
  before the open.
- **Do not name the variable after its column.** The editor's own dialog
  happily writes `AddField(volume, volume, hslFloat)`, where the name and the
  value are the same variable. Nothing warns you.
- **Line one is always the header.** The dialog has a "No header row" box, and
  it makes no difference to the driver: the first line is consumed either way.
  A method that wants to check the header itself cannot.

## Reading the file twice is what makes the check worth having

`File: Read` raises a runtime error at the end of the file, and the Loop step
counts a fixed number of times, so there is no `while (!Eof())` to write. The
method reads the file twice instead:

1. **Before Initialize**: open, loop up to 384 times guarded by
   `0 == file1.Eof()`, read each row, check it, count it, close.
2. **After Initialize**: open again, loop exactly as many times as the first
   pass counted, and pipette.

The cost is reading a small text file twice. What it buys is that a bad file
costs nothing: the instrument has not moved, and the operator gets a message
and an `abort;`.

## What it rejects, and what the method cannot say itself

| The file | What happens |
|---|---|
| a well that is not on a 96 plate (`I3`, `A13`, `A01`) | `Row 2: the source well 'I3' is not a well of a 96 plate.` |
| the same target twice | `Row 2: the target well B2 is filled twice.` |
| a negative volume | `Row 2: the volume -5.0 is below zero.` |
| no rows at all | `The worklist has no rows.` |
| more than 384 rows | `The worklist has more than 384 rows.` |
| a missing column | VENUS stops at `File: Open` with `Item cannot be found` |

The last one is the one the method cannot dress up. A column the header does
not have makes `AddField` fail inside the step, and the run ends with VENUS's
own error naming a line of the `.med`. It is still a rejection before
Initialize, and nothing moves, but the operator has to be told separately what
the file should look like.

A well is checked by taking it apart rather than by matching a list, which is
also how the position is found:

    srcLetter  = StrLeft(strSource, 1);
    srcRow     = StrFind(strLetters, srcLetter) + 1;     // strLetters = "ABCDEFGH"
    srcColText = StrMid(strSource, 1, StrGetLength(strSource) - 1);
    srcCol     = StrIVal(srcColText);
    posSource  = (srcCol - 1) * 8 + srcRow;

and the row is rejected unless `strSource == srcLetter + IStr(srcCol)`, which
is what catches `A01` and `A1x` as well as `I3`.

`StrFind`, `StrLeft`, `StrMid` and the rest need the string library. The
editor keeps library includes above the `.res` include, one per line:

     namespace _Method { #include "HSLStrLib.hsl" }

`NativeMethod.libs` writes them there, and the editor shows an HSLStrLib group
in its toolbox afterwards, so it has understood them.

## One channel, one tip

With a channel pattern of `10000000` the step still *steps the sequence on by
eight*, because that is what a full column would use. After three transfers
the 16-position waste was exhausted:

    No more positions available in sequence 'ML_STAR.Waste'.

So the method tells both sequences where to stand before each transfer:
`Tips1000_1` to a counter of its own, and `Waste` back to 1. A single-channel
method that lets the tip sequence step by eight burns a rack of tips twelve
transfers in.

## Two things the agent can now do that it could not before

- **Read what the editor saves.** The Method Editor writes `.med` and `.stp`
  in the packed form, not the text form these tools write, so until now a
  lesson learnt in the GUI could not be read back. `hxtext.unpack` reads it:
  a DataDef is a pascal-string `"Kind,Name"`, a 2-byte version, a 4-byte token
  count and then the tokens, each a length byte and its bytes, where `0xff`
  means the length is the next two bytes instead.
- **Name any general step.** Every one of them is a registered class, and the
  registry gives the whole list: `HKLM\SOFTWARE\Classes\WOW6432Node\CLSID`,
  default value `Hamilton Method Editor Compound Step <...>`. See
  [the general steps](general-steps.md).
