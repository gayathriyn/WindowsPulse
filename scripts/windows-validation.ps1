#Requires -Version 5.1
<#
.SYNOPSIS
    Runs the Windows-only validation suite on a real Windows 10/11 host.

.DESCRIPTION
    Verifies registry OS/build/CPU values, real process enumeration and
    protected-process handling, real Windows Event Log import from System and
    Application channels, live monitor stability and disk/network counter deltas.

    The script writes a JUnit XML report to docs\test-reports\ and exits with the
    pytest exit code, so a failed check fails the caller.

.PARAMETER Full
    Also run the complete backend test suite after the Windows-only tests.

.PARAMETER SkipInstall
    Skip creating the virtual environment and installing requirements.
#>
param(
    [switch]$Full,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$venvPython = Join-Path $backend ".venv\Scripts\python.exe"
$reportDir = Join-Path $root "docs\test-reports"

if (-not $IsWindows -and $env:OS -ne "Windows_NT") {
    Write-Error "This script must run on Windows 10 or 11."
    exit 2
}

if (-not (Test-Path $venvPython)) {
    if ($SkipInstall) {
        Write-Error "backend\.venv is missing. Run without -SkipInstall first."
        exit 2
    }
    py -3.12 -m venv (Join-Path $backend ".venv")
}

if (-not $SkipInstall) {
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $backend "requirements.txt")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

New-Item -ItemType Directory -Force -Path $reportDir | Out-Null

Write-Host "Host: $([System.Environment]::OSVersion.VersionString)"
Write-Host "Build: $((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuildNumber).$((Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR)"
Write-Host "Python: $(& $venvPython --version)"

$env:WINDOWSPULSE_MONITOR_ENABLED = "false"
Push-Location $backend
try {
    & $venvPython -m pytest -m windows -v --junitxml=(Join-Path $reportDir "windows-validation.xml")
    $code = $LASTEXITCODE
    if ($code -eq 0 -and $Full) {
        & $venvPython -m pytest -v --junitxml=(Join-Path $reportDir "windows-full-suite.xml")
        $code = $LASTEXITCODE
    }
} finally {
    Pop-Location
}

if ($code -eq 0) {
    Write-Host "Windows validation passed." -ForegroundColor Green
} else {
    Write-Host "Windows validation FAILED (exit $code)." -ForegroundColor Red
}
exit $code
