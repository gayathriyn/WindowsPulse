# Test execution report (Phase 2)

Date of run: 2026-12-16 (UTC). All results below come from commands that were actually
executed in this repository's development environment. Nothing in this report was
synthesised.

## Environment

| Item | Value |
| --- | --- |
| Host | Linux cloud VM, gVisor kernel, Ubuntu 24.04 user space |
| CPU / memory | 2 logical CPUs, 4.0 GB RAM |
| Python | 3.12.3 (virtual environment `backend/.venv`) |
| Node / npm | Node 24.22.1, npm 11.x |
| Browser | Playwright 1.48.2, Chromium 130.0.6723.31 (headless) |
| Compiler | system `g++`, `-std=c++20 -Wall -Wextra -Wpedantic` |
| Database | SQLite (temporary test database; dev DB for API/E2E runs) |

## Summary

| Check | Command | Result | Evidence |
| --- | --- | --- | --- |
| Backend lint | `ruff check app tests` | **passed** (`All checks passed!`) | `backend/ruff.toml` |
| Backend tests | `.venv/bin/python -m pytest` | **191 passed, 9 skipped, 0 failed** (200 collected, 27.0 s) | JUnit XML |
| Backend coverage | same with `--cov=app --cov-fail-under=80` | **89% statements**, gate passed | coverage table |
| Frontend type check | `npm run typecheck` | **passed** | `tsc --noEmit` |
| Frontend lint | `npm run lint` | **passed** (`No ESLint warnings or errors`) | `.eslintrc.json` |
| Frontend tests | `npm test` / `npm run test:coverage` | **19 passed** (2 files, 4.3 s with coverage) | Vitest |
| Frontend coverage | `npm run test:coverage` | **21.51% statements**, 73.19% branches, 43.42% functions | `frontend/coverage/` |
| Frontend build | `npm run build` | **passed** (14 static routes, shared JS 87.4 kB) | build log |
| End-to-end | `npx playwright test` against real servers | **14 passed, 0 failed** (47.5 s (latest clean run 1.0 min)) | `docs/test-reports/playwright-results.json`, HTML report |
| Native module (portable) | `g++ ... src/sysinfo.cpp tests/test_native.cpp` | **18/18 checks passed**, no warnings | compiled and executed on Linux |
| Workflow YAML | parsed with PyYAML | **valid** | `ci.yml`, `windows-validation.yml` |
| Windows-only validation | `pytest -m windows` on Linux | **9 skipped** (not executed) | skip reasons |
| Windows Performance Toolkit | not run | **not available on Linux** | no trace exists |
| GitHub Actions remote run | not run | **no remote/credentials** | workflow files only |

Shipped reports kept with the repository:

- `docs/test-reports/playwright-results.json` — machine-readable results of the E2E run.
- `docs/test-reports/playwright-report/index.html` — Playwright HTML report.
- `screenshots/e2e/01-overview.png` … `11-recovered.png` — full-page screenshots captured
  by the passing tests (Linux host, live data).
- `backend/tests/*` — 200 collected tests; `frontend/tests/*` — 19 tests;
  `frontend/e2e/*` — 14 Playwright tests.

## Backend test suite

Before Phase 2: 71 tests collected (70 passed, 1 skipped). After Phase 2: **200 collected,
191 passed, 9 skipped, 0 failed**. New files:

| File | Purpose |
| --- | --- |
| `test_regressions.py` | Reproducible defects from the code review, one test per fix |
| `test_boundaries.py` | Boundary and negative tests for telemetry, API limits, thresholds, anomaly rules |
| `test_db_failures.py` | Database failure paths in API routes and monitor cycles |
| `test_concurrency.py` | Thread safety: collector, process cache, duplicate inserts, concurrent reads/writes, monitor start race |
| `test_long_run.py` | Simulated 40-minute monitoring soak (1,200 cycles) and a real threaded monitor soak |
| `test_api_contract.py` | OpenAPI route set, schema shape, error shapes, CORS, request IDs, absence of termination routes |
| `test_windows_events.py` | Event XML parsing, levels, malformed input, mocked Win32 handle cleanup, import de-duplication (runs on every platform) |
| `test_windows_validation.py` | 8 real Windows checks (skipped on Linux with an explicit reason) |

Existing test files were preserved. One latent test-data defect was corrected:
`test_api_anomalies.py` defined the dictionary key `"timestamp"` twice (ruff `F601`).

Skipped tests (all Windows-only, each with a reason string):

1. `test_collectors.py::test_windows_event_log_readable_on_windows`
2. `test_windows_validation.py::test_platform_flags_report_windows`
3. `test_windows_validation.py::test_registry_os_and_build_information`
4. `test_windows_validation.py::test_cpu_model_comes_from_registry_and_is_non_empty`
5. `test_windows_validation.py::test_real_process_enumeration_and_protected_processes`
6. `test_windows_validation.py::test_process_cpu_delta_is_bounded_between_samples`
7. `test_windows_validation.py::test_real_system_and_application_event_logs_import_through_api`
8. `test_windows_validation.py::test_monitor_thread_runs_stably_on_windows`
9. `test_windows_validation.py::test_disk_and_network_rate_calculations_on_windows`

Backend coverage (statements): total **89%**. Lowest modules: `system_info.py` 68%
(Windows registry branches unexecuted), `windows_events.py` 94% (mocked), `metrics.py` 73%
(error branches), `processes.py` 80% (access-denied branches partly mocked). The
`--cov-fail-under=80` gate used in CI passed locally.

## Frontend tests

`frontend/tests/states.test.tsx` (7 tests, preserved) plus `frontend/tests/components.test.tsx`
(12 tests):

- ThemeProvider: toggle updates the `dark` class and `localStorage`, restores stored light
  theme, defaults to dark.
- UI primitives: `Badge`, `InfoBanner`, `Meter` clamping at 0 and 100.
- Format helpers: number, percent, MB→GB, KB/s→MB/s, bytes, uptime boundaries, humanise, tone.
- `ProcessesPage`: row rendering with protected/limited markers, debounced search request,
  sorting request, detail panel (exe and notes), error state with retry.
- `useApi`: loading → data, API error surface, disabled path, **no overlapping poll requests**
  (regression for the in-flight guard).

Component coverage is 21.51% of statements across all app pages, hooks, lib and services.
Only the shared states, the processes page and helpers are unit-tested; other pages are
covered by Playwright against the real backend. The low statement number is reported as-is,
not padded with trivial tests.

## End-to-end tests (Playwright, real browser, real servers)

Command (servers started separately on 127.0.0.1:8000 and 127.0.0.1:3000, built frontend):

```bash
E2E_BASE_URL=http://127.0.0.1:3000 npx playwright test
```

Result: **14 passed** in 47.5 s (latest clean run 1.0 min) (workers = 1, Chromium headless, 1440×1000):

| Test | What it proves with real HTTP |
| --- | --- |
| smoke: overview, navigation, theme toggle | Existing smoke spec now executes and passes |
| dashboard loading: overview without console errors | Real API data renders; zero console/page errors |
| dashboard loading: all ten sections render | Every route shows its heading with no "Backend offline" |
| live metric updates | Performance page's "Updated" timestamp changes between 2 s polls |
| process searching and sorting | Memory sort request, PID search narrows to one row, detail panel opens |
| telemetry history filtering | "Last hour" changes request to `hours=1` and badge to 1h |
| anomaly details | Thresholds temporarily lowered via API, `POST /api/anomalies/evaluate` creates real findings, first finding expands with recommendation; settings restored in `finally` |
| reliability event filters | Honest unavailable banner on Linux; severity/search/date filters each trigger the matching query; import path runs on Windows |
| benchmark execution | CPU benchmark starts and finishes (HTTP 201, status `completed`), result appears in history |
| PDF report generation | Report created (HTTP 201), download link works, response is `application/pdf`, bytes start with `%PDF-`, size matches metadata |
| theme switching | Light/dark toggles, `wp-theme=light` persists across reload, dark restores |
| backend disconnection and recovery | Browser-level `route.abort("failed")` on `/api/**` shows "Backend offline" and the error panel; after `unroute` and Retry the overview and "Connected" return |

The disconnection test simulates a network outage in the browser, not a stopped server.
No API response is mocked. The anomaly test uses the real rule engine and restores the
original settings; it leaves the generated findings in the local development database.

Screenshots in `screenshots/e2e/`: `01-overview`, `02-performance`, `03-processes`,
`04-telemetry`, `05-anomalies`, `06-reliability`, `07-benchmarks`, `08-reports`,
`09-overview-light`, `10-offline`, `11-recovered`. They show the Linux host with its
non-Windows banner. Screenshot `05-anomalies` was taken while the E2E test thresholds were
temporarily lowered, so its active-threshold panel shows the test values.

Environment note: this VM has no desktop libraries or fonts. To execute the browser tests
locally, Ubuntu 24.04 packages for Chromium's shared libraries and DejaVu fonts were
downloaded with `apt-get download` into `/tmp` and loaded with `LD_LIBRARY_PATH` and
`FONTCONFIG_FILE` for the test process only. Nothing from `/tmp` is part of the repository;
CI uses `npx playwright install --with-deps chromium` instead.

## Performance measurements

One benchmark run through the live API (`POST /api/benchmarks/run`, all four tests, scale 1,
label `phase2-review`) after the memory-read fix, on the shared 2 vCPU / 4 GB Linux VM:

| Test | Duration | Measured result |
| --- | --- | --- |
| CPU (SHA-256 chain) | 0.2425 s | 1,041,590.8 ops/s (250,000 iterations) |
| Memory (128 MB, 4 MB blocks) | 0.1971 s | write 907.6 MB/s, full-pass read (CRC32) 3,149.4 MB/s, allocation 0.1410 s |
| File I/O (16 MB + fsync) | 0.0763 s | write 233.9 MB/s, read 5,048.3 MB/s (page cache) |
| API latency (`GET /api/health` × 20, in-process) | 0.2635 s | median 10.31 ms, p95 16.63 ms, min 5.59 ms, max 21.50 ms, all HTTP 200 |

Environment recorded with the run: Linux, 2 logical/physical CPUs, 4.0 GB RAM, Python
3.12.3, psutil 6.1.1, no Windows build.

These numbers are from one run on a shared VM and are **not** a performance claim or a
before/after comparison. Run-to-run variance is visible even in these results: an earlier
run of the pre-fix memory benchmark reported a meaningless read rate because it touched two
bytes per block; after the fix it reads every byte and reports a plausible ~3.1 GB/s. The
CPU figure also varied between ~1.0 M and ~2.5 M ops/s across runs while the VM was busy.
No speedup is claimed for any change.

The backend response time under the tests is small: the full 200-test suite finishes in
~27–44 s including a 1,200-cycle simulation, a threaded soak and real report/benchmark runs.

## Failures found while executing Phase 2 and their resolution

1. **`NaN` in a JSON request caused HTTP 500.** The new boundary test sent
   `{"thresholds": {"cpu_high_percent": NaN}}`; FastAPI's default validation handler crashed
   while encoding the rejected input (`ValueError: Out of range float values are not JSON
   compliant`). Fixed with a safe `RequestValidationError` handler returning 422. Regression
   tests: `test_nan_json_body_returns_422_not_500`, `test_validation_error_does_not_echo_internal_state`.
2. **Monitor error counters did not increment when `metric_collector.collect()` raised**, and
   the interval-read failure killed the thread. Fixed in `monitor_service.py`. Regression
   tests: `test_monitor_collect_failure_increments_error_and_recovers`,
   `test_monitor_loop_survives_settings_read_failure`.
3. **Anomaly cooldown used wall-clock time instead of sample time**, so the simulated soak
   produced only one finding across 40 simulated minutes. Fixed by passing the newest sample
   timestamp. Regression: `test_simulated_long_run_respects_anomaly_cooldown`.
4. **Playwright locator strict-mode failure** on "CPU utilization" once a real anomaly
   explanation contained the same words. A test-fragility issue, fixed with `{ exact: true }`
   in the two overview tests.
5. **E2E anomaly setup returned 422** because `low_memory_mb: 1,000,000,000` exceeded the new
   schema maximum of 10,000,000. The test now uses 9,000,000 (still far above real memory),
   and the schema limit was kept.
6. **Playwright could not launch Chromium** in this VM (missing system libraries and fonts).
   This was an environment limitation, resolved for the local run as described above; it did
   not require application changes.

See [code-review.md](code-review.md) for the full issue list and fixes.

## Not executed / unverified

| Item | Status | Why / how to verify |
| --- | --- | --- |
| Windows-only pytest suite (8 tests) and the Windows Event Log test | **Not executed** (skipped) | No Windows host in this environment. Run `scripts/windows-validation.ps1` on Windows 10/11 or the `backend-windows` CI job. |
| Real Event Log import on Windows | **Not executed** | Same. Mocked tests cover parsing, dedupe and handle closing only. |
| Windows registry / build / CPU values | **Not executed** | Same. |
| GitHub Actions workflows | **Not executed on GitHub** | No remote or credentials. YAML was parsed locally; every command was run locally except Windows-only parts. |
| WPR capture / WPA analysis | **Not executed** | Linux host, no WPT. Procedure in [windows-performance-toolkit.md](windows-performance-toolkit.md). |
| Native C++ module on Windows and CMake build | **Not executed** | No Windows compiler and no CMake in this VM. Portable tests passed with direct `g++`. CI has Ubuntu + Windows native jobs. |
| PostgreSQL backend | **Not executed** | ORM is portable but only SQLite was tested. |
| macOS | **Not executed** | No macOS host. |

## CI workflow status

`.github/workflows/ci.yml` and `.github/workflows/windows-validation.yml` were created and
their YAML parsed successfully. They have **not** run on GitHub, so there are no run IDs,
badges or remote results. Mandatory gates (no `continue-on-error`): backend ruff, pytest with
`--cov-fail-under=80` on Linux and Windows, Windows validation marker tests, frontend
typecheck/lint/tests/build, Playwright E2E, native CMake build + CTest, and weekly Windows
validation.

## Remaining limitations

- Windows-specific collectors and Event Log import need a first real run on Windows 10/11.
- The Windows validation job may reveal environment-specific assumptions on first run (for
  example `DisplayVersion` on older images or protected-process fields). Treat a failure as a
  finding, not a flake.
- Browser E2E relies on a live monitor producing samples; the anomaly test lowers thresholds
  temporarily and leaves its findings in the local database.
- Frontend unit-test coverage is concentrated on shared states, the processes page and
  helpers; most pages are covered by E2E only.
- Benchmark values are single-run, indicative measurements on a shared VM, not calibrated
  comparisons.
- No load testing, no multi-user authentication, no installer/service packaging.
- WPT traces and analysis are a documented manual workflow, not an implemented automation.
