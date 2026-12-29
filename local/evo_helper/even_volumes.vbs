' Called by a native EVOware script, once before its loop and once per column in it.
' Reads   nSamples, volUl, column   from the script's variables.
' Sets    nCols (when column is 0), or v1 to v8 for that column, and csvOk to 1.
' Rows past the last sample get 0 uL, so a part-filled last column is safe.
Option Explicit

Dim nSamples, column, row
SetLocale 1033
Evoware.SetDoubleVariable "csvOk", 0
nSamples = CLng(Evoware.GetDoubleVariable("nSamples"))
column = CLng(Evoware.GetDoubleVariable("column"))
If nSamples < 1 Or nSamples > 96 Then Err.Raise vbObjectError + 1, "Sample count", "nSamples must be 1 to 96."
If column = 0 Then Evoware.SetDoubleVariable "nCols", (nSamples + 7) \ 8
For row = 1 To 8
    If column > 0 And (column - 1) * 8 + row <= nSamples Then
        Evoware.SetDoubleVariable "v" & row, Evoware.GetDoubleVariable("volUl")
    Else
        Evoware.SetDoubleVariable "v" & row, 0
    End If
Next
Evoware.SetDoubleVariable "csvOk", 1
