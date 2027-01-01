<#
Keeps EVOware open on EVOsim and runs the scripts the EVO helper hands it, one at a time.

    powershell -File evo_runner.ps1

Start it once after the PC has started. EVOware asks for two clicks then: the arrow in its
sign-in box (the "agent" user has no password) and the OK on "System initialization required".
After that, runs need nobody. Press Ctrl+C here, or write a file called "stop" in the jobs
folder, to end it. EVOware stays open.

It never types a password, changes no setting, and runs nothing unless EVOware's own log
says that EVOsim is what answers as the instrument. It takes only scripts in
database\scripts\EvoAgent whose content is still what the helper checked.
#>
param([string]$User = "agent", [string]$Jobs = (Join-Path $PSScriptRoot '..\.local-helper\evo-jobs'), [int]$IdleLimit = 420)
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) {
    & "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -User $User -Jobs $Jobs -IdleLimit $IdleLimit
    exit $LASTEXITCODE
}
$evoware = 'C:\Program Files (x86)\Tecan\EVOware'
$data = 'C:\ProgramData\Tecan\EVOware'
$scripts = Join-Path $data 'database\scripts\EvoAgent'
$warmUp = 'runner-warm-up.esc'
[void](New-Item -ItemType Directory -Force $Jobs); $Jobs = (Resolve-Path $Jobs).Path
Add-Type -Path "$evoware\API\Interop.Evoapi.dll"

function Write-Atomic($path, $value) {       # the helper never sees half a file
    [IO.File]::WriteAllText("$path.tmp", ($value | ConvertTo-Json -Compress))
    for ($i = 0; $i -lt 50; $i++) {          # it may be reading the old one right now
        try { Move-Item -Force "$path.tmp" $path -ErrorAction Stop; return } catch { Start-Sleep -Milliseconds 100 }
    }
    throw "Could not write $path"
}
$status = @{ state = 'starting'; job = ''; note = ''; pid = $PID; started = (Get-Date).ToString('s') }
function Set-Status([string]$state, [string]$job = '', [string]$note = '') {
    if ($status.state -ne $state -or $status.note -ne $note) { "$(Get-Date -Format s) $state $job $note" }
    $status.state = $state; $status.job = $job; $status.note = $note; $status.seen = [DateTimeOffset]::Now.ToUnixTimeSeconds()
    Write-Atomic (Join-Path $Jobs 'status.json') $status
}
function Get-LogText($since) {
    $log = Get-ChildItem "$data\AuditTrail\log\EVO_*.LOG" | Where-Object CreationTime -ge $since | Sort-Object CreationTime | Select-Object -Last 1
    if (-not $log) { return '' }
    $r = New-Object IO.StreamReader ([IO.File]::Open($log.FullName, 'Open', 'Read', 'ReadWrite'))
    try { $r.ReadToEnd() } finally { $r.Close() }
}
function Get-Simulator { Get-Process EVOSim -ErrorAction SilentlyContinue | Select-Object -First 1 }

function Invoke-Script([string]$name, [string]$job) {      # returns how it ended
    $began = Get-Date
    $id = $evo.PrepareScript((Join-Path $scripts $name))
    $evo.StartScript($id, 0, 0)
    Start-Sleep 3
    $lines = -1; $moved = Get-Date; $look = Get-Date
    while ($true) {
        $state = [int]$evo.GetScriptStatusEx($id)
        if (1, 3, 4, 7, 9 -contains $state) { return @{ 1 = 'done'; 3 = 'aborted'; 4 = 'stopped'; 7 = 'error'; 9 = 'error' }[$state] }
        if ((Get-Date) -ge $look) {
            $now = @((Get-LogText $began.AddSeconds(-2)).Split("`n") | Where-Object { $_ -notmatch 'Named Pipe' }).Count
            if ($now -ne $lines) { $lines = $now; $moved = Get-Date }
            $quiet = ((Get-Date) - $moved).TotalSeconds -gt $IdleLimit
            $note = if ($quiet) { "EVOware has logged nothing for $IdleLimit s. It may be showing a message." } else { '' }
            if ($job -eq 'warm-up') { $note = 'Press OK on "System initialization required".' }
            [void](Set-Status $(if ($job -eq 'warm-up') { 'initialize' } elseif ($quiet) { 'stuck' } else { 'busy' }) $job $note)
            $look = (Get-Date).AddSeconds(5)
        }
        Start-Sleep 1
    }
}

Get-ChildItem $Jobs -Filter '*.json' | Where-Object Name -ne 'status.json' | Remove-Item      # jobs from an earlier time are not run
Remove-Item (Join-Path $Jobs 'stop') -ErrorAction SilentlyContinue
if (-not (Test-Path (Join-Path $scripts $warmUp))) { throw "Run this first: python run_evo.py runner-setup" }
if (Get-Process Evoware -ErrorAction SilentlyContinue) { throw "Close EVOware first. Its API has to open it." }
if (-not (Get-Simulator)) { Start-Process "$evoware\Simulation\EVOSim.exe" -WorkingDirectory "$evoware\Simulation"; Start-Sleep 6 }
$sim = (Get-Simulator).Id
if (-not $sim) { throw "EVOsim did not start." }

Set-Status 'sign-in' '' 'Press the arrow in EVOware''s sign-in box.'
$began = Get-Date
$evo = New-Object EVOAPILib.SystemClass
try {
    $evo.Logon($User, '', 0, 0)              # Standard, and not EVOware's own offline mode
    for ($i = 0; $i -lt 90 -and ([int]$evo.GetStatus() -band 2); $i++) { Start-Sleep 1 }
    if ((Get-LogText $began) -notmatch 'dongle type3D SIM found') { throw "EVOware is not connected to EVOsim, so nothing will be run." }
    Set-Status 'initialize' '' 'Press OK on "System initialization required".'
    $ended = @(Invoke-Script $warmUp 'warm-up')[-1]
    if ($ended -ne 'done') { throw "The warm-up script ended with: $ended" }
    Set-Status 'ready'
    while (-not (Test-Path (Join-Path $Jobs 'stop'))) {
        if (-not (Get-Process -Id $sim -ErrorAction SilentlyContinue)) { throw "EVOsim was closed, so nothing more will be run." }
        if (-not (Get-Process Evoware -ErrorAction SilentlyContinue)) { throw "EVOware was closed." }
        Set-Status 'ready'
        $file = Get-ChildItem $Jobs -Filter 'job-*.json' | Sort-Object CreationTime | Select-Object -First 1
        if (-not $file) { Start-Sleep 1; continue }
        $job = Get-Content $file.FullName -Raw | ConvertFrom-Json
        Remove-Item $file.FullName
        $name = [string]$job.script; $id = [string]$job.id; $note = ''; $start = (Get-Date).ToString('s')
        if ($id -notmatch '^[0-9a-f]{8}$') { continue }
        try {
            $path = Join-Path $scripts $name
            if ($name -notmatch '^[A-Za-z0-9-]+\.esc$' -or -not (Test-Path $path)) { throw "It is not one of the helper's scripts." }
            if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $job.sha256) { throw "The script was changed after the helper checked it." }
            $ended = @(Invoke-Script $name $id)[-1]
        } catch { $ended = 'refused'; $note = [string]$_.Exception.InnerException.Message; if (-not $note) { $note = $_.Exception.Message } }
        Write-Atomic (Join-Path $Jobs "result-$id.json") @{ id = $id; script = $name; ended = $ended; note = $note; started = $start; finished = (Get-Date).ToString('s') }
        "$(Get-Date -Format s) $name $ended $note"
    }
    Set-Status 'closed'
} catch { Set-Status 'closed' '' ([string]$_.Exception.Message); throw } finally {
    try { $evo.Logoff() } catch { }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($evo)
}
