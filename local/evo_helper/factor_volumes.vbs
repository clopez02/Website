' Called by a native EVOware script that dilutes samples by a factor.
' The volumes are worked out in the script itself. This does the counting.
' column -1: checks the sample counts, and that there are enough tips, before a tip is picked up.
' column 0:  sets nCols for the plate whose sample count is in nSamples.
' column 1+: sets s1 to s8 (sample), d1 to d8 (buffer) and m1 to m8 (mix) for that column.
'            Rows past the last sample get 0 uL.
' csvOk is 1 only when nothing was refused.
Option Explicit

Dim column, row, plate, total, smallTips, bigTips, count, on1, big, steps
SetLocale 1033
Evoware.SetDoubleVariable "csvOk", 0
column = CLng(Evoware.GetDoubleVariable("column"))
If column < 0 Then
    CheckCounts
Else
    count = Whole(Evoware.GetDoubleVariable("nSamples"))
    If column = 0 Then Evoware.SetDoubleVariable "nCols", (count + 7) \ 8
    For row = 1 To 8
        on1 = 0
        If column > 0 And (column - 1) * 8 + row <= count Then on1 = 1
        Evoware.SetDoubleVariable "s" & row, on1 * Cents("volSampleNow")
        Evoware.SetDoubleVariable "d" & row, on1 * Cents("volBufferNow")
        Evoware.SetDoubleVariable "m" & row, on1 * Cents("volMix")
    Next
End If
Evoware.SetDoubleVariable "csvOk", 1

Sub CheckCounts()
    steps = CLng(Evoware.GetDoubleVariable("nSteps"))
    big = 0
    If Evoware.GetDoubleVariable("volSampleR") > Evoware.GetDoubleVariable("smallTipMax") Then big = 1
    total = 0
    smallTips = 0
    bigTips = 0
    For plate = 1 To CLng(Evoware.GetDoubleVariable("plateCount"))
        count = Whole(Evoware.GetDoubleVariable("samplesP" & plate))
        total = total + count
        smallTips = smallTips + 8 * ((count + 7) \ 8) * (steps - big)
        If count > 0 Then bigTips = bigTips + 8 * steps + 8 * ((count + 7) \ 8) * big
    Next
    If total = 0 Then Refuse "Every plate is set to 0 samples."
    If smallTips > Evoware.GetDoubleVariable("smallTips") Then Refuse "This needs " & smallTips & " small tips."
    If bigTips > Evoware.GetDoubleVariable("bigTips") Then Refuse "This needs " & bigTips & " large tips."
End Sub

Function Cents(name)
    Cents = Int(Evoware.GetDoubleVariable(name) * 100 + 0.5) / 100
End Function

Function Whole(value)
    If value < 0 Or value > 96 Or value <> Int(value) Then Refuse "Samples per plate must be a whole number, 0 to 96."
    Whole = CLng(value)
End Function

Sub Refuse(why)
    Err.Raise vbObjectError + 1, "Dilution", why
End Sub
