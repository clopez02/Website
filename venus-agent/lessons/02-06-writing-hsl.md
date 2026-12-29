# Writing HSL that the instrument accepts

Everything here cost a failed run to find. VENUS 6.4.0.1914, simulation, 2026-12-28.

## The shape of a generated method

```hsl
global device ML_STAR ("<layout>.lay", "ML_STAR", hslTrue);
namespace _Method { #include "HSLMETEDLib.hs_" }
namespace _Method { #include "HSLMlStarStepLib.hs_" }
variable samples;                       // globals the runner can set
namespace _Method { method main( ) void { ... } }
```

`MlStar::Step*` out of `HSLMlStarStepLib.hs_` does the pipetting, so there are no hand-written
channel parameters in the `.stp` at all: the library's own parameters bind by name. The
Method Editor shows these as "Single library function call" steps.

## Things that ended a run

* **Sequences are members of the device.** Write `ML_STAR.PlateRear`; do not declare
  `sequence seqX("layout.lay","PlateRear")`, which is "too many arguments" at compile time.
* **A liquid class has to be named.** An empty one is not "choose for me": "Definition for
  liquid class '' is missing." `HighVolume_Water_DispenseJet_Empty` is in
  `environment/Liquids/HT.mdb` and works for 1000 µL tips.
* **The dispense mode has to agree with the class.** Jet Empty class + Jet Part Volume step
  = "Different dispense mode used." The library's own comment on `dispenseMode` is a
  copy-paste of the aspirate one; the values are 0 jet part, 1 jet empty, 2 surface part,
  3 surface empty.
* **An array has to be sized before anything goes in it.** `SetAt` on an unsized array is
  "array reference out of bound". `vols.SetSize(8);` first.
* **`InputBox` takes its prompt and title by reference**, so they have to be variables, not
  text written into the call: otherwise "type mismatch" inside HSLTrcLib. The third argument
  is `hslInteger` or `hslFloat`, not a number, and a fourth gives the default shown.
* **Cancel is not an empty string.** Comparing the answer to `""` ends the run with "left
  hand side of expression is not a number". Ask `GetType(answer)` instead and treat anything
  that is neither `hslInteger` nor `hslFloat` as cancelled.

## Positions, channels and tips

* A channel in channel-pattern mode visits `current position + channel - 1`, and a position
  past the end of the sequence is skipped with no error. See `lessons/00-practice-deck.md`.
* **Tip pickup ignores the position that was set if those tips are used.** Asking for
  position 7 after twelve probes picked up tip 13: VENUS tracks which tips are gone and
  moves on. For tips, let the sequence count by itself rather than setting a position.

## Running a method without anyone at the PC

`execution/input` (PyBridge `set_inputs`) sets **HSL global variables** between load and
start, which is how a method takes a sample count or a volume with no dialog. The same
method can still ask a person: keep an `automated` global, ask only when it is not 1, and
put the limits after the menu so both paths go through them.

**A dialog cannot be answered in a WebAPI run.** `Hamilton.WebAPI.RunExecutor` creates the
InputBox minimized at x ≈ -32000, so the run hangs where nobody can see it. Menus need
Run Control (`Bin\HxRun.exe <method>.hsl`, green arrow) or the desktop client. Headless
runs must set the globals instead.
