# Windows validation report and procedure

## Status in this environment

**Not executed on Windows.** All Phase 2 work was performed in a Linux cloud VM (Ubuntu
24.04 user space, gVisor kernel, Python 3.12.3). The Windows-specific tests are written and
are skipped with an explicit reason on non-Windows hosts:

- `backend/tests/test_windows_validation.py` — 8 tests, all skipped on Linux
  (`Windows 10/11 only`).
- `backend/tests/test_collectors.py::test_windows_event_log_readable_on_windows` — skipped
  (`Windows Event Log only`).

Skipped counts in the Linux run: **9 skipped** out of 200 collected tests.

What **was** executed on Linux and is therefore proven:

- Event XML parsing, level mapping, message fallback, malformed input handling and
  explanation lookup (`test_windows_events.py`).
- Event Log import logic, de-duplication, UTC normalisation and explanations with a mocked
  Win32 module (`test_windows_events.py`).
- Query/event **handle closing** with a fake `win32evtlog` module.
- Non-Windows behaviour: `supported: false`, no fabricated events, honest API flag.
- Platform-independent collectors (psutil CPU/memory/disk/network/processes), anomaly
  rules, SQLite, reports, benchmarks and monitor lifecycle.

What is **not proven** until the suite runs on real Windows:

| Area | Windows test | Checks |
| --- | --- | --- |
| Platform flags | `test_platform_flags_report_windows` | `is_windows`, `feature_support`, `platform_name` |
| Registry OS / build | `test_registry_os_and_build_information` | `ProductName`, `DisplayVersion`, `CurrentBuildNumber`, `UBR`; build >= 19041; values match a direct `winreg` read; no registry warning |
| CPU model / topology | `test_cpu_model_comes_from_registry_and_is_non_empty` | `ProcessorNameString`, logical/physical counts, non-empty model, memory total |
| Process enumeration | `test_real_process_enumeration_and_protected_processes` | own PID present, PID 0/4 visible, memory/threads/start time present, protected rows degrade to partial data, no kill/terminate API on the collector |
| Process CPU delta | `test_process_cpu_delta_is_bounded_between_samples` | two samples 1 s apart give a bounded CPU percentage |
| Event Log retrieval | `test_real_system_and_application_event_logs_import_through_api` | `POST /api/reliability/refresh` reads System and Application, stores real events, detail endpoint works, second import imports 0 |
| Monitoring stability | `test_monitor_thread_runs_stably_on_windows` | 0.5 s interval thread collects >= 4 samples with no errors, stops cleanly |
| Disk / network counters | `test_disk_and_network_rate_calculations_on_windows` | first sample marks rates missing; after an 8 MB file write+fsync and a loopback TCP transfer, disk write and network sent/received rates are positive |

## How to run on Windows 10 or 11

Requirements: Windows 10 2004+ or Windows 11, Python 3.12 (with `pywin32` from
`requirements.txt`), and a normal user account. Administrator rights are not needed for the
tests; run as a standard user to verify the access-denied path honestly. If an event channel
is protected on a locked-down machine, the import reports a message instead of bypassing it.

PowerShell:

```powershell
cd WindowsPulse
.\scripts\windows-validation.ps1            # creates .venv if needed, runs pytest -m windows -v
.\scripts\windows-validation.ps1 -Full      # also runs the whole backend suite
```

The script writes `docs\test-reports\windows-validation.xml` (JUnit) and exits non-zero if any
check fails. Manual equivalent:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -m windows -v
.\.venv\Scripts\python.exe -m pytest -v
```

Manual first-run check of the running application:

```powershell
# Terminal 1
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2
Invoke-RestMethod http://127.0.0.1:8000/api/system/info | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/reliability/refresh | ConvertTo-Json -Depth 5
Invoke-RestMethod "http://127.0.0.1:8000/api/reliability/events?limit=5" | ConvertTo-Json -Depth 5
```

Check that:

1. `os.build` contains `CurrentBuildNumber.UBR` from the registry.
2. `os.display_version` is present (for example `23H2` or `24H2`).
3. `cpu.model` is the processor name, not `Unknown`.
4. Refresh reports scanned events from `System` and `Application`; imported + skipped equals
   scanned (records without a record number are skipped); events appear in
   `/api/reliability/events`.
5. A second refresh imports 0.
6. Protected processes (for example `System`, `Registry`, some `MsMpEng.exe` fields) show
   `access_denied: true` and partial values, not errors.
7. `/api/health` shows `platform.windows_features: true` and `monitor.running: true`.

## CI automation

`.github/workflows/windows-validation.yml` runs the same validation on `windows-latest`
(workflow_dispatch, weekly schedule and pull requests touching collectors/services) and
uploads `docs/test-reports/windows-validation*.xml`. `.github/workflows/ci.yml` also has a
`backend-windows` job that runs `pytest -m windows` and the full suite on `windows-latest`.

**CI workflow status: the workflows have not run on GitHub.** No remote repository or
credentials were available in this environment, so no run ID or result exists. The workflow
files use standard `actions/checkout@v4`, `actions/setup-python@v5`,
`actions/setup-node@v4` and `actions/upload-artifact@v4` steps.

## Known Windows-specific risks (not yet tested)

- `EvtQuery`/`EvtNext` handle types differ between pywin32 versions; the code uses
  `getattr(handle, "Close")` and falls back to `CloseEventLog`. This was tested only with a
  fake module.
- `ProductName` on Windows 11 still reads `Windows 10 ...` on some builds (a Microsoft
  registry quirk). The code shows the registry value as-is; `DisplayVersion` and build number
  provide the real version.
- Protected process fields on Windows 11 (for example `Secure System`, Defender processes)
  depend on privilege level. The API returns partial rows and `access_denied`.
- Disk counters via psutil on Windows use `disk_io_counters()` and include all physical
  drives. On systems with Storage Spaces or some NVMe drivers, counters can be missing; the
  collector reports them as missing rather than zero.
- Windows Event Log import time depends on the number of events and the message provider.
  The default cap is 200 per channel.
- The native C++ module was compiled and tested only on Linux (portable logic tests). Its
  Win32 branch (registry, `GlobalMemoryStatusEx`, Toolhelp32, `GetSystemTimes`) has not been
  compiled on Windows. CI has a Windows native job for this.
