# Run all automated checks for WindowsPulse.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Set-Location (Join-Path $root "backend")
& .\.venv\Scripts\python.exe -m pytest

Set-Location (Join-Path $root "frontend")
npm test
npm run build

Write-Host "All checks finished."
