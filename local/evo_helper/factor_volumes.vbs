' Called by a native EVOware script that dilutes samples by a factor.
' column -1: checks every answer from the start-up menu, before a tip is picked up.
'            Sets nSteps, sampleUl, diluentUl and mixUl.
' column 0:  sets nCols for the plate whose sample count is in nSamples.
' column 1+: sets s1 to s8 (sample), d1 to d8 (diluent) and m1 to m8 (mix) for that column.
'            Rows past the last sample get 0 uL.
' csvOk is 1 only when nothing was refused.
Option Explicit

Dim column, row, plate, total, tips, count, stepFactor, on1
SetLocale 1033
Evoware.SetDoubleVariable "csvOk", 0
column = CLng(Evoware.GetDoubleVariable("column"))
If column < 0 Then
    CheckAnswers
Else
    count = Whole(Evoware.GetDoubleVariable("nSamples"))
    If column = 0 Then Evoware.SetDoubleVariable "nCols", (count + 7) \ 8
    For row = 1 To 8
        on1 = 0
        If column > 0 And (column - 1) * 8 + row <= count Then on1 = 1
        Evoware.SetDoubleVariable "s" & row, on1 * Evoware.GetDoubleVariable("sampleUl")
        Evoware.SetDoubleVariable "d" & row, on1 * Evoware.GetDoubleVariable("diluentUl")
        Evoware.SetDoubleVariable "m" & row, on1 * Evoware.GetDoubleVariable("mixUl")
    Next
End If
Evoware.SetDoubleVariable "csvOk", 1

Sub CheckAnswers()
    Dim factor, final, sample, diluent, low, high, steps, mix
    factor = Evoware.GetDoubleVariable("dilFactor")
    final = Evoware.GetDoubleVariable("finalUl")
    low = Evoware.GetDoubleVariable("minUl")
    high = Evoware.GetDoubleVariable("maxUl")
    If factor <= 1 Then Refuse "The dilution factor must be more than 1."
    steps = 1
    stepFactor = factor
    If factor > Evoware.GetDoubleVariable("oneStepMax") Then
        steps = 2
        stepFactor = Sqr(factor)
    End If
    sample = Int(final / stepFactor * 100 + 0.5) / 100
    diluent = Int((final - sample) * 100 + 0.5) / 100
    If sample < low Or sample > high Or diluent < low Or diluent > high Then Refuse "That factor needs a volume the tip cannot do."
    total = 0
    tips = 0
    For plate = 1 To CLng(Evoware.GetDoubleVariable("plateCount"))
        count = Whole(Evoware.GetDoubleVariable("samplesP" & plate))
        total = total + count
        If count > 0 Then tips = tips + steps * (8 + 8 * ((count + 7) \ 8))
    Next
    If total = 0 Then Refuse "Every plate is set to 0 samples."
    If tips > Evoware.GetDoubleVariable("tipsThere") Then Refuse "This needs " & tips & " tips."
    mix = Int(final / 2 * 100 + 0.5) / 100
    If mix > high Then mix = high
    Evoware.SetDoubleVariable "nSteps", steps
    Evoware.SetDoubleVariable "sampleUl", sample
    Evoware.SetDoubleVariable "diluentUl", diluent
    Evoware.SetDoubleVariable "mixUl", mix
End Sub

Function Whole(value)
    If value < 0 Or value > 96 Or value <> Int(value) Then Refuse "Samples per plate must be a whole number, 0 to 96."
    Whole = CLng(value)
End Function

Sub Refuse(why)
    Err.Raise vbObjectError + 1, "Dilution", why
End Sub
