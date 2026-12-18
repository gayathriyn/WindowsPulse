#Requires -Version 5.1
<#
.SYNOPSIS
    Captures a Windows Performance Recorder (WPR) trace for before/after
    WindowsPulse comparisons.

.DESCRIPTION
    WPR is part of the Windows Performance Toolkit (Windows SDK / ADK). This
    script only wraps the documented command-line tools. It does not analyse the
    trace: open the resulting .etl file in Windows Performance Analyzer (WPA)
    and record findings by hand. See docs/windows-performance-toolkit.md.

    Start capture, reproduce the workload, then stop capture:
        .\scripts\wpt-capture.ps1 -Action start -OutputDirectory C:\traces -Name before
        .\scripts\wpt-capture.ps1 -Action status
        .\scripts\wpt-capture.ps1 -Action stop -OutputDirectory C:\traces -Name before

    Cancel an abandoned capture and remove the in-progress logging session:
        .\scripts\wpt-capture.ps1 -Action cancel
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("start", "stop", "status", "cancel")]
    [string]$Action,

    [string]$OutputDirectory = "$env:USERPROFILE\Documents\WindowsPulse\traces",

    [string]$Name = "windowspulse-trace",

    # WPR built-in profiles: CPU, DiskIO, FileIO, Network, GPU, Power, ResidentSet
    [string[]]$Profiles = @("CPU", "DiskIO", "FileIO", "Network")
)

$ErrorActionPreference = "Stop"

$wpr = Get-Command "wpr.exe" -ErrorAction SilentlyContinue
if (-not $wpr) {
    Write-Error "wpr.exe was not found. Install the Windows Performance Toolkit from the Windows SDK or ADK, then run this script in an elevated (Administrator) PowerShell window."
    exit 2
}

switch ($Action) {
    "start" {
        $profileArgs = @()
        foreach ($profile in $Profiles) {
            $profileArgs += "-start"
            $profileArgs += $profile
        }
        & $wpr.Source @profileArgs -filemode
        exit $LASTEXITCODE
    }
    "status" {
        & $wpr.Source -status
        exit $LASTEXITCODE
    }
    "cancel" {
        & $wpr.Source -cancel
        exit $LASTEXITCODE
    }
    "stop" {
        New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
        $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $tracePath = Join-Path $OutputDirectory ("{0}_{1}.etl" -f $Name, $stamp)
        & $wpr.Source -stop $tracePath
        $code = $LASTEXITCODE
        if ($code -eq 0) {
            Write-Host "Trace written: $tracePath"
            Write-Host "Open it with: wpa.exe `"$tracePath`""
            Write-Host "No analysis was performed by this script. Record observations in docs/test-reports/."
        }
        exit $code
    }
}
