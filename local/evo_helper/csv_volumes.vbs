' Called by a native EVOware script, once before its loop and once per column in it.
' Reads   csvPath, nSamples, column, minUl, maxUl   from the script's variables.
' Sets    nCols (when column is 0), or v1 to v8 for that column, and csvOk to 1.
' The file has a header line, then one line per well:  well,volume_ul
' EVOware shows an error from here, then carries on with the script after OK. So
' csvOk is 0 until the whole file has passed, and the script pipettes only if it is 1.
Option Explicit

Dim volumes, nSamples, column, row, position
Evoware.SetDoubleVariable "csvOk", 0
SetLocale 1033                               ' a point is always the decimal mark
nSamples = CLng(Evoware.GetDoubleVariable("nSamples"))
column = CLng(Evoware.GetDoubleVariable("column"))
For row = 1 To 8                             ' a refused file must not leave old volumes behind
    Evoware.SetDoubleVariable "v" & row, 0
Next
If nSamples < 1 Or nSamples > 96 Then Refuse "nSamples must be 1 to 96."
Set volumes = ReadVolumes(Evoware.GetStringVariable("csvPath"))

For position = 1 To nSamples
    If Not volumes.Exists(position) Then Refuse "there is no volume for " & WellName(position) & "."
Next

If column = 0 Then
    Evoware.SetDoubleVariable "nCols", (nSamples + 7) \ 8
Else
    For row = 1 To 8
        position = (column - 1) * 8 + row
        If position <= nSamples Then Evoware.SetDoubleVariable "v" & row, volumes(position)
    Next
End If
Evoware.SetDoubleVariable "csvOk", 1

Function ReadVolumes(path)
    Dim found, file, line, parts, well, volume, number, pattern, minUl, maxUl
    minUl = Evoware.GetDoubleVariable("minUl")
    maxUl = Evoware.GetDoubleVariable("maxUl")
    Set found = CreateObject("Scripting.Dictionary")
    Set pattern = New RegExp
    pattern.Pattern = "^([A-H])0?([1-9]|1[0-2]),(\d+(\.\d+)?)$"
    Set file = CreateObject("Scripting.FileSystemObject").OpenTextFile(path, 1)
    number = 1
    If file.AtEndOfStream Then Refuse "the file is empty."
    If LCase(Replace(file.ReadLine, " ", "")) <> "well,volume_ul" Then Refuse "line 1 must be: well,volume_ul"
    Do Until file.AtEndOfStream
        number = number + 1
        line = UCase(Replace(Trim(file.ReadLine), " ", ""))
        If line <> "" Then
            If Not pattern.Test(line) Then Refuse "line " & number & " is not a well and a volume."
            Set parts = pattern.Execute(line)(0).SubMatches
            well = (CLng(parts(1)) - 1) * 8 + Asc(parts(0)) - 64
            volume = CDbl(parts(2))
            If found.Exists(well) Then Refuse "line " & number & " repeats " & WellName(well) & "."
            If volume > maxUl Or (volume > 0 And volume < minUl) Then
                Refuse "line " & number & ": " & volume & " uL is outside " & minUl & " to " & maxUl & " uL."
            End If
            found.Add well, volume
        End If
    Loop
    file.Close
    Set ReadVolumes = found
End Function

Function WellName(p)
    WellName = Chr(65 + (p - 1) Mod 8) & ((p - 1) \ 8 + 1)
End Function

Sub Refuse(why)
    Err.Raise vbObjectError + 1, "Volume file", "Volume file: " & why
End Sub
