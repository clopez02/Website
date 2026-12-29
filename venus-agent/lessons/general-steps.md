# Every general step, and the class that names it

The Method Editor's General Steps toolbox shows icons with no labels, and
dragging one in to find out what it is costs a round trip. There is no need:
each step is a registered COM class, and Windows holds the list.

    reg query "HKLM\SOFTWARE\Classes\WOW6432Node\CLSID" /s /f "Compound Step"

or, read key by key, the default value of each CLSID under
`HKLM\SOFTWARE\Classes\WOW6432Node\CLSID` that reads
`Hamilton Method Editor Compound Step <...>`.

The class id is what the `.hsl` marker line carries, so this table is the
whole vocabulary a generated method can use:

    // {{ 12 1 0 "<guid>" "{B31F3534-5D80-11d4-A5EB-0050DA737D89}"

| Class | Step |
|---|---|
| `{1A4D922E-531A-405b-BF19-FFD9AF850726}` | Begin Thread |
| `{21E07B31-8D2E-11d4-A3B8-002035848439}` | Output Dialog |
| `{3293659E-F71E-472f-AFB4-6A674E32B114}` | User Handle Error |
| `{4900C1F7-0FB7-4033-8253-760BDB9354DC}` | Array: Declare / Set Size |
| `{6193FE29-76EE-483b-AB12-EDDF6CB95FDD}` | Write COM Port |
| `{67A8F1C9-6546-41e9-AD2F-3C54F7818853}` | Array: Get At |
| `{6B1F17F6-3E69-4bbd-A8F2-3214BFB930AA}` | Read COM Port |
| `{72EACF88-8D49-43e3-92C8-2F90E81E3260}` | Array: Get Size |
| `{7AC8762F-512C-4f2c-8D1F-A86A73A6FA99}` | Open COM Port |
| `{7C4EF7A7-39BE-406a-897F-71F3A35B4093}` | Submethod Call |
| `{7DA7AD24-F79A-43aa-A47C-A7F0B82CCA71}` | Wait for Thread |
| `{83FFBD43-B4F2-4ECB-BE0A-1A183AC5063D}` | Stop timer |
| `{90ADC087-865A-4b6c-A658-A0F3AE1E29C4}` | Set Event |
| `{930D6C31-8EFB-11d4-A3BA-002035848439}` | Abort |
| `{9C4E7149-5F68-4b06-81C2-DF803E2CBE28}` | Align Sequences |
| `{9EC997CD-FD3B-4280-811B-49E99DCF062C}` | Return |
| `{B31F3531-5D80-11d4-A5EB-0050DA737D89}` | If |
| `{B31F3532-5D80-11d4-A5EB-0050DA737D89}` | Loop |
| `{B31F3533-5D80-11d4-A5EB-0050DA737D89}` | Break |
| `{B31F3534-5D80-11d4-A5EB-0050DA737D89}` | File open |
| `{B31F3535-5D80-11d4-A5EB-0050DA737D89}` | File positioning |
| `{B31F3536-5D80-11d4-A5EB-0050DA737D89}` | File read |
| `{B31F3537-5D80-11d4-A5EB-0050DA737D89}` | File write |
| `{B31F3538-5D80-11d4-A5EB-0050DA737D89}` | File close |
| `{B31F3539-5D80-11d4-A5EB-0050DA737D89}` | Input Dialog |
| `{B31F353A-5D80-11d4-A5EB-0050DA737D89}` | Set current sequence position |
| `{B31F353B-5D80-11d4-A5EB-0050DA737D89}` | Get current sequence position |
| `{B31F353C-5D80-11d4-A5EB-0050DA737D89}` | Set total number of sequence elements |
| `{B31F353D-5D80-11d4-A5EB-0050DA737D89}` | Get total number of sequence elements |
| `{B31F353E-5D80-11d4-A5EB-0050DA737D89}` | Start timer |
| `{B31F353F-5D80-11d4-A5EB-0050DA737D89}` | Wait for timer |
| `{B31F3540-5D80-11d4-A5EB-0050DA737D89}` | Read elapsed time |
| `{B31F3541-5D80-11d4-A5EB-0050DA737D89}` | Reset timer |
| `{B31F3542-5D80-11d4-A5EB-0050DA737D89}` | Library function call |
| `{B31F3543-5D80-11d4-A5EB-0050DA737D89}` | Assignment expression |
| `{B31F3544-5D80-11d4-A5EB-0050DA737D89}` | Mathematical expression |
| `{B31F3545-5D80-11d4-A5EB-0050DA737D89}` | Shell |
| `{C1F3C015-47B3-4514-9407-AC2E65043419}` | Single library function call |
| `{D97BA841-8303-11d4-A3AC-002035848439}` | Wait for event |
| `{DB5A2B39-67F2-4a78-A78F-DAF3FB056366}` | Array: Copy |
| `{EB07D635-0C14-4880-8F99-4301CB1D4E3B}` | Close COM Port |
| `{EBC6FD39-B416-4461-BD0E-312FBC5AEF1F}` | Get remaining sequence positions |
| `{F07B0071-8EFC-11d4-A3BA-002035848439}` | Comment |
| `{F17B7626-27CB-47f1-8477-8C4158339A6D}` | Array: Set At |

An instrument step is named the same way but with the device in front of it,
as `ML_STAR:{541143F5-7FA2-11D3-AD85-0004ACB1DCB2}`, and its parameters live
in the `.stp` rather than the `.med`.

What a step's code looks like is not in the registry. Two ways to find it:
drop the step into a scratch method in the editor, save, and read the `.hsl`
(see [the editor-native lessons](02-06-editor-native.md)); or grep the
installed methods under `C:\Program Files (x86)\Hamilton\Methods` for the
class id, which is how `abort;` and the User Output step were found.
