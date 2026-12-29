# Task 1: an editor-native method, written by hand

Built on copies of Hamilton's `Demo_Movements` (a VANTAGE 384-head method) and
`TraceLevel Demo`, in `C:\Program Files (x86)\Hamilton\Methods\VenusAgent\T01_Native\`.
The copies are in [`../../methods/T01_Native/`](../../methods/T01_Native/). They need
`DNA_Formulation_Workcell.lay` and `.res` beside them, from
`C:\Program Files (x86)\Hamilton\Methods\DNA_Formulation_Workcell\`; that deck is not
the agent's, so it is not copied here.

| Method | What was changed by hand | What happened |
| --- | --- | --- |
| `C_DropStep` | one step's marker block cut out of the `.hsl` | the editor listed 6 steps, not 7 |
| `H_Rename` | a step's guid changed in `.hsl`, `.stp` and `.med` | opened clean; ran Finished, 0 errors |
| `I_AddStep` | a Tip Eject added: new marker block, cloned `.stp` and `.med` sections | the editor listed 8 steps |
| `J_Volume` | aspirate volume `20` to `37.5` in the `.stp` | the trace said `37.50 uL`; Finished, 0 errors |
| `K_Loop` | a variable, a loop of 2 and two sequence-position steps added | the editor drew the loop indented; ran Finished, 0 errors, 2 aspirates |
| `L_Saved` | `K_Loop` saved again from the Method Editor | the `.hsl` came back byte for byte, footer aside; ran Finished, 0 errors |

| `N_TwoDialogs` | a second Custom Dialog step added to Hamilton's `dialog-test-method`, in the text form of the `.med` | the editor listed both dialogs |

Traces are in [`../../runs/`](../../runs/): `H_Rename`, `J_Volume`, `K_Loop`, `L_Saved`.

`K_Loop` as the Method Editor lists it:

```
 1  Initialize (Single Step) on ML_STAR
 2  CO-RE 384 Head Tip Pick Up (Single Step) on ML_STAR
 3  iSWAP Transport on ML_STAR
 4  Assignment                                  <- written by hand
 5  Loop                                        <- written by hand
 6      Sequence: Set Current Position          <- written by hand
 7      Sequence: Set Current Position          <- written by hand
 8      CO-RE 384 Head Aspirate (Single Step) on ML_STAR
 9      CO-RE 384 Head Dispense (Single Step) on ML_STAR
10  End Loop
11  CO-RE 384 Head Tip Eject (Single Step) on ML_STAR
12  iSWAP Transport on ML_STAR
```
