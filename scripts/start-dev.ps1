# Start the API and the dashboard together in two PowerShell windows.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Start-Process powershell -ArgumentList "-NoExit", "-File", (Join-Path $root "scripts\start-backend.ps1")
Start-Sleep -Seconds 3
Start-Process powershell -ArgumentList "-NoExit", "-File", (Join-Path $root "scripts\start-frontend.ps1")
Write-Host "Two windows opened. The dashboard appears at http://localhost:3000 after startup."
