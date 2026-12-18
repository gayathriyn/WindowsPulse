# Testing strategy and execution

This document replaces the Phase 1 testing notes. For the latest measured run and evidence
files see [test-report.md](test-report.md). Issue/fix mapping is in
[code-review.md](code-review.md).

## Test layers

| Layer | Tool | Files | Runs on |
| --- | --- | --- | --- |
| API integration and contract | Pytest + FastAPI TestClient | `backend/tests/test_api_*.py`, `test_api_contract.py` | all |
| Regression tests for review fixes | Pytest | `backend/tests/test_regressions.py` | all |
| Boundary and negative tests | Pytest | `backend/tests/test_boundaries.py` | all |
| Database failure paths | Pytest | `backend/tests/test_db_failures.py` | all |
| Concurrency and thread safety | Pytest + threads | `backend/tests/test_concurrency.py` | all |
| Long-duration monitoring | Pytest (simulated + threaded soak) | `backend/tests/test_long_run.py` | all |
| Telemetry and database | Pytest + temporary SQLite | `backend/tests/test_telemetry.py` | all |
| Anomaly rules | Pytest, pure functions | `backend/tests/test_anomaly_rules.py` | all |
| Collectors | Pytest + psutil | `backend/tests/test_collectors.py` | all |
| Monitor engine | Pytest | `backend/tests/test_monitor.py` | all |
| Settings | Pytest | `backend/tests/test_settings.py` | all |
| Reports / benchmarks | Pytest | `backend/tests/test_reports.py`, `test_benchmarks.py` | all |
| Event Log parsing, mocked Win32 import and handle cleanup | Pytest + fake `win32evtlog` | `backend/tests/test_windows_events.py` | all (mocked) |
| Real Windows validation | Pytest, marked `windows` | `backend/tests/test_windows_validation.py`, `test_collectors.py` | Windows 10/11 only |
| Frontend shared states and hook | Vitest + React Testing Library | `frontend/tests/states.test.tsx` | all |
| Frontend components and page | Vitest + RTL | `frontend/tests/components.test.tsx` | all |
| Browser end-to-end | Playwright (Chromium) | `frontend/e2e/smoke.spec.ts`, `windowspulse.spec.ts` | servers running |
| Native module portable logic | C++ self-checking executable | `native/tests/test_native.cpp` | all |
| Native module Win32 snapshot | C++ self-checking executable | `native/tests/test_native.cpp` | Windows only |

Counts after Phase 2: backend **200 collected** (191 passed, 9 Windows-only skipped),
frontend **19 tests**, Playwright **14 tests** (3 smoke + 11 feature tests), native **18 checks**.

## Running

### Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest-cov ruff
.venv/bin/ruff check app tests
.venv/bin/python -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80

# Windows PowerShell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m pytest -m windows -v     # real Windows validation
```

### Frontend

```bash
cd frontend
npm ci
npm run typecheck
npm run lint
npm test                       # or: npm run test:coverage
npm run build
```

### End-to-end (real backend + built frontend)

```bash
# Terminal 1
cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
# Terminal 2
cd frontend && npm run build && npm run start -- --port 3000 --hostname 127.0.0.1
# Terminal 3 (or run scripts/run-e2e-ci.sh, which starts and stops both)
cd frontend && npx playwright install chromium && E2E_BASE_URL=http://127.0.0.1:3000 npm run e2e
```

`scripts/run-e2e-ci.sh` starts both servers, waits, runs Playwright, stops both and returns
the Playwright exit code. Reports go to `docs/test-reports/`, screenshots to
`screenshots/e2e/`.

### Native module

```bash
cd native
cmake -S . -B build && cmake --build build && ctest --test-dir build --output-on-failure
# Windows: add --config Release and run build\Release\windowspulse_native.exe
```

## Recorded result (2026-12-16, Linux cloud VM)

```
backend:  200 collected, 191 passed, 9 skipped, 0 failed in ~27–44 s
          coverage 89% statements; ruff: All checks passed
frontend: 19 passed; typecheck passed; lint passed; build passed (14 static routes)
          coverage 21.51% statements / 73.19% branches / 43.42% functions
e2e:      14 passed in ~48–60 s against real servers (Chromium headless)
native:   18/18 portable checks passed with g++ -std=c++20
```

The 9 skipped tests are Windows-only and skip with an explicit reason. **These results do
not verify Windows-specific behaviour.** See [windows-validation.md](windows-validation.md).

## Isolation and mocking policy

- Backend tests use a temporary SQLite database (`WINDOWSPULSE_DATABASE_URL`), disable the
  background monitor (`WINDOWSPULSE_MONITOR_ENABLED=false`) and a temporary report directory.
- Dynamic tables are cleared after each test (anomalies, benchmarks, reports, process
  snapshots, reliability events, metrics). Settings tests restore changed values themselves.
- OS interfaces are mocked only in isolated tests:
  - access-denied and vanished process mocks (`test_api_processes.py`);
  - fake `win32evtlog` module for Event Log parse/close/import tests (not real Windows API);
  - fake process objects for the PID-reuse CPU cache test;
  - monkeypatched collectors for monitor failure and simulated soak tests.
- Integration tests use real psutil readings, real SQLite, real ReportLab PDFs, real
  benchmarks and real filesystem temp-file cleanup.
- Concurrency tests use real threads and a real SQLite file; the duplicate-insert test uses
  a barrier so eight sessions race the same timestamp.

## What is covered

- **Contract**: exact OpenAPI route set, no termination/kill/suspend/delete route, required
  fields for health/system/process responses, 422/404/405 shapes, validation-error input not
  echoed, CORS allow/deny, request-ID echo, docs and root endpoints.
- **Boundaries and negatives**: percent 0/100/100.01/-0.01, zero and negative non-negative
  metrics, booleans rejected as numbers, NaN/Inf, invalid timestamps, limit/offset/hours
  caps on every paginated route, offset past the end, invalid sort/severity/date, benchmark
  scale and label limits, report title/format/hours limits, threshold ranges for all eight
  keys, anomaly rule exact thresholds (85% CPU, 40-point spike at 60% floor, 1024 MB memory,
  90% disk, severity cut-offs), invalid custom thresholds clamped/ignored.
- **Database failures**: session creation failure returns 503 on six routes; monitor
  `collect_once` propagates an `OperationalError` and counts it; `check_database` reports
  failure without raising; a failed commit rolls back and the session stays usable.
- **Concurrency**: 40 concurrent metric collections, concurrent process list/detail calls,
  eight threads racing one duplicate timestamp (exactly one stored), parallel writers and
  readers, concurrent cleanup and writes, six threads calling `MonitorService.start()` (one
  thread).
- **Long duration**: 1,200 simulated cycles (40 simulated minutes at 2 s) verify 1,200
  distinct samples, no errors, correct anomaly cooldown, retention cleanup leaving 0 expired
  rows in the window; a threaded soak runs the real collector thread at 0.25 s and checks
  clean stop.
- **Telemetry, anomalies, settings, reports, benchmarks, reliability**: all Phase 1 coverage
  preserved (validation, duplicates, downsampling bounds, retention, every anomaly rule,
  cooldown, forced evaluation, filters, report PDF/JSON + download magic bytes, benchmark
  environment/cleanup/comparison, event status/refresh/explanation/filter validation).
- **Windows logic (mocked)**: event XML parsing, level mapping, message vs EventData
  fallback, malformed XML, non-numeric EventID, invalid time fallback, query/event handle
  close on success/failure, missing pywin32 message, channel-open failure continues,
  import/dedupe/explanation/UTC, second import imports 0, duplicate inside one batch.
- **Frontend**: shared states, useApi loading/error/disabled/no-overlap, ThemeProvider
  toggle and persistence, format helpers, UI primitives, ProcessesPage rendering, debounced
  search, sort request, detail panel, error retry.
- **E2E**: see the table in [test-report.md](test-report.md).

## Known gaps

1. Real Windows execution of registry, build, CPU model, protected processes, Event Log
   import, monitor stability and disk/network rates. The tests exist and are wired into
   `scripts/windows-validation.ps1` and two GitHub Actions workflows, but have not run on
   Windows.
2. GitHub Actions workflows have not run remotely (no remote repository).
3. WPR/WPA trace capture and analysis is a documented manual workflow only.
4. The native Win32 branch and CMake build were not compiled here; only the portable logic
   and the non-Windows stub were executed with `g++`.
5. PostgreSQL is untested; SQLite is the only executed database.
6. Frontend statement coverage is low (21.51%); page-level behaviour relies on Playwright.
7. PDF content is validated by magic bytes, size and metadata, not text extraction
   (`pdftotext` is not installed).
8. No load testing, accessibility audit or cross-browser runs (Chromium only).
