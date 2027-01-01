' MOCK. There is no plate reader here, so this makes up a reading for each well.
' Reads   readFolder, inPlate, inSample   from the script's variables.
' Writes  "SIMULATED Read Plate 96 <n> <time>.csv", and sets readOk to 1.
' Values are 0.1 to 2.5. The same sample well gets nearly the same value on every read
' plate, 2% apart at most, so averaging duplicates means something.
' With a real reader, replace this step with one that reads its results file.
Option Explicit

Dim files, out, plate, sample, well, value, stamp
Evoware.SetDoubleVariable "readOk", 0
SetLocale 1033                               ' a point is always the decimal mark
plate = CLng(Evoware.GetDoubleVariable("inPlate"))
sample = CLng(Evoware.GetDoubleVariable("inSample"))
stamp = Year(Now) & Two(Month(Now)) & Two(Day(Now)) & "-" & Two(Hour(Now)) & Two(Minute(Now)) & Two(Second(Now))
Set files = CreateObject("Scripting.FileSystemObject")
Set out = files.CreateTextFile(files.BuildPath(Evoware.GetStringVariable("readFolder"), "SIMULATED Read Plate 96 " & plate & " " & stamp & ".csv"), False)
out.WriteLine "sample_plate,read_plate,well,simulated_abs"
For well = 1 To 96
    value = 0.15 + 2.25 * Pseudo(sample * 1000 + well)
    value = value * (1 + 0.02 * (Pseudo(plate * 100000 + sample * 1000 + well) - 0.5))
    out.WriteLine sample & "," & plate & "," & Chr(65 + (well - 1) Mod 8) & ((well - 1) \ 8 + 1) & "," & Replace(FormatNumber(value, 4, True, False, False), ",", ".")
Next
out.Close
Evoware.SetDoubleVariable "readOk", 1

Function Pseudo(seed)                        ' 0 to 1, the same every time for the same seed
    Rnd -1
    Randomize seed
    Pseudo = Rnd
End Function

Function Two(n)
    Two = Right("0" & n, 2)
End Function
