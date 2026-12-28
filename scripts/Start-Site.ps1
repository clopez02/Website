<#
.SYNOPSIS
    Starts the site locally: the VENUS helper, the dev server, and a browser.

.DESCRIPTION
    Starts each piece in its own window, waits for the site to answer, then
    opens it. Run it again and it reuses whatever is already running instead of
    starting a second copy.

.PARAMETER Shortcut
    Put a "Lab Automation Site" shortcut on the Desktop and stop. Nothing is
    started. Remove it by deleting the shortcut.

.PARAMETER Stop
    Stop the helper and dev server this script started.

.PARAMETER NoHelper
    Start only the site. Use this on a PC with no VENUS installed; the site
    then runs in replay mode.

.EXAMPLE
    .\Start-Site.ps1
    .\Start-Site.ps1 -Shortcut
    .\Start-Site.ps1 -Stop
#>
[CmdletBinding()]
param(
    [switch]$Shortcut,
    [switch]$Stop,
    [switch]$NoHelper,
    [int]$SitePort = 8787,
    [int]$HelperPort = 8765
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$SiteUrl = "http://localhost:$SitePort"
$HelperUrl = "http://127.0.0.1:$HelperPort"

function Test-Listening {
    param([string]$Url)
    try {
        Invoke-WebRequest -Uri $Url -TimeoutSec 3 -UseBasicParsing | Out-Null
        return $true
    } catch [System.Net.WebException] {
        # An HTTP error still means something is answering on that port.
        return $null -ne $_.Exception.Response
    } catch {
        return $false
    }
}

function Get-OurProcesses {
    # What we launched, plus whatever now holds the two ports: wrangler's
    # workerd runtime outlives the npm process that started it.
    # The dev server is a chain: cmd -> npm -> node wrangler-dist/cli.js dev ->
    # workerd. Match every link, and only ones belonging to this checkout.
    $escaped = [regex]::Escape($Root)
    $byCommand = Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine } |
        Where-Object {
            $_.CommandLine -match 'venus_helper\.server' -or
            (($_.CommandLine -match 'wrangler.*\bdev\b' -or $_.CommandLine -match 'workerd' -or
              $_.CommandLine -match 'npm.*\brun\b.*\bdev\b') -and $_.CommandLine -match $escaped)
        }

    $byPort = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalPort -in @($SitePort, $HelperPort) } |
        ForEach-Object { Get-CimInstance Win32_Process -Filter "ProcessId = $($_.OwningProcess)" -ErrorAction SilentlyContinue } |
        Where-Object { $_.Name -match 'node|workerd|python|cmd' }

    @($byCommand) + @($byPort) | Where-Object { $_ } | Sort-Object ProcessId -Unique
}

# ---------------------------------------------------------------- -Shortcut
if ($Shortcut) {
    $linkPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Lab Automation Site.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($linkPath)
    $link.TargetPath = (Get-Command powershell.exe).Source
    $link.Arguments = "-ExecutionPolicy Bypass -NoProfile -File `"$PSCommandPath`""
    $link.WorkingDirectory = $Root
    $link.Description = 'Start the lab automation site and the VENUS helper'
    $link.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,13"
    $link.Save()
    Write-Host "Shortcut created: $linkPath" -ForegroundColor Green
    Write-Host 'Double-click it to start the site. Delete it to undo this.'
    return
}

# -------------------------------------------------------------------- -Stop
if ($Stop) {
    # Two passes: killing npm leaves wrangler's workerd runtime behind, and it
    # can take a moment to show up as the port's owner.
    $stopped = 0
    foreach ($pass in 1..3) {
        $procs = @(Get-OurProcesses)
        if (-not $procs) { break }
        foreach ($p in $procs) {
            Write-Host "Stopping $($p.Name) ($($p.ProcessId))"
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            $stopped++
        }
        Start-Sleep -Seconds 2
    }
    if ($stopped -eq 0) { Write-Host 'Nothing to stop.'; return }
    $left = @(Get-OurProcesses)
    if ($left) {
        Write-Warning ("Still running: " + (($left | ForEach-Object { "$($_.Name) ($($_.ProcessId))" }) -join ', '))
    } else {
        Write-Host 'Stopped.' -ForegroundColor Green
    }
    return
}

# ------------------------------------------------------------------- start
Write-Host "Lab automation site, from $Root" -ForegroundColor Cyan

if (-not (Test-Path (Join-Path $Root 'node_modules'))) {
    Write-Host 'Installing dependencies (first run only)...'
    Push-Location $Root
    try { & npm install } finally { Pop-Location }
}

if (-not $NoHelper) {
    if (Test-Listening $HelperUrl) {
        Write-Host "VENUS helper already running on $HelperUrl" -ForegroundColor Green
    } else {
        $python = (Get-Command python -ErrorAction SilentlyContinue)
        if (-not $python) {
            Write-Warning 'Python not found, so the VENUS helper was not started. The site will run in replay mode.'
        } else {
            Write-Host "Starting the VENUS helper on $HelperUrl"
            Start-Process -FilePath $python.Source `
                -ArgumentList '-m', 'venus_helper.server', '--port', $HelperPort `
                -WorkingDirectory (Join-Path $Root 'local') -WindowStyle Minimized
        }
    }
}

if (Test-Listening $SiteUrl) {
    Write-Host "Site already running on $SiteUrl" -ForegroundColor Green
} else {
    Write-Host "Starting the site on $SiteUrl"
    Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'npm', 'run', 'dev' `
        -WorkingDirectory $Root -WindowStyle Minimized

    Write-Host -NoNewline 'Waiting for it to come up'
    $ready = $false
    foreach ($i in 1..60) {
        Start-Sleep -Seconds 1
        if (Test-Listening $SiteUrl) { $ready = $true; break }
        Write-Host -NoNewline '.'
    }
    Write-Host ''
    if (-not $ready) {
        Write-Warning "The site did not answer on $SiteUrl within a minute. Check the npm window."
        return
    }
}

# Say which mode the site will be in, so a failed helper is obvious here.
$mode = 'replay (no helper)'
if (Test-Listening $HelperUrl) {
    try {
        $health = Invoke-RestMethod -Uri "$HelperUrl/health" -TimeoutSec 5
        $mode = if ($health.available) {
            "live - VENUS $($health.venus_version), simulation=$($health.simulation)"
        } else {
            "replay - helper up, but $($health.reason)"
        }
    } catch { $mode = 'replay (helper did not answer)' }
}

Write-Host "Mode: $mode" -ForegroundColor Green
Write-Host "Opening $SiteUrl"
Start-Process $SiteUrl
Write-Host 'Stop it later with:  .\scripts\Start-Site.ps1 -Stop' -ForegroundColor DarkGray
