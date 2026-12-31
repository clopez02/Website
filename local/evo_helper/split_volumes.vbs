' Called by a native EVOware script that adds volumes one tip may not hold.
' Reads   csvPath, nSamples, column, passNo, minUl, volMaxTransfer, volMaxWell   from the script's variables.
' column 0:          checks the whole file, and sets nCols.
' column 1+, passNo 0: sets nTips (wells in that column) and nPasses (0 when the column needs nothing).
' column 1+, passNo 1+: sets v1 to v8 for that pass. A well that is already full gets 0 uL.
' A volume is split in equal parts: 1500 uL with a 1000 uL limit is 2 x 750.
' The file has a header line, then one line per well:  well,volume_ul   A dropout has 0.
' csvOk is 1 only when nothing was refused, because EVOware carries on after an error here.
Option Explicit

Dim volumes, nSamples, column, pass, row, position, most, parts, wells
Evoware.SetDoubleVariable "csvOk", 0
SetLocale 1033                               ' a point is always the decimal mark
nSamples = Evoware.GetDoubleVariable("nSamples")
column = CLng(Evoware.GetDoubleVariable("column"))
pass = CLng(Evoware.GetDoubleVariable("passNo"))
For row = 1 To 8
    Evoware.SetDoubleVariable "v" & row, 0
Next
If nSamples < 1 Or nSamples > 96 Or nSamples <> Int(nSamples) Then Refuse "nSamples must be a whole number, 1 to 96."
Set volumes = ReadVolumes(Evoware.GetStringVariable("csvPath"))

For position = 1 To 96
    If position <= nSamples And Not volumes.Exists(position) Then Refuse "there is no volume for " & WellName(position) & "."
    If position > nSamples And volumes.Exists(position) Then
        If volumes(position) > 0 Then Refuse WellName(position) & " has a volume but is past sample " & nSamples & ". Count dropouts too, with 0 uL."
    End If
Next

If column = 0 Then
    Evoware.SetDoubleVariable "nCols", (nSamples + 7) \ 8
Else
    most = 0
    wells = 0
    For row = 1 To 8
        position = (column - 1) * 8 + row
        If position <= nSamples Then
            wells = wells + 1
            parts = PassesFor(volumes(position))
            If parts > most Then most = parts
            If pass >= 1 And pass <= parts Then Evoware.SetDoubleVariable "v" & row, PartOf(volumes(position), parts, pass)
        End If
    Next
    Evoware.SetDoubleVariable "nTips", wells
    Evoware.SetDoubleVariable "nPasses", most
End If
Evoware.SetDoubleVariable "csvOk", 1

Function Hundredths(ul)
    Hundredths = CLng(Int(ul * 100 + 0.5))
End Function

Function PassesFor(ul)                       ' the ceiling EVOware's own expressions do not have
    PassesFor = -Int(-Hundredths(ul) / Hundredths(Evoware.GetDoubleVariable("volMaxTransfer")))
End Function

Function PartOf(ul, parts, number)           ' equal parts, and any odd 0.01 uL goes in the first ones
    PartOf = Hundredths(ul) \ parts
    If number <= Hundredths(ul) Mod parts Then PartOf = PartOf + 1
    PartOf = PartOf / 100
End Function

Function ReadVolumes(path)
    Dim found, file, line, fields, well, volume, number, pattern, minUl, maxUl
    minUl = Evoware.GetDoubleVariable("minUl")
    maxUl = Evoware.GetDoubleVariable("volMaxWell")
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
            Set fields = pattern.Execute(line)(0).SubMatches
            well = (CLng(fields(1)) - 1) * 8 + Asc(fields(0)) - 64
            volume = CDbl(fields(2))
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
