# Lesson 06 -- task 5: volumes from a worklist

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument. Tags
are the playbook's: **Ran**, **Read**, **Untested**.

**Task 5 passes.** 96 channels, 45 distinct volumes, every one matching the
worklist:

```
[Lynx.Aspirate(VVP96).VVP96] Pipette commands are from input [AspVI]
[Lynx.Aspirate(VVP96).VVP96] Aspirate parameters (96): Ch:A01 7.6uL/1.2uL; Ch:B01 2.6uL/1.2uL; ...
```

## Doing the vendor's exercise rather than inventing one

**Read, from Cyrus:** the training slides hold a normalization exercise written
to teach a person. `Training Slides\C# Data Management.pptx`, slide 47:

> Karl would like to perform an in-plate normalization, one plate at a time.
> The worklist for each plate is named based on the barcode of the plate.

Its **Training Workspace is not installed here** -- only LO5042 -- so the named
methods and worklists (`LJ40003456`, `J8675309`, `J7450835`) do not exist on
this machine. This task does the same work in LO5042 with a worklist in the
same shape: one row per well, with the well, the plate barcode and a measured
concentration. 2000 ng wanted per well, sample volume = mass / concentration,
held between 2 uL and the tip's usable ceiling.

The deck's later exercises (daughter plate, several plates in one worklist, a
user interface over it) are the right material for tasks 6 and 7.

## The VI string

**Read, slides 13-26, then Ran.** This is how MM4 does per-channel volumes.

```
VI;12;8,20.0;10;5,25.4;10;5,36.7;10;5,46.7;10;5,...
        A01      A02      A03      A04
```

- The header is `<code>;<columns>;<rows>`, so `VI;12;8` for a 96 plate. It is
  the plate's shape, not a channel count.
- Then one comma-separated group per well:
  `<volume>;<leading air gap>;<trailing air gap>` and optionally
  `;<VVP residual volume>`. Slide 23 names four fields but both of the deck's
  examples show three, so three is what `tools/vistring.py` writes by default.
- **For a dispense the second field is the blowout**, not a leading air gap.
- Codes: `VI` in for aspirate/dispense/LLD, `VMDI` in for multi-dispense,
  `VO`/`VMDO`/`VLLDO` out.
- The deck: *"Using a VI string will overwrite any instructions sent to the
  pipettor statically."*

**Ran, and worth having proved.** Every static per-channel volume in this
method was set to 1.0 uL. After the run, **zero** channels had moved 1.0 uL.
The VI string wins outright.

### The well order is not the log's order

**Ran, and this is the trap.** The VI string is **row-major**:
`A01, A02 ... A12, B01 ... H12`. The log prints **column-major**:
`Ch:A01, Ch:B01 ... Ch:H01, Ch:A02 ...`.

Build the string in the order the log happens to show and **88 of 96 wells get
the wrong volume** -- and the method still runs, still succeeds, and still
reports 96 channels. There is no error anywhere. The only thing that catches it
is comparing *by well name* against what the worklist asked for, which is what
`vistring.check_order()` does.

## How the string reaches the step

**Read, slide 26, then Ran.** The deck builds the string in C# and ends with

```csharp
app.SetVariable("AspVI", String.Join(",", VISplit));
```

so it arrives in a **workspace variable**, and the step points at that variable
through two parameters:

```xml
inputDataType  System.Int32   2
inputDataName  System.String  ,,;AspVI
```

All 150 worklist-driven steps in LO5042 use exactly the shape `,,;<variable>`.
What the two empty fields before the `;` are for is **untested** -- presumably
the file-based form.

**Ran.** The variable can be set from outside: `MM4Client` has
`SetVariable(name, value)`, `GetVariable`, and `VariableWatch` with an
`OnVariableChanged` event. `tools/mm4_remote_run.ps1` now takes
`-SetVariable "AspVI=<string>"`, so a worklist-driven method runs end to end
over TCP with no C# and no file on disk. `VariableWatch` means an outside agent
could also follow a running method's state, which is worth remembering for the
architecture.

## Two failures, both worth the time

### `inputDataType` must be an Int32

**Ran.** Writing it as `System.String` with the same value `"2"` makes MM4
refuse to load the method, reported as:

```
StartMethod(...): UnknownMethod
Failed to load Method '...': The method could not be found.
```

The file is there and parses. **This answers an open question: MM4 reads the
declared `type`, it does not infer it.** A wrong type is not a type error, it
is a file that silently does not exist as far as MM4 is concerned.

Finding it took one bisect: the known-good task 4 method plus only the VI
binding failed, plus only a barcode passed. Keep that habit -- change one thing
against something that already works.

### The air gaps count toward the tip's capacity

**Ran.**

```
VVP 'Aspirate(VVP96)' was requested to aspirate more than the maximum
allowed volume, 100.0 ul, on the following channels: A07
```

A07 asked for exactly 100.0 uL into a 100 uL tip, with a 10 uL leading and 5 uL
trailing air gap. So the usable ceiling is **tip max minus both air gaps**, 85
uL here. `vistring.check_capacity()` raises before the method is written, naming
the worst channels; on an instrument this would be a crash, not a log line.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected volumes written down first | Yes: the builder writes `expected.json` beside the worklist before the run. |
| 2. Opens with no resource-validation error | Yes, once `inputDataType` was an Int32. |
| 3. Runs to the end in Test mode, compared by script | Yes: all 96 wells compared by name. |
| 4. A wrong result must fail | Yes: one well off by 0.1 uL is caught; a column-major VI string shows as 88 wrong wells; a static volume surviving would show as a 1.0. |
| 5. Saved in MM4 and run again | **Not done.** Worth doing for this one, since the Data In tab is where MM4 might rewrite our binding. |
| 7. Which output, and was it right | Worklist. Right: 45 distinct volumes cannot be expressed statically. |

## Noted for the architecture

**Read, from Cyrus, 2026-12-29**, answering the stale-variable hazard in
lesson 05: his four-plate design calls one C# script with **modes**, and an
`init` mode clears the variables it is about to use before any step mode runs.
So the persistence of workspace variables is already handled by design rather
than by hoping. Worth copying as a rule: **an agent-written method should clear
every variable it reads before the first step that reads one.**
