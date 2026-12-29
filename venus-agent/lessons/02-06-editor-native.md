# Tasks 2 to 6, written the way a scientist opens them

Tasks 2 to 6 already existed as HSL (see [02-06-writing-hsl.md](02-06-writing-hsl.md)).
This is the same work written as editor-native methods: the Method Editor lists
every step, draws the loops indented, and an end user can change a volume or add
a step without touching code. Task 1 worked out
[how the three files fit together](01-editor-native.md); this is what it took to
write them from nothing.

The builder is [`tools/hslnative.py`](../tools/hslnative.py), on top of
[`tools/hxtext.py`](../tools/hxtext.py), which reads and writes the text form of
a `.stp` and a `.med`.

## Where the steps come from

Nothing here invents a step. The parameter names in these files are numbers, like
`-534183924` for an aspirate volume, and only a real step knows what belongs in
them. The one place on this machine that holds a real block for each 1000 uL
channel step is Hamilton's own SmartStep library:

    Library\SmartStepCustomizedErrorHandling\SmartStepCustomErrorHandling.stp

It is a text HxCfgFile, so a step is a copy of one of its blocks with a new guid
and new values. The aspirate block is 38 KB and 3300 lines, almost all of it
error handling for sixteen channel rows, and that is fine: it is carried across
unread, and VENUS gets the defaults it expects.

The general steps - Set Variable, Loop, If, Sequence: Set Current Position,
Sequence: Set End Position, Custom Dialog - carry their code in the `.hsl`
itself and have no `.stp` entry, so those are written out in full.

## What the library's blocks had to be changed into

The SmartStep blocks tie every value to a variable, because that is how a
SmartStep is driven from outside. A plain method wants literals, and four things
follow from that.

**The key's tag has to match the value.** A key is written tag-first: `1` text,
`3` integer, `5` float. A parameter bound to a variable is always `1`. Put `0`
behind a `1` key and the run stops with

    Integer value expected: '0' found in key AlwaysInitialize

so `1AlwaysInitialize` becomes `3AlwaysInitialize`, and `1-534183924` becomes
`5-534183924`. Sequence names, channel patterns and liquid classes stay `1`.

**A variable needs a line in the Variables group.** Keeping the tag at `1` and
writing a variable's name as the value is not enough on its own: VENUS reads the
name as text and the run stops with *"Floating point value expected but string
received ('volume')"*, or - worse - it reads it as zero and pipettes 0.0 uL
without complaining. The step's Variables group is what ties the two together.
Under `-534118398` goes one entry per variable, with a path to each place in the
step that reads it; under `-534118399` go the deck sequences the step points at.
For a volume that path walks into the channel rows:

    (volume
      (0  30 -534183936  31 1  32 -534183924 )
      (1  30 -534183936  31 2  32 -534183924 )
      ...

**Every channel row needs a value, not only the ones in use.** There are sixteen
rows whatever the channel pattern says, and VENUS checks them all before it
starts. Leave the unused ones holding the library's variable name and the run
stops on the first of them.

**A channel pattern must never be left as a variable name.** It is read one
letter at a time, so the name `tipPickupChannelVariable` gives

    Exception of type 'System.ArgumentOutOfRangeException' ... Actual value was t

## What each task needed

**T02, one channel.** Five steps, literals throughout. The trace matches the HSL
version: `> channel 1: PlateRear, A1, 50.0 uL`.

**T03, one column.** Eight channels with a volume each. The channel rows live in
the group `-534183936`, one sub-group per row named for its number, `1` being
channel 1. The aspirate and the dispense do not share a key for it: aspirate is
`-534183924`, dispense is `-534183908`. Setting only the aspirate leaves every
channel dispensing the first volume, which the trace shows plainly and no error
ever mentions.

**T04, the loop.** The body is written once. A loop is two marker blocks sharing
one guid and one `.med` entry, one opening the `for` and one closing it. The
waste holds sixteen positions, so the loop puts it back to the first each pass.
Twelve passes, 0 errors, four steps on the screen instead of forty-eight.

**T05, a whole plate from a sample count.** No channel-pattern arithmetic at all.
A Sequence: Set End Position step cuts each sequence to the sample count, and the
steps use *all sequence positions* as their channel use, so the last column takes
only the channels it has wells for and VENUS works that out itself. The loop runs
`(samples + 7) / 8` times - HSL divides integers, so that rounds up. 8, 20 and 96
samples give 8, 20 and 96 wells in 1, 3 and 12 passes.

**T06, the menus.** A Custom Dialog step asks for the number of plates, the
samples on each and the volume before anything moves. The dialog is built from
XAML held in the step itself, and it draws and runs: the trace reads
`Custom Dialog | <Run setup>, Closed with: <1>`. An autoclose timeout lets a run
go through unattended.

**A box is tied to a variable by code, not by the XAML.** This cost a while:
Hamilton's own `HxVariableBinding`, written into the window's resources by hand,
does nothing at all - not for a control, not for the dialog's return value,
whether the operator presses OK or the autoclose fires. Binding one in the Method
Editor's own dialog editor and reading back the file gave the answer. The
editor's "In/Out" means the step sets the variable into the box before the dialog
shows and reads it back after it closes, in the step's own code:

    handle.InitCustomDialog( "<guid>" );
    handle.SetCustomDialogProperty( "numvolume.Value", volume );
    handle.ShowCustomDialog();
    volume = handle.GetCustomDialogProperty( "numvolume.Value" );

The control id, `numvolume`, is the `Name` in the XAML, and `.Value` is the
property the box holds. Proven by raising the volume box to 15 and pressing OK:
the run pipetted 15.0 uL. The defaults are set before the dialog, so the operator
opens it on sensible numbers rather than zeros.

## Two traps that cost a run each

**A real newline inside a value destroys the file.** One value to a line means a
newline splits it in two and the value is lost. VENUS reports the whole file as
a failed checksum, which says nothing about the real cause. These files spell a
newline inside a value as `\n`, and `hxtext` now escapes and unescapes on the way
in and out.

**The editor is stricter than the runtime.** A `.med` with a stray newline ran
perfectly well and was refused by the Method Editor with that same checksum
message. A method that runs has not been shown to open.

## What it comes to

| Method | Steps in the editor | Run |
| --- | --- | --- |
| T02_Native | 5 | Finished, 1 aspirate, 0 errors |
| T03_Native | 9 | Finished, 2 aspirates, 8 volumes each, 0 errors |
| T04_Native | 7, one loop | Finished, 12 aspirates, 0 errors |
| T05_Native | 13, an If and a loop | 8, 20, 96 samples: 8, 20, 96 wells |
| T06_Native | 19, a dialog and two loops | Finished, 12 aspirates, 0 errors; typing 15 in the box pipettes 15.0 uL |
