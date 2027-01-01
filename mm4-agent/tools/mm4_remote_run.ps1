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

param(
  [string]$Key,
  [string]$Method,
  # name=value pairs set on the workspace before the method starts, for VI
  # strings and other inputs. Workspace variables are shared and they persist,
  # so set every one the method reads; never rely on a leftover value.
  [string[]]$SetVariable = @(),
  # How long to let the method run before stopping it. A method with a User
  # Input step waits for a person, so give it enough time to be answered;
  # the default suits a method that runs by itself.
  [int]$WaitSeconds = 12,
  # Stop whatever is running or error-paused and exit, starting nothing.
  # A run that ends in ErrorPaused leaves MM4 sitting on a Method Error
  # dialog, which blocks the next run and anything a person tries to do
  # in the GUI, so clearing it is a step of its own.
  [switch]$StopOnly,
  # Read these workspace variables and print them, then exit. Starts
  # nothing and stops nothing, so it can be used while a method is
  # paused on an error -- which is the only moment the values that
  # caused the error are still there to look at.
  [string[]]$GetVariable = @(),
  # Ask MM4 what plate it believes is at each of these locations. Reads
  # only. The worktable is state that survives a run, so "the plate is
  # on the deck" is a thing to ask rather than assume.
  [string[]]$WhatIsAt = @()
)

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

# -GetVariable reads values and changes nothing, so it comes before both
# the stop path and the start path. Its reason to exist is the moment a
# method is paused on an error: that is the only time the values that
# caused the error are still in the workspace, and a Comment cannot
# report them because MM4 does not interpolate comments.
if ($WhatIsAt.Count -gt 0) {
  foreach ($loc in $WhatIsAt) {
    $v = Call "QueryWorktablePlate" @($loc, $null, $null)
    "$loc holds '$($v.Args[1])' / '$($v.Args[2])'  [$($v.Result)]"
  }
  $c.Disconnect()
  "Disconnected."
  exit 0
}

if ($GetVariable.Count -gt 0) {
  foreach ($name in $GetVariable) {
    $v = Call "GetVariable" @($name, $null)
    "$name = '$($v.Args[1])'  [$($v.Result)]"
  }
  $c.Disconnect()
  "Disconnected."
  exit 0
}

# -StopOnly clears a run that ended ErrorPaused and does nothing else. It has
# to short-circuit HERE, before the start path: left further down it fell
# through to StartMethod('') first, which MM4 rejects but which is still a
# start attempt against a workspace somebody may be using.
if ($StopOnly) {
  $p = Call "GetProcessPausedFormActive" @($null, $null, $null)
  if ($p.Args[0]) {
    "paused form active (continue=$($p.Args[1]) retry=$($p.Args[2])) - closing it"
    $x = Call "CloseActiveProcessPausedForm" @($false, $false)
    "CloseActiveProcessPausedForm: $($x.Result)"
  } else {
    $x = Call "StopMethod" @()
    "StopMethod: $($x.Result)"
  }
  Start-Sleep -Seconds 2
  $st = Call "GetApplicationState" @($null, $null, $null)
  "state now: $($st.Args[0])"
  $c.Disconnect()
  "Disconnected."
  exit 0
}

# Remember where the workspace log ends, so afterwards we can tell whether
# this run actually produced anything. Nothing else is reliable: see the
# checks below.
$logDir = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) "x"  # placeholder
$logDir = "C:\MethodManager4\Workspaces\LO5042\Output"
$methodDir = "C:\MethodManager4\Workspaces\LO5042\Methods"
$logFile = Get-ChildItem $logDir -Filter *.log | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$logLengthBefore = if ($logFile) { $logFile.Length } else { 0 }
$logNameBefore = if ($logFile) { $logFile.FullName } else { "" }
$startedAt = Get-Date

foreach ($pair in $SetVariable) {
  $i = $pair.IndexOf("=")
  if ($i -lt 1) { throw "-SetVariable wants name=value, got '$pair'" }
  $n = $pair.Substring(0, $i); $v = $pair.Substring($i + 1)
  $x = Call "SetVariable" @($n, $v)
  "SetVariable('$n'): $($x.Result)  [$($v.Length) chars]"
}

$wantName = [IO.Path]::GetFileNameWithoutExtension($Method)
$stampWanted = ""
$stampPath = [IO.Path]::ChangeExtension((Join-Path $methodDir $wantName), ".stamp")
if (Test-Path $stampPath) { $stampWanted = (Get-Content -Raw $stampPath).Trim() }

$x = Call "StartMethod" @($Method)
"StartMethod('$Method'): $($x.Result)"

# Abort the moment the wrong method is seen running, rather than at the
# end of it. MM4 runs the copy in its open editor tab and running a
# method is itself enough to open that tab, so the second run of a name
# runs the first run's copy -- with nobody touching the GUI. The method
# logs its own build stamp as its first step, so the mistake is visible
# within a second or two; everything after that is a method doing real
# work on the deck under a name that no longer describes it.
#
# Checked again at the end, because a method can log nothing at all and
# that needs its own message. This is the early exit, not the only one.
$stampChecked = ($stampWanted -eq "")

function Read-NewLog {
  $text = ""
  foreach ($f in Get-ChildItem $logDir -Filter *.log | Sort-Object LastWriteTime) {
    if ($f.FullName -eq $logNameBefore) { $at = $logLengthBefore }
    elseif ($f.LastWriteTime -ge $startedAt) { $at = 0 }
    else { continue }
    if ($f.Length -le $at) { continue }
    $fs = [IO.File]::Open($f.FullName, "Open", "Read", "ReadWrite")
    $null = $fs.Seek($at, "Begin")
    $text += (New-Object IO.StreamReader($fs)).ReadToEnd()
    $fs.Close()
  }
  return $text
}

foreach ($i in 1..([Math]::Max(1, [int][Math]::Ceiling($WaitSeconds / 3.0)))) {
  Start-Sleep -Seconds 3

  if (-not $stampChecked) {
    $hits = [Regex]::Matches((Read-NewLog), "build ([0-9a-f]{8})")
    if ($hits.Count -gt 0) {
      $stampChecked = $true
      $ranStamp = $hits[$hits.Count - 1].Groups[1].Value
      if ($ranStamp -ne $stampWanted) {
        ""
        "STALE TAB - STOPPING. The method on disk is build $stampWanted;"
        "the method that started is build $ranStamp. MM4 is running the"
        "copy in its open editor tab, not the file just written."
        "Close the '$wantName' tab in MM4, or build under a new name,"
        "and run again. Nothing further has been allowed to run."
        # Stopping matters more than reporting here: the wrong method
        # is on the deck. StopMethod answers ApplicationError when the
        # method is between steps or already finished, which is not a
        # failure to stop -- so the state, not the return value, is
        # what gets reported.
        $x = Call "StopMethod" @()
        "StopMethod: $($x.Result)"
        foreach ($try in 1..3) {
          Start-Sleep -Seconds 2
          $pf = Call "GetProcessPausedFormActive" @($null, $null, $null)
          if ($pf.Args[0]) {
            $x = Call "CloseActiveProcessPausedForm" @($false, $false)
            "CloseActiveProcessPausedForm: $($x.Result)"
            continue
          }
          $st = Call "GetMethodState" @($null, $null)
          if ("$($st.Args[1])" -eq "NoActiveMethod") { break }
          $x = Call "StopMethod" @()
        }
        $st = Call "GetMethodState" @($null, $null)
        "state now: $($st.Args[1])"
        if ("$($st.Args[1])" -ne "NoActiveMethod") {
          "COULD NOT STOP IT. Something is still running in MM4 -- deal"
          "with that before anything else."
        }
        # A method stopped part-way leaves the instrument as it was:
        # tips on the head, a station open. MM4 remembers, so the NEXT
        # run fails at its first Load Tips with "can not have an
        # existing tip type", which says nothing about what caused it.
        "Run 'AGENT Tidy.met' before the next run: stopping part-way"
        "leaves tips on the head. (python examples/tidy.py builds it.)"
        $c.Disconnect()
        exit 1
      }
      "build $ranStamp matches the method on disk."
    }
  }

  $s = Call "GetMethodState" @($null, $null)
  $p = Call "GetProcessPausedFormActive" @($null, $null, $null)
  "  t+$($i*3)s  state=$($s.Args[1])  active='$($s.Args[0])'  pausedForm=$($p.Args[0]) continue=$($p.Args[1]) retry=$($p.Args[2])"
  if ("$($s.Args[1])" -eq "Busy" -or "$($s.Args[1])" -eq "ErrorPaused") { $seenRunning = $true }
  # Stop waiting once a method that did start has finished, so a long
  # -WaitSeconds for an interactive method costs nothing when nobody is
  # waiting on a dialog.
  if ($seenRunning -and "$($s.Args[1])" -eq "NoActiveMethod" -and -not $p.Args[0]) { break }
}

# An error-paused method cannot be stopped: StopMethod returns ApplicationError
# and the method stays ErrorPaused, because MM4 has a Method Error dialog up.
# CloseActiveProcessPausedForm($false, $false) is the remote Quit All, and it
# is what makes an unattended run possible at all. Seen 2026-12-29, task 3.
$p = Call "GetProcessPausedFormActive" @($null, $null, $null)
if ($p.Args[0]) {
  "paused form active (continue=$($p.Args[1]) retry=$($p.Args[2])) - closing it"
  $x = Call "CloseActiveProcessPausedForm" @($false, $false)
  "CloseActiveProcessPausedForm: $($x.Result)"
  Start-Sleep -Seconds 2
} else {
  $x = Call "StopMethod" @()
  "StopMethod: $($x.Result)"
}

Start-Sleep -Seconds 3
$x = Call "GetLastMethodResult" @($null, $null)
$ranMethod = "$($x.Args[0])"
# MM4 keeps the last error as text, so a failing run can be explained without
# parsing the workspace log.
$em = Call "GetLastErrorMessage" @($null)
if ("$($em.Args[0])".Trim()) { "GetLastErrorMessage: $($em.Args[0])" }
"GetLastMethodResult: $($x.Result)  method='$ranMethod'  result=$($x.Args[1])"

# MM4 will answer StartMethod with OK and then run nothing at all -- no log
# line, no state change -- while any editor tab holds unsaved changes. It
# keeps reporting the PREVIOUS method's Success, so "OK" plus "Success" is
# not evidence that anything happened. The only cheap proof is that the
# result names the method we asked for. Seen 2026-12-29, task 6, where a
# method that had run perfectly an hour earlier silently did nothing.
$want = [IO.Path]::GetFileNameWithoutExtension($Method)

# The log is the only honest witness. GetLastMethodResult can name the right
# method and still be the PREVIOUS run of it, so re-running the same method
# after a block looks like success. Require a MethodStarted line written
# after we called StartMethod.
$started = $false
# MM4 rolls the log over mid-run. When it does, the newest file is not
# the one the offset was taken against, so seeking to that offset reads
# the wrong place -- and a long run that worked perfectly is reported as
# NOTHING RAN. Read every log touched since the run began, each from the
# right starting point.
$new = ""
foreach ($f in Get-ChildItem $logDir -Filter *.log | Sort-Object LastWriteTime) {
  if ($f.FullName -eq $logNameBefore) { $from = $logLengthBefore }
  elseif ($f.LastWriteTime -ge $startedAt) { $from = 0 }   # rolled over
  else { continue }
  if ($f.Length -le $from) { continue }
  $fs = [IO.File]::Open($f.FullName, "Open", "Read", "ReadWrite")
  $null = $fs.Seek($from, "Begin")
  $new += (New-Object IO.StreamReader($fs)).ReadToEnd()
  $fs.Close()
}
if ($new -match [Regex]::Escape("$want") -and $new -match "MethodStarted") { $started = $true }

# MM4 runs the copy in its open editor tab, not the file on disk, so an
# overwritten method can be run as the OLD one and report Success. The
# generator writes a .stamp beside the method and makes the method's
# first step log it. If the log carries a different stamp, the method
# that ran is not the method on disk -- say so rather than let a clean
# result stand for the wrong method.
$stampFile = [IO.Path]::ChangeExtension((Join-Path $methodDir $want), ".stamp")
if (Test-Path $stampFile) {
  $expect = (Get-Content -Raw $stampFile).Trim()
  $seen = [Regex]::Matches($new, "build ([0-9a-f]{8})")
  if ($seen.Count -eq 0) {
    ""
    "STALE TAB. The run logged no build stamp, so MM4 ran a copy from"
    "before stamping -- an editor tab holding the old method. Close the"
    "'$want' tab in MM4 and run again."
    $c.Disconnect()
    exit 1
  }
  $ran = $seen[$seen.Count - 1].Groups[1].Value
  if ($ran -ne $expect) {
    ""
    "STALE TAB. The method on disk is build $expect; the run was build"
    "$ran. MM4 ran the copy in its open editor tab, not the file just"
    "written. Close the '$want' tab in MM4 and run again."
    $c.Disconnect()
    exit 1
  }
  if (-not $stampChecked) { "build $ran matches the method on disk." }
}
if (-not $started) {
  ""
  "NOTHING RAN. The workspace log gained no MethodStarted line for '$want'."
  "Most likely an MM4 editor tab has unsaved changes (a '*' on the tab)."
  "Save or close it, then run again."
  $c.Disconnect()
  exit 1
}

if ($ranMethod -notlike "*$want*") {
  ""
  "NOTHING RAN. MM4 reported the last result as '$ranMethod', not '$want'."
  "Most likely an MM4 editor tab has unsaved changes (a '*' on the tab)."
  "Save or close it, then run again."
  $c.Disconnect()
  exit 1
}

$c.Disconnect()
"Disconnected."
