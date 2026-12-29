' Runs csv_volumes.vbs with a stand-in for EVOware, so it can be checked without it.
' cscript csv_harness.vbs script.vbs file.csv nSamples minUl maxUl
Class FakeEvoware
    Private values
    Private Sub Class_Initialize : Set values = CreateObject("Scripting.Dictionary") : End Sub
    Public Function GetDoubleVariable(n) : GetDoubleVariable = CDbl(values(n)) : End Function
    Public Function GetStringVariable(n) : GetStringVariable = CStr(values(n)) : End Function
    Public Sub SetDoubleVariable(n, v) : values(n) = CDbl(v) : End Sub
    Public Sub SetStringVariable(n, v) : values(n) = CStr(v) : End Sub
End Class
Dim Evoware, code, turn, tip, text
SetLocale 1033
Set Evoware = New FakeEvoware
code = Replace(CreateObject("Scripting.FileSystemObject").OpenTextFile(WScript.Arguments(0)).ReadAll, "Option Explicit", "")
Evoware.SetStringVariable "csvPath", WScript.Arguments(1)
Evoware.SetDoubleVariable "nSamples", WScript.Arguments(2)
Evoware.SetDoubleVariable "minUl", WScript.Arguments(3)
Evoware.SetDoubleVariable "maxUl", WScript.Arguments(4)
Evoware.SetDoubleVariable "column", 0
On Error Resume Next
Execute code
If Err.Number <> 0 Then WScript.StdErr.WriteLine Err.Description : WScript.Quit 1
If Evoware.GetDoubleVariable("csvOk") <> 1 Then WScript.StdErr.WriteLine "csvOk was not set." : WScript.Quit 1
For turn = 1 To Evoware.GetDoubleVariable("nCols")
    Evoware.SetDoubleVariable "column", turn
    Execute code
    If Err.Number <> 0 Then WScript.StdErr.WriteLine Err.Description : WScript.Quit 1
    If Evoware.GetDoubleVariable("csvOk") <> 1 Then WScript.StdErr.WriteLine "csvOk was not set." : WScript.Quit 1
    text = ""
    For tip = 1 To 8 : text = text & " " & Evoware.GetDoubleVariable("v" & tip) : Next
    WScript.Echo Trim(text)
Next
