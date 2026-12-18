# WindowsPulse

**Understand. Monitor. Diagnose. Optimize.**

WindowsPulse is a local system performance and reliability analyzer for Windows 10 and 11.
It samples real host metrics in a background service, stores telemetry in SQLite, analyzes
processes, detects explainable threshold anomalies, reads the Windows Event Log, runs
bounded benchmarks, and exports diagnostic reports as PDF or JSON.

The project pairs a **FastAPI** backend with a **Next.js App Router** dashboard. Both run
on the user's machine. No telemetry leaves the host, and no cloud service is called.

![Overview dashboard](screenshots/overview.png)

---

## Project status and honesty note

This repository was developed and executed in a **Linux cloud environment**. The Linux run
proves that the API, telemetry pipeline, database, anomaly rules, benchmark runner, report
generator, dashboard and automated tests work. It **does not** prove Windows-specific
behaviour.

| Area | Verified on Linux (this repo) | Requires Windows verification |
| --- | --- | --- |
| psutil CPU / memory / disk / network | Yes, real host readings | — |
| SQLite persistence and retention | Yes | — |
| Process collection and access-denied handling | Yes | Windows protected processes |
| Rule-based anomaly detection | Yes | — |
| Benchmark runner | Yes | — |
| PDF / JSON reports | Yes | — |
| Windows Event Log import | No — returns an honest "unavailable" result | Yes |
| Windows registry OS / CPU details | No — falls back to platform data | Yes |
| Windows build number, display version | No | Yes |
| Playwright end-to-end suite | Yes — 14 tests against real servers (Phase 2) | — |
| Windows validation test suite | Implemented, **not executed** — 8 tests skipped on Linux | Yes |
| WPR/WPA trace workflow | Documented, **no trace captured** | Yes |
| Native C++ helper | Portable logic tested on Linux, **not compiled on Windows** | Yes |
| GitHub Actions workflows | Added, **not run on GitHub** (no remote) | Yes |

When a feature is unavailable, the API returns `supported: false` with a reason and the UI
shows that reason. The application never fabricates events, metrics or test results.

Phase 2 (Windows validation, advanced testing and engineering improvements) is documented in
[the code review](docs/code-review.md), [test execution report](docs/test-report.md),
[Windows validation procedure](docs/windows-validation.md), [Windows installation guide](docs/windows-installation.md),
[Windows Performance Toolkit workflow](docs/windows-performance-toolkit.md),
[native module assessment](docs/native-module.md) and [CI/CD](docs/ci-cd.md).

---

## Features

| Module | What it does |
| --- | --- |
| **A. System information** | OS, build (Windows registry), hostname, CPU model and topology, memory, disks, network interfaces, uptime. MAC addresses and identifiers are excluded. |
| **B. Real-time monitoring** | CPU, memory, disk capacity, disk read/write rate, network send/receive rate and uptime every 2 seconds by default. Rates come from counter deltas; missing reads are reported as missing. |
| **C. Process analyzer** | Live PID, name, CPU, memory, memory share, thread count, status and start time. Search, sort, running filter, detail panel, pagination. Read-only: no termination. |
| **D. Telemetry engine** | Timestamped SQLite samples, validation, duplicate protection, indexes, downsampling, configurable retention and cleanup, structured JSON logs. |
| **E. Anomaly detection** | Six threshold rules plus a disk-activity rule, each with severity, observed value, threshold, explanation, recommendation, cooldown and configurable limits. No machine learning is claimed. |
| **F. Reliability analyzer** | Imports System and Application events from the Windows Event Log through pywin32, with filters, search, date range, detail view and factual explanations for common event IDs. |
| **G. Benchmarking** | CPU SHA-256 chain, memory allocation, file I/O with fsync and temp-file cleanup, and in-process API latency. Results store configuration and environment. |
| **H. Dashboard** | Ten sections, dark and light themes, live charts, loading skeletons, empty states, error handling, connection status and honest non-Windows banners. |
| **I. Diagnostic reports** | PDF (ReportLab) and JSON exports with system configuration, utilization summary, telemetry overview, anomalies, events, benchmarks and recommendations. |

Screenshots: [performance](screenshots/performance.png) ·
[processes](screenshots/processes.png) · [telemetry](screenshots/telemetry.png) ·
[anomalies](screenshots/anomalies.png) · [benchmarks](screenshots/benchmarks.png) ·
[system](screenshots/system.png) · [process detail](screenshots/process-detail.png) · [light theme](screenshots/overview-light.png)

---

## Architecture

```
WINDOWS OPERATING SYSTEM  (or the current host, through psutil)
        |
        v
SYSTEM MONITORING ENGINE        app/services/monitor_service.py
        |                       one daemon thread, its own DB sessions
        v
METRIC COLLECTION SERVICE       app/collectors/metrics.py
        |
        v
TELEMETRY PROCESSING ENGINE     app/services/telemetry_service.py
        |                       validation -> SQLite -> retention
        +---------------------------+
        |                           |
        v                           v
ANOMALY DETECTION            PROCESS ANALYZER
app/analyzers/anomaly_rules  app/collectors/processes.py
        |                           |
        +-------------+-------------+
                      |
                      v
                 FASTAPI  app/api/*
                      |
                      v
                 SQLITE DB  app/models/models.py
                      |
                      v
             NEXT.JS DASHBOARD  frontend/app/*
```

- The collector thread is independent of HTTP requests and of frontend polling.
- Each scheduled collection opens a short-lived SQLAlchemy session. A failed cycle is
  logged and increments an error counter; it does not stop the engine.
- FastAPI uses bump-free request logging with a request ID and duration, plus HTTP error
  handlers. Database errors return `503`, validation errors return `422`.
- The frontend calls same-origin `/api/*`. Next.js rewrites that path to the backend, so the
  browser never needs CORS for normal use and the preview works through one origin.

Detailed design: [docs/architecture.md](docs/architecture.md).

---

## Technology

- **Frontend:** Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, Recharts,
  Lucide React.
- **Backend:** Python 3.12, FastAPI 0.115, Pydantic 2, SQLAlchemy 2, SQLite, psutil.
- **Windows integration:** pywin32 (Event Log via `EvtQuery`), Windows registry reads for
  OS and CPU details. PowerShell is not required at runtime.
- **Tests:** Pytest, HTTPX / FastAPI TestClient, Vitest, React Testing Library, Playwright
  (smoke spec included).

Dependencies are pinned in `backend/requirements.txt` and `frontend/package-lock.json`.

---

## Quick start on Windows 10 / 11

Requirements: **Python 3.12+**, **Node.js 20+**, **npm**, **Git**. No administrator rights are
needed for normal monitoring.

```powershell
git clone https://github.com/<your-account>/WindowsPulse.git
cd WindowsPulse

# Terminal 1 - API and monitoring engine
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 - dashboard
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000**. API docs: **http://127.0.0.1:8000/docs**.

Or run the helper scripts:

```powershell
.\scripts\start-dev.ps1            # opens backend and frontend windows
.\scripts\run-tests.ps1            # pytest, vitest, production build
.\scripts\windows-validation.ps1   # real Windows-only validation suite (8 tests)
.\scripts\wpt-capture.ps1 -Action start   # optional WPR trace (WPT required, elevated)
```

See [docs/windows-installation.md](docs/windows-installation.md) for prerequisites,
permissions, service setup, the optional native helper and troubleshooting.

If `Activate.ps1` is blocked by execution policy, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

On first start the backend creates `backend/data/windowspulse.db`, seeds default settings,
and starts the monitor. Give it about 30 seconds before expecting sustained-anomaly rules to
have enough samples.

### Linux / macOS development

Use `bash scripts/dev.sh`, or:

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
cd ../frontend && npm install && npm run dev
```

Windows-only modules show their unsupported state on other platforms by design.

### Optional environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `WINDOWSPULSE_DATABASE_URL` | `sqlite:///backend/data/windowspulse.db` | Any SQLAlchemy URL. PostgreSQL can be introduced without code changes. |
| `WINDOWSPULSE_SAMPLING_INTERVAL_SECONDS` | `2` | Seed value for the sampler; the database setting wins afterwards. |
| `WINDOWSPULSE_RETENTION_HOURS` | `72` | Seed value for telemetry retention. |
| `WINDOWSPULSE_MONITOR_ENABLED` | `true` | Set `false` for tests or read-only runs. |
| `WINDOWSPULSE_REPORT_DIR` | `backend/data/reports` | Report file location. |
| `WINDOWSPULSE_LOG_LEVEL` | `INFO` | JSON log verbosity. |
| `WINDOWSPULSE_CORS_ORIGINS` | `http://localhost:3000,...` | Extra origins for direct API access. |
| `API_INTERNAL_URL` (frontend) | `http://127.0.0.1:8000` | Backend target for the Next.js proxy. |
| `NEXT_PUBLIC_API_BASE` (frontend) | empty | Use a direct API origin instead of the proxy. |

---

## API overview

All routes are under `/api`; interactive OpenAPI docs are at `/docs`.
Full reference: [docs/api-documentation.md](docs/api-documentation.md).

```
GET  /api/health
GET  /api/system/info
GET  /api/system/metrics
GET  /api/system/metrics/history
GET  /api/system/uptime
GET  /api/system/overview
GET  /api/processes
GET  /api/processes/{pid}
GET  /api/telemetry/history
GET  /api/telemetry/stats
GET  /api/anomalies                 POST /api/anomalies/evaluate
GET  /api/anomalies/{id}
GET  /api/reliability/status        POST /api/reliability/refresh
GET  /api/reliability/events        GET  /api/reliability/events/{id}
GET  /api/benchmarks                POST /api/benchmarks/run
GET  /api/benchmarks/{id}           GET  /api/benchmarks/compare?ids=
GET  /api/reports                   POST /api/reports/generate
GET  /api/reports/{id}              GET  /api/reports/{id}/download
GET  /api/settings                  PUT  /api/settings
```

Pagination uses `limit` / `offset` with caps. Inputs are validated with Pydantic; invalid
values return `422` and unknown records return `404`.

---

## Testing

```bash
cd backend && .venv/bin/python -m pytest     # Linux
cd backend && .\.venv\Scripts\python.exe -m pytest   # Windows PowerShell
cd frontend && npm test                     # Vitest + Testing Library
cd frontend && npm run build                # type-check and production build
```

Latest recorded results from this repository (Phase 2 run, 2026-12-16, Linux cloud VM):

- Backend: **200 collected, 191 passed, 9 skipped, 0 failed** in ~27–44 s; **89% statement
  coverage**; `ruff check app tests` passed. The 9 skipped tests are Windows-only and skip
  with an explicit reason.
- Frontend: **19 passed** (states, hook, theme, helpers, processes page); type check and lint
  passed; coverage 21.51% statements.
- Next.js production build: **passed**, 14 static routes.
- Playwright end-to-end: **14 passed** in ~48–60 s against the real FastAPI backend and built
  Next.js frontend (dashboard loading, live updates, process search/sort, telemetry filter,
  anomaly details, reliability filters, benchmark run, PDF download, theme switching,
  backend disconnection and recovery). Reports: `docs/test-reports/playwright-results.json`
  and `docs/test-reports/playwright-report/`; screenshots: `screenshots/e2e/`.
- Native C++ helper: **18/18 portable checks passed** on Linux with `g++ -std=c++20`; the
  Win32 branch and CMake build were not run here.

Which tests require Windows, what is mocked, measured coverage and known gaps are documented
in [docs/testing.md](docs/testing.md) and [docs/test-report.md](docs/test-report.md). The
Windows validation tests exist but **have not been executed on Windows** in this environment.

---

## Security and privacy

- Monitoring needs no administrator rights. Access-denied processes return partial data.
- **No process termination exists.** There is no endpoint and no UI action that ends,
  suspends or reprioritises a process. Critical process names are identified in the UI.
- No MAC addresses, product keys, serial numbers, usernames in reports, or credentials are
  collected or exported. Usernames appear only in the live process detail view.
- Bind the API to `127.0.0.1` (the quick start does). It has no authentication, so do not
  expose port 8000 to a network you do not control.
- The API is intentionally local-first; a production multi-user deployment would need
  authentication, TLS and rate limiting. **This project does not claim to be production
  ready for that setting.**

---

## Repository layout

```
WindowsPulse/
├── backend/
│   ├── app/
│   │   ├── api/            REST routers and serializers
│   │   ├── analyzers/      pure anomaly rules
│   │   ├── collectors/     metrics, processes, system info, Windows events
│   │   ├── database/       engine, session, initialisation
│   │   ├── models/         SQLAlchemy tables
│   │   ├── schemas/        Pydantic contracts
│   │   ├── services/       monitor, telemetry, anomalies, benchmarks, reports
│   │   ├── utils/          JSON logging, UTC types, platform detection
│   │   └── main.py         FastAPI app, lifespan, validation handler
│   ├── tests/              Pytest suite (200 tests incl. Windows-only validation)
│   ├── pytest.ini, ruff.toml
│   └── requirements.txt
├── frontend/
│   ├── app/                10 dashboard routes
│   ├── components/         shell, UI primitives, charts
│   ├── hooks/              polling hook
│   ├── services/           typed API client
│   ├── tests/              Vitest state and component tests (19)
│   ├── e2e/                Playwright smoke and feature specs (14 tests)
│   └── types/              shared TypeScript contracts
├── native/                 optional C++20 Win32 helper (CMake, RAII, tests)
├── .github/workflows/      CI (Linux, Windows, frontend, E2E, native) and Windows validation
├── docs/                   architecture, API, testing, benchmarking, review, reports, guides
│   └── test-reports/       Playwright JSON/HTML reports from the executed run
├── scripts/                Windows/Unix start and test helpers, validation, WPT capture
├── screenshots/            phase 1 screenshots plus screenshots/e2e/ from Playwright
├── README.md
└── LICENSE
```

---

## Data model

| Table | Purpose |
| --- | --- |
| `system_metrics` | One row per validated sample, unique timestamp, indexes on time. |
| `process_snapshots` | Periodic top-process snapshots for historical context. |
| `anomalies` | Rule findings with observed value, threshold, explanation and recommendation. |
| `reliability_events` | Imported Event Log rows, unique per log + record number. |
| `benchmark_runs` | Configuration, environment, metrics and timing as JSON. |
| `application_settings` | Key/value sampling, retention and threshold settings. |
| `diagnostic_reports` | Report metadata, summary, file path and size. |

Settings seed automatically on first run and are editable at runtime. `create_all` gives a
reproducible initialisation; the SQLAlchemy models are PostgreSQL-ready.

---

## Known limitations

- Windows-specific paths were written defensively and have automated tests, but **could not
  be executed on Windows in this environment**. Treat the Event Log import, registry reads,
  Windows build numbers and protected-process handling as needing a first-run verification on
  Windows 10/11 with `scripts/windows-validation.ps1`.
- GitHub Actions workflow files were added and YAML-checked but **have not run on GitHub**
  (no remote repository or credentials here). The Windows CI job has never executed, so its
  first run may reveal environment-specific assumptions.
- No WPR/WPA trace has been captured or analysed. The workflow, PowerShell capture script and
  evidence template are documentation only.
- The optional native C++ helper was built and tested on Linux with `g++` only; its Win32
  branch and CMake build were not compiled here.
- Frontend unit/component statement coverage is low (21.51%); most page behaviour is covered
  by Playwright E2E tests against the built application.
- Windows Event Log reading uses the `System` and `Application` channels only, newest 200 by
  default, and can require elevation for some channels. It reports access failures rather
  than bypassing them.
- Sampling every two seconds cannot capture sub-second spikes. CPU values are averages
  between collection points.
- The monitor runs in-process. Running multiple uvicorn workers would create multiple
  collectors and duplicate work; use one worker for this app.
- Rule-based detection is deliberately simple. It has no seasonal baseline, per-core
  analysis, paging-rate analysis or GPU metrics. No ML is implemented or evaluated.
- Anomaly persistence has no acknowledgement/resolution workflow. Findings older than the
  retention window are removed by the monitor cleanup (Phase 2); generated report files are
  still kept indefinitely unless deleted manually.
- Report generation queries live system info and up to 2,000 telemetry points. Large windows
  are bounded but PDF generation is synchronous.
- SQLite is used with WAL and a busy timeout. It is not intended for many concurrent writers.
- Benchmarks are indicative, not calibrated. Do not compare across machines or power plans.
- The UI does not offer process termination by design.
- No installers or service registration are included; the project runs from source.

## Roadmap

1. Run `scripts/windows-validation.ps1` and both GitHub Actions workflows on real Windows 10/11
   and fix anything they reveal.
2. Add Alembic migrations and retention for report files.
3. Capture and analyse WPR/WPA traces against WindowsPulse benchmarks and record results.
4. Add per-core CPU, paging and GPU counters through native Windows performance counters.
5. Add acknowledged anomaly states and a diagnostic timeline.
6. Package an installable desktop build (Tauri or MSIX) that starts the API as a sidecar.
7. Add authentication and TLS for non-local deployments.

---

## Interview preparation

A 25-question technical guide covering Windows internals, CPU scheduling, memory management,
processes and threads, system APIs, telemetry, debugging, profiling, Python, C++, REST,
database design and testing is in [docs/interview.md](docs/interview.md). It also contains a
module-by-module technical explanation of this project.

## Documentation

- [Architecture](docs/architecture.md)
- [API documentation](docs/api-documentation.md)
- [Testing strategy](docs/testing.md)
- [Phase 2 test execution report](docs/test-report.md)
- [Phase 2 code review](docs/code-review.md)
- [Windows installation guide](docs/windows-installation.md)
- [Windows validation report and procedure](docs/windows-validation.md)
- [Windows Performance Toolkit workflow](docs/windows-performance-toolkit.md)
- [Benchmarking](docs/benchmarking.md)
- [Native C++ module](docs/native-module.md)
- [CI/CD](docs/ci-cd.md)
- [Interview preparation](docs/interview.md)

## License

MIT. See [LICENSE](LICENSE).
