# Start a method in MM4 over its TCP API, in Test mode only.
#
#   .\mm4_remote_run.ps1 -Key <remote key> -Method "Some Method.met"
#
# The remote key is NOT stored in this repo. Ask Cyrus, or read it from the
# password box in MethodMgr4Client.dll's demo form.
#
# Safety: this refuses to start anything unless MM4 reports SimulationMode, and
# it never calls SetExecuteMode(true), which is Execute mode on the real
# instrument. Keep both properties in anything derived from this.
#
# Known hazard: a modal dialog on the PC deadlocks MM4's command server, so a
# StartMethod that triggers one will not return. See
# ../lessons/01-remote-control.md.

param([string]$Key, [string]$Method)

$dll = "C:\Program Files (x86)\Dynamic Devices\MethodManager4\MethodMgr4Client.dll"
$a = [Reflection.Assembly]::LoadFrom($dll)
$t = $a.GetType("MethodMgr4Client.MM4Client")
$c = $a.CreateInstance("MethodMgr4Client.MM4Client")

function Call([string]$name, [object[]]$argv) {
  $m = $t.GetMethod($name)
  $r = $m.Invoke($c, $argv)
  return @{ Result = $r; Args = $argv }
}

$err = ""
if (-not $c.Connect("127.0.0.1", 47000, "127.0.0.1", 47001, $Key, [ref]$err)) { "Connect failed: $err"; exit 1 }

# Refuse to go further unless MM4 says it is simulating.
$x = Call "SetExecuteMode" @($false)
"SetExecuteMode(false): $($x.Result)"
$x = Call "GetApplicationState" @($null, $null, $null)
$state = "$($x.Args[0])"
"GetApplicationState: $($x.Result)  state=$state"
if ($state -notmatch "SimulationMode") { "NOT in simulation - refusing to start."; $c.Disconnect(); exit 1 }

$x = Call "StartMethod" @($Method)
"StartMethod('$Method'): $($x.Result)"

foreach ($i in 1..4) {
  Start-Sleep -Seconds 3
  $s = Call "GetMethodState" @($null, $null)
  $p = Call "GetProcessPausedFormActive" @($null, $null, $null)
  "  t+$($i*3)s  state=$($s.Args[1])  active='$($s.Args[0])'  pausedForm=$($p.Args[0]) continue=$($p.Args[1]) retry=$($p.Args[2])"
}

$x = Call "StopMethod" @()
"StopMethod: $($x.Result)"
Start-Sleep -Seconds 3
$x = Call "GetLastMethodResult" @($null, $null)
"GetLastMethodResult: $($x.Result)  method='$($x.Args[0])'  result=$($x.Args[1])"

$c.Disconnect()
"Disconnected."
