# Windows installation guide (Windows 10 and 11)

This guide installs WindowsPulse from source on Windows 10 (2004 or newer) or Windows 11.
No installer, service or cloud account is used. No Administrator rights are required for
normal monitoring.

## 1. Prerequisites

| Component | Version | Notes |
| --- | --- | --- |
| Windows | 10 build 19041+ or 11 | Event Log and registry integration need Windows |
| Python | 3.12 or newer (64-bit) | Install from python.org; tick "Add python.exe to PATH" |
| Node.js | 20 LTS or newer | Includes npm |
| Git | any recent version | To clone the repository |

Verify in PowerShell:

```powershell
py --version
node --version
npm --version
git --version
```

If `py` is not recognised, reinstall Python and enable the launcher, or use `python`.

## 2. Get the code and install the backend

```powershell
git clone <your-repository-url> WindowsPulse
cd WindowsPulse
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.txt` installs `pywin32` only on Windows (`; sys_platform == "win32"`). If
`Activate.ps1` is blocked by execution policy, use one of:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
# or call the interpreter directly without activating:
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 3. Install the frontend

In a second PowerShell window:

```powershell
cd WindowsPulse\frontend
npm ci
npm run build      # optional for production mode; npm run dev is enough for development
```

## 4. Start the application

Terminal 1 (API, monitor and Event Log adapter):

```powershell
cd WindowsPulse\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 (dashboard):

```powershell
cd WindowsPulse\frontend
npm run dev
```

Open **http://localhost:3000** and the API docs at **http://127.0.0.1:8000/docs**.
First start creates `backend\data\windowspulse.db`, seeds settings and starts the monitor.
Allow about 30 seconds before expecting sustained rules to have enough samples.

Helper scripts:

```powershell
.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
.\scripts\start-dev.ps1        # opens both terminals
.\scripts\run-tests.ps1        # pytest + npm test + production build
.\scripts\windows-validation.ps1   # Windows-only validation suite
```

On first run of a downloaded script, use `Set-ExecutionPolicy -Scope Process Bypass` if
PowerShell blocks it.

## 5. Verify the Windows integration

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 4
Invoke-RestMethod http://127.0.0.1:8000/api/system/info | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/reliability/refresh | ConvertTo-Json -Depth 4
```

The System Information page should show the Windows product name, display version (for
example `24H2`), build (for example `26100.xxxx`) and the CPU model from the registry. The
Reliability Events page offers **Import events** only on Windows.

## 6. Permissions

- Normal monitoring (CPU, memory, disk, network, process list) needs no elevation.
- Protected processes return partial rows with `access_denied: true`.
- Reading the System and Application channels of the Event Log normally works as a standard
  user. Some hardened or custom channels can require elevation; WindowsPulse reports the
  access error and continues with the other channel.
- WindowsPulse never terminates, suspends or reprioritises a process and never writes to the
  registry.

## 7. Configuration

Copy `.env.example` to `backend/.env` if you need to change defaults, or set environment
variables before starting uvicorn:

| Variable | Default | Purpose |
| --- | --- | --- |
| `WINDOWSPULSE_DATABASE_URL` | `sqlite:///backend/data/windowspulse.db` | SQLAlchemy URL |
| `WINDOWSPULSE_SAMPLING_INTERVAL_SECONDS` | `2` | Initial seed value |
| `WINDOWSPULSE_RETENTION_HOURS` | `72` | Initial seed value |
| `WINDOWSPULSE_MONITOR_ENABLED` | `true` | Set `false` for read-only runs |
| `WINDOWSPULSE_REPORT_DIR` | `backend/data/reports` | Report output folder |
| `API_INTERNAL_URL` (frontend) | `http://127.0.0.1:8000` | Backend target for the Next.js proxy |

The API has no authentication. Keep it bound to `127.0.0.1` and do not expose port 8000 to
an untrusted network.

## 8. Running as a background service (optional, manual)

There is no installer or service wrapper in the repository. To keep the API running after
closing a terminal, use Windows Task Scheduler with "Run whether user is logged on or not"
and the command:

```
C:\path\to\WindowsPulse\backend\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Set "Start in" to the `backend` folder, and schedule the built frontend with `npm run start`
on port 3000 the same way if needed.

## 9. Optional: Windows Performance Toolkit traces

Install the Windows Performance Toolkit (part of the Windows SDK or ADK), then use
`scripts\wpt-capture.ps1` together with WindowsPulse benchmarks. See
[windows-performance-toolkit.md](windows-performance-toolkit.md). Trace capture and analysis
are not automated by the application.

## 10. Optional: build the native C++ helper

With CMake 3.20+ and Visual Studio Build Tools (C++ workload):

```powershell
cd WindowsPulse\native
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
.\build\Release\windowspulse_native.exe
```

The helper is optional and is not called by the Python backend. See
[native-module.md](native-module.md). It has not been compiled on Windows in this
repository's development environment.

## 11. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Dashboard says "Backend offline" | The API is not running on port 8000 or was bound to another port. Start uvicorn as above. |
| `No module named win32evtlog` | pywin32 was not installed. Activate the venv and run `pip install -r requirements.txt` (or `pip install pywin32`), then restart uvicorn. |
| "Event Log unavailable" on Windows | The adapter returned an error message; open the Reliability Events banner for the exact channel error. Try an elevated terminal only to diagnose, not to bypass a policy. |
| `os.build` is `null` or a registry warning appears | The account cannot read `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion`. Standard users can read it by default; check registry policy. |
| Port 8000 or 3000 in use | Stop the other process or start uvicorn with another port and set `API_INTERNAL_URL` for the frontend. |
| `Activate.ps1` cannot be loaded | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` or use `.venv\Scripts\python.exe` directly. |
| `npm ci` fails | Use Node.js 20 LTS or newer and delete a partial `node_modules` folder before retrying. |
