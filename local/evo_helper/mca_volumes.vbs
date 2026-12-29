' Called by a native EVOware script that dilutes whole plates with the MCA96.
' Works out nSteps, sampleUl, diluentUl (one load), loads and mixUl from the dilution factor.
' csvOk is 1 only when nothing was refused.
Option Explicit

Dim factor, final, steps, stepFactor, sample, diluent, loads, mix, low, high
SetLocale 1033
Evoware.SetDoubleVariable "csvOk", 0
factor = Evoware.GetDoubleVariable("dilFactor")
final = Evoware.GetDoubleVariable("finalUl")
low = Evoware.GetDoubleVariable("tipMin")
high = Evoware.GetDoubleVariable("tipMax")
If factor <= 1 Then Refuse "The dilution factor must be more than 1."
steps = 1
stepFactor = factor
If factor > Evoware.GetDoubleVariable("oneStepMax") Then
    steps = 2
    stepFactor = Sqr(factor)
End If
sample = Int(final / stepFactor * 100 + 0.5) / 100
diluent = Int((final - sample) * 100 + 0.5) / 100
loads = -Int(-diluent / high)
If loads < 1 Then loads = 1
diluent = Int(diluent / loads * 100 + 0.5) / 100
If sample < low Or sample > high Then Refuse "That factor needs " & sample & " uL of sample."
If diluent < low Then Refuse "That factor needs " & diluent & " uL of diluent."
mix = Int(final / 2 * 100 + 0.5) / 100
If mix > high Then mix = high
Evoware.SetDoubleVariable "nSteps", steps
Evoware.SetDoubleVariable "sampleUl", sample
Evoware.SetDoubleVariable "diluentUl", diluent
Evoware.SetDoubleVariable "loads", loads
Evoware.SetDoubleVariable "mixUl", mix
Evoware.SetDoubleVariable "csvOk", 1

Sub Refuse(why)
    Err.Raise vbObjectError + 1, "Dilution", why
End Sub
