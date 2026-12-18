# Windows Performance Toolkit workflow

## Status

**No WPR trace has been captured or analysed in this repository's development environment.**
The development host is Linux and has no Windows Performance Recorder (`wpr.exe`) or
Windows Performance Analyzer (`wpa.exe`). This document defines the procedure, the PowerShell
commands and the evidence to record. Treat every "result" section as a template until it is
filled from a real Windows machine.

## What each tool does

| Tool | Role |
| --- | --- |
| Windows Performance Recorder (WPR) | Captures Event Tracing for Windows (ETW) profiles to an `.etl` file. Needs an elevated terminal. |
| Windows Performance Analyzer (WPA) | Opens `.etl` files, graphs CPU, stack, disk, memory and responsiveness data, and supports before/after comparison. |
| WindowsPulse | Always-on light monitoring: trend charts, processes, rule-based anomalies, benchmarks and reports. It is not an ETW profiler and does not replace WPR/WPA. |

Use WPR/WPA for deep, short investigations (for example a 30-second stutter). Use
WindowsPulse for continuous context and repeatable bounded benchmarks.

## Installation

Install the **Windows Performance Toolkit** from the Windows SDK or the Assessment and
Deployment Kit (ADK). Confirm in an elevated PowerShell:

```powershell
Get-Command wpr.exe, wpa.exe, xperf.exe | Select-Object Name, Source
wpr -profiles
```

If `Get-Command` fails, WPT is not installed or not on `PATH` (default location:
`C:\Program Files (x86)\Windows Kits\10\Windows Performance Toolkit\`).

## Standard capture procedure

The repository includes `scripts\wpt-capture.ps1`, which wraps the documented WPR commands
and refuses to run when `wpr.exe` is missing.

### 1. Prepare (elevated PowerShell)

```powershell
cd WindowsPulse
Set-ExecutionPolicy -Scope Process Bypass
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber
# Optional: clean boot state, power plan and build info for the record
powercfg /getactivescheme
```

### 2. Record a WindowsPulse baseline (non-elevated)

Run the benchmark before the trace with the same conditions you will use after:

```powershell
$body = @{ tests = @("cpu", "memory", "file_io", "api_latency"); scale = 1; label = "before-wpt" } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/benchmarks/run -ContentType "application/json" -Body $body
```

### 3. Start a WPR capture (elevated)

```powershell
.\scripts\wpt-capture.ps1 -Action start -Profiles CPU,DiskIO,FileIO,Network
# equivalent raw command: wpr -start CPU -start DiskIO -start FileIO -start Network -filemode
```

For a general responsiveness trace add the built-in `Power` or `GPU` profile only when it
applies; for application start-up issues consider the `GeneralProfile` with first-level
triage or a custom `.wprp` profile.

### 4. Reproduce the workload

Keep the workload short (10–60 seconds) and identical before and after a change. Record the
exact steps and timing in `docs/test-reports/`. For an application issue, start WPR, launch
the application, reproduce the slow action, then stop.

### 5. Stop and save

```powershell
.\scripts\wpt-capture.ps1 -Action stop -OutputDirectory C:\traces -Name before
# writes C:\traces\before_YYYYMMDD_HHMMSS.etl and prints the wpa.exe command
```

On an abandoned capture: `.\scripts\wpt-capture.ps1 -Action cancel` (`wpr -cancel`).
`.\scripts\wpt-capture.ps1 -Action status` shows the active session (`wpr -status`).

### 6. Analyse in WPA (manual)

```powershell
wpa.exe "C:\traces\before_YYYYMMDD_HHMMSS.etl"
```

Analysis checklist — record the numbers you actually see:

| Question | WPA view | What to record |
| --- | --- | --- |
| CPU utilization and saturation | CPU Usage (sampled) / CPU Usage (Precise) | Average and peak %, busiest process, which core(s) |
| Application performance | Processes / Stack / Thread states | Startup time, long waits, context switches |
| Disk and file I/O | Disk Usage / File I/O | Queue length, top file and process |
| Memory pressure | Memory / Virtual Memory | Hard faults, working set growth, paging |
| Network | Network Usage | Throughput and process attribution |

### 7. Before-and-after comparison

1. Make one change (driver, power plan, application setting or code change).
2. Run the same WindowsPulse benchmark with a new label (`after-wpt`).
3. Capture `after` with the same WPR profiles, workload and duration.
4. In WPA, compare the two `.etl` files (open both in the same WPA session and use the
   built-in comparison, or compare the recorded table values side by side).
5. Record: benchmark run IDs, both trace paths, the same-machine confirmation, observed
   differences and any variance. Do not claim an improvement from one noisy run.

WindowsPulse has a benchmark comparison view (`GET /api/benchmarks/compare?ids=...`) that
returns the stored runs side by side. It compares stored measurements only; it does not read
`.etl` files.

## Evidence template (to copy into docs/test-reports)

```markdown
### WPT comparison — <date>
- Host / OS build / CPU / power plan:
- Change under test:
- Baseline: WindowsPulse runs #<ids>, trace before_YYYYMMDD_HHMMSS.etl
- After: WindowsPulse runs #<ids>, trace after_YYYYMMDD_HHMMSS.etl
- WPA observations (CPU avg/peak, process, disk queue, memory faults):
- Interpretation and confidence:
- Limitations (background load, thermal state, cache effects):
```

## Safety and limits

- WPR requires elevation; WindowsPulse itself does not.
- Traces can contain process names, paths and user paths. Treat `.etl` files as local
  diagnostic data; do not attach them to public issues without review.
- Stop captures with `wpr -stop` or `wpr -cancel`; do not leave a logging session active.
- No part of WindowsPulse invokes WPR/WPA automatically.
