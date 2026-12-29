# This PC

Everything here is true of Cyrus's machine on 2026-12-29 and may not be true of
another. Check before relying on any of it.

## The install

- MethodManager4, modules reporting **1.4.9557.23773** (Add/Remove Programs says
  version 1.00.0008), installed 2026-12-29.
- Program: `C:\Program Files (x86)\Dynamic Devices\MethodManager4\MethodManager.DX.exe`
- Device and component DLLs: `...\MethodManager4\Libraries\{Devices,Components,3rdPartyLibraries}`
- Also installed: `C:\Program Files\Dynamic Devices\Dispenser Control Monitor 4`
- Installer source, if it is ever needed again:
  `C:\Users\cyrus\AppData\Local\Downloaded Installations\{0D2DD1F9-91A0-40CA-B2C8-5E2B2AA7D272}\MethodManager4.msi`

## Where MM4 keeps things

| Path | What |
| --- | --- |
| `C:\MethodManager4\Workspaces\` | Workspaces. The default, and MM4 offers it when no workspace is configured |
| `C:\MethodManager4\Help\` | The manuals and the training decks, including `MM4 User Manual.pdf` |
| `C:\ProgramData\MethodManager4\methodmanager.server.config` | The TCP server. `TcpServerEnabled` is **False**, port 47000 |
| `C:\ProgramData\MethodManager4\Processes\` | Runtime state |
| `%LOCALAPPDATA%\MethodManager4\methodmanager.config` | App settings. **Per user, not in ProgramData**, despite the paths compiled into the exe |
| `%LOCALAPPDATA%\MethodManager4\mmLayout.xml` | Window layout |

Nothing under `ProgramData` holds labware, whatever it looks like.

### The unattended-start settings

`methodmanager.config` is an `MMAppSettings` document, and three of its
properties are the nearest thing MM4 has to a command line. They are all empty
here:

```xml
<Simple name="StartupUser" value="" />
<Simple name="StartupMethod" value="" />
<Simple name="StartupInitialize" value="" />
```

alongside `WorkspaceRepositoryPath` = `C:\MethodManager4\Workspaces`,
`LastWorkspaceName` = `LO5042`, `ShowLoginAtStart` = `True` and
`LoadDdiDefaultLabware` = `True`. MM4 ships no `MethodManager.DX.exe.config` and
the executable carries no command-line switches, so this file is how a run is
set up without clicking. **Untested:** whether these three actually open and
start a method, and whether they can do it in Test mode.

### MM4 crashed on its first launch here

At 10:52 on 2026-12-29, the first launch died with a
`System.NullReferenceException` in `MethodManager.DX.Views.Main.MainForm.UpdateEnables()`
called from `OnIdle`, while an error dialog was already being shown. Dump at
`%LOCALAPPDATA%\CrashDumps\MethodManager.DX.exe.27512.dmp`. Launching again at
10:58 worked and wrote the settings file. So a crash on the very first start,
before a workspace has been chosen, is not an install fault -- start it again.

## The workspace

`C:\MethodManager4\Workspaces\LO5042`, from `~/Downloads/DD.zip` -- a real
instrument's export, not a sample.

- Devices: `Logic` (core), `Lynx` (liquid handler), `AutoFill`.
- One gantry arm, `Left`, reference tool `VVP96`: a 96-channel head, max volume
  1250 uL, mandrel type `LV`.
- Axes `XL`, `YL`, `ZL` are Warp3 units at **10.0.0.161, .162, .163**, the VVP96
  at **10.0.0.178**, over TCP. **None of them is on this network**, so hardware
  initialization always fails here. The workspace still loads.
- Labware: 26 plates in `User.Labware.config`, 3 tip boxes in
  `User.TipboxType.config`, 3 tip types in `User.TipType.config`.
- Run logs land in `Workspaces\LO5042\Output\LO5042_<date>_<time>.log`.
- Methods in `Methods\`, submethods in `Methods\Submethods\`, C# in `Scripts\`.

### The placeholder tip box

The workspace as exported was **missing** the `DDX-96-1250F` tip box, Id
`c9792d9f-b5fd-4c35-8b26-c9afde1f204b`, which `NGS Multiple Column Types_GN.met`
needs at twelve deck locations. With Cyrus's go-ahead on 2026-12-29 a
**placeholder** was added to `User.TipboxType.config` and `User.TipType.config`,
with the originals kept beside them as `User.*.config.pre-placeholder-20261229`.

Its Id, name and tip volume are right. Its **Height 73, StackHeight 67.5 and
loading depth 26.0 are guesses**, copied from `Teach96_DDX` and the
`LXB-96-1250NF` entry in `Configuration\Lynx.TipLoadDepthFile.txt`. Both entries
say so in their `Manufacturer`, `PartNumber` and `Notes` fields.

**This workspace must not be copied to an instrument** until the real definition
replaces it. Cyrus is getting it from the LO5042 instrument PC or from Dynamic
Devices.

**Ran, 2026-12-29.** The placeholder works as far as MM4 is concerned: the run
log lists it among the tip types the VVP96 can load, and
`NGS Multiple Column Types_GN.met` now opens with no resource-validation error.
That says the definition is well formed, not that the geometry is right.

### A second missing tip box

`DDX-96-1250NF`, Id `f56a45c8-bc7a-4a3e-82af-2cfecebea2f7` -- the non-filtered
version of the same box. Found on 2026-12-29 when `Archive\test 2.met` failed to
load for it at `Loc_02`. Only that archived method references it, which is why
the sweep over live methods and worktables came back clean, so nothing in use is
blocked by it. **No placeholder has been made for it.** It belongs on the list
Cyrus is sourcing.

## Other platforms on this PC

Hamilton VENUS 6.4.0.1914 and Tecan EVOware 2.8 SP4 are installed too, with
their own agent folders (`venus-agent/`, `evo-agent/`). The dilution arithmetic
is shared and lives in `local/` -- see those folders rather than working it out
again.
