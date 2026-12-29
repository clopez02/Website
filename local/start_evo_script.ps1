<#
Starts a script through EVOware's API, in simulation only.

EVOware still shows a script's questions when the API starts it, and a script's own
Set Variable steps overwrite values set through the API. So give it a script written
with "unattended": true, which has its values fixed and asks nothing.

EVOware's API needs its own sign-in. With an account that has a password, you type it
yourself; it is not saved, shown or logged, and the agent never types it. With -NoPassword,
for an account that has none, press the arrow in EVOware's sign-in box. If EVOware then says
"System initialization required", that needs an OK as well.

    powershell -File start_evo_script.ps1 -Script "EvoAgent\Stamp.esc"
#>
param([Parameter(Mandatory)][string]$Script, [string]$User = "admin", [switch]$NoPassword)
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) {
    & "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "& '$PSCommandPath' -Script '$Script' -User '$User' -NoPassword:`$$NoPassword"
    exit $LASTEXITCODE
}
Add-Type -Path 'C:\Program Files (x86)\Tecan\EVOware\API\Interop.Evoapi.dll'
# -NoPassword is for an account that has none, such as the "agent" user Cyrus made.
# The API's own simulation flag means EVOware's offline mode, which has separate arm
# settings ([LihaSimulation]) and no picture. So EVOsim has to be running instead, and
# below, nothing starts unless EVOware's log says it is connected to it.
if (-not (Get-Process EVOSim -ErrorAction SilentlyContinue)) { throw "Start EVOsim first." }
if (Get-Process Evoware -ErrorAction SilentlyContinue) { throw "Close EVOware first. The API has to open it." }
$full = Join-Path 'C:\ProgramData\Tecan\EVOware\database\scripts' $Script
if (-not (Test-Path $full)) { throw "There is no $full" }
$secret = if ($NoPassword) { New-Object Security.SecureString } else { Read-Host "EVOware password for $User" -AsSecureString }
$began = Get-Date
$evo = New-Object EVOAPILib.SystemClass
$at = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try { $evo.Logon($User, [Runtime.InteropServices.Marshal]::PtrToStringBSTR($at), 0, 0) }      # Standard, connected to EVOsim
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($at) }
try {
    # STATUS_LOADING is 2; wait until EVOware has finished starting.
    for ($i = 0; $i -lt 90 -and ([int]$evo.GetStatus() -band 2); $i++) { Start-Sleep 1 }
    $plus = $false; $simulated = $false; $version = ''; $serial = ''
    $evo.GetSystemInfo([ref]$plus, [ref]$simulated, [ref]$version, [ref]$serial)
    # The API reports EVOsim as "not simulated", so its answer is no use here. EVOware's
    # own log names EVOsim, and only when it is what answered as the instrument.
    $log = Get-ChildItem 'C:\ProgramData\Tecan\EVOware\AuditTrail\log\EVO_*.LOG' |
        Where-Object CreationTime -ge $began | Sort-Object CreationTime | Select-Object -Last 1
    $reader = if ($log) { New-Object IO.StreamReader ([IO.File]::Open($log.FullName, 'Open', 'Read', 'ReadWrite')) }
    $text = if ($reader) { $reader.ReadToEnd(); $reader.Close() }
    if ($text -notmatch 'dongle type3D SIM found') { throw "EVOware is not connected to EVOsim, so nothing was started." }
    "Signed in: EVOware $version, connected to EVOsim"
    # No Initialize(): it locks the doors first, and the simulated instrument has none
    # ("Failed to close doorlocks"). EVOware initializes the devices when a run starts.
    $id = $evo.PrepareScript($full)          # a full path here, unlike the Script API
    $evo.StartScript($id, 0, 0)
    "Started $Script"
    # Idle, aborted, stopped and error all end the wait. 1, 3, 4, 7, 9.
    Start-Sleep 5
    $until = (Get-Date).AddMinutes(30)
    do { Start-Sleep 2; $state = $evo.GetScriptStatusEx($id) } while (1, 3, 4, 7, 9 -notcontains [int]$state -and (Get-Date) -lt $until)
    "Ended: $state"
    # The status does not say whether the transfers were right: check_evo_run.py does.
    if ([int]$state -ne 1) { Write-Warning "It did not finish, or EVOware is showing a message."; $failed = $true }
} finally { $evo.Logoff(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($evo) }
if ($failed) { exit 1 }
