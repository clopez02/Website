<#
Starts a script through EVOware's API, in simulation only, with values for its variables.

You type the EVOware password yourself. It is not saved, shown or logged, and the
agent never sees it: EVOware's API answers "No Logon" to everything until someone signs in.

    powershell -File start_evo_script.ps1 -Script "EvoAgent\Stamp.esc" -Set "nSamples=8;volUl=50"
#>
param([Parameter(Mandatory)][string]$Script, [string]$Set = "", [string]$User = "admin")
$ErrorActionPreference = 'Stop'
if ([Environment]::Is64BitProcess) {
    & "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -Script $Script -Set $Set -User $User
    exit $LASTEXITCODE
}
Add-Type -Path 'C:\Program Files (x86)\Tecan\EVOware\API\Interop.Evoapi.dll'
$secret = Read-Host "EVOware password for $User" -AsSecureString
$evo = New-Object EVOAPILib.SystemClass
$at = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try { $evo.Logon($User, [Runtime.InteropServices.Marshal]::PtrToStringBSTR($at), 0, 1) }      # 0 = Standard, 1 = simulation
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($at) }
try {
    # STATUS_LOADING is 2; wait until EVOware has finished starting.
    for ($i = 0; $i -lt 90 -and ([int]$evo.GetStatus() -band 2); $i++) { Start-Sleep 1 }
    $plus = $false; $simulated = $false; $version = ''; $serial = ''
    $evo.GetSystemInfo([ref]$plus, [ref]$simulated, [ref]$version, [ref]$serial)
    if (-not $simulated) { throw "EVOware is not in simulation, so nothing was started." }
    "Signed in: EVOware $version, simulation."
    $evo.Initialize()
    for ($i = 0; $i -lt 120 -and ([int]$evo.GetStatus() -band 8); $i++) { Start-Sleep 1 }
    $id = $evo.PrepareScript($Script)
    foreach ($pair in ($Set -split ';' | Where-Object { $_ })) {
        $name, $value = $pair -split '=', 2
        $evo.SetScriptVariable($id, $name.Trim(), [double]$value)
        "Set $($name.Trim()) = $value"
    }
    $evo.StartScript($id, 0, 0)
    "Started $Script"
    # Idle, aborted, stopped and error all end the wait. 1, 3, 4, 7, 9.
    Start-Sleep 5
    do { Start-Sleep 2; $state = $evo.GetScriptStatusEx($id) } while (1, 3, 4, 7, 9 -notcontains [int]$state)
    "Ended: $state"
} finally { $evo.Logoff(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($evo) }
