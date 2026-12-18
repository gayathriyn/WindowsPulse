# CI/CD

## Workflows

| File | Trigger | Jobs |
| --- | --- | --- |
| `.github/workflows/ci.yml` | push to any branch, pull request, manual | `backend-linux`, `backend-windows`, `frontend`, `e2e`, `native` (Ubuntu + Windows matrix) |
| `.github/workflows/windows-validation.yml` | manual, weekly schedule, pull requests touching Windows code | `windows-validation` on `windows-latest` |

Every job is mandatory: no `continue-on-error` is set, and a failed step fails the run.
Upload steps use `if: always()` so reports are kept after a failure.

## What each job enforces

### `backend-linux` (ubuntu-latest, Python 3.12)
1. `pip install -r backend/requirements.txt pytest-cov ruff`
2. `ruff check app tests` — undefined names, unused imports, import order, syntax checks.
3. `pytest --cov=app --cov-report=term-missing --cov-report=xml --cov-fail-under=80 --junitxml=...`
   The local total is 89%; the gate fails below 80%.
4. Uploads `coverage.xml` and `junit.xml`.

### `backend-windows` (windows-latest, Python 3.12, PowerShell)
1. `ruff check app tests`.
2. Prints the Windows version/build for the run log.
3. `pytest -m windows -v` — the 8 real Windows validation tests (registry, build, CPU,
   processes, Event Log, monitor stability, disk/network rates).
4. Full `pytest` with coverage and JUnit output.
5. Uploads the reports.

### `frontend` (ubuntu-latest, Node 20)
1. `npm ci`.
2. `npm run typecheck` (`tsc --noEmit`).
3. `npm run lint` (`next lint`, `next/core-web-vitals` rules).
4. `npm run test:coverage` (Vitest + v8 coverage).
5. `npm run build` (production build and Next.js type check).
6. Uploads the coverage folder.

### `e2e` (ubuntu-latest, needs `frontend`)
1. Creates `backend/.venv` and installs requirements; `npm ci` for the frontend.
2. `npx playwright install --with-deps chromium`.
3. Runs `scripts/run-e2e-ci.sh`: starts uvicorn on 127.0.0.1:8000 and the Next.js server on
   127.0.0.1:3000 (builds first if `.next/BUILD_ID` is missing), waits for both, runs
   `npx playwright test`, stops both servers and exits with the Playwright status.
4. Uploads `docs/test-reports/`, `screenshots/e2e/` and `frontend/test-results/`.

### `native` (matrix: ubuntu-latest, windows-latest)
1. `cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Release`
2. `cmake --build native/build --config Release`
3. `ctest --test-dir native/build -C Release --output-on-failure`

On Windows the Win32 snapshot assertions run; on Linux only the portable CPU math and RAII
tests run, and the snapshot test asserts the honest unsupported result.

### `windows-validation` (windows-latest)
Calls `scripts/windows-validation.ps1 -SkipInstall`, writes
`docs/test-reports/windows-validation.xml` and uploads it.

## Status of CI workflows

**These workflow files have not been executed on GitHub.** The project has no remote
repository or Actions credentials in this environment. What has been verified locally is the
same command set each job runs:

| Check | Local equivalent | Result |
| --- | --- | --- |
| Backend lint | `ruff check app tests` | passed |
| Backend tests + gate | `pytest --cov=app --cov-fail-under=80` | 191 passed, 9 skipped, 89% |
| Frontend typecheck | `npm run typecheck` | passed |
| Frontend lint | `npm run lint` | passed |
| Frontend tests + coverage | `npm run test:coverage` | 19 passed |
| Frontend build | `npm run build` | passed |
| Playwright E2E | `npx playwright test` (Linux, manual) | 14 passed |
| Native build | `g++ -std=c++20 ...` directly | 18/18 portable checks |
| Windows validation | `pytest -m windows` on Linux | skipped, 9 skipped |
| YAML syntax | parsed with a YAML parser (see test report) | valid |

Before enabling branch protection, push the repository to GitHub and watch the first run.
The most likely first-run risks are the Windows validation job (new Windows-only assertions)
and Playwright timing on a slower runner (60 s per-test timeout is configured; retries = 1
when `CI` is set).

## Local reproduction

```bash
# Backend
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest-cov ruff
.venv/bin/ruff check app tests
.venv/bin/python -m pytest --cov=app --cov-fail-under=80

# Frontend
cd ../frontend
npm ci
npm run typecheck && npm run lint && npm run test:coverage && npm run build

# E2E against real servers
bash ../scripts/run-e2e-ci.sh

# Native (portable logic on Linux/macOS)
cd ../native
cmake -S . -B build && cmake --build build && ctest --test-dir build --output-on-failure
```

## Adding a check

Add new mandatory checks as normal workflow steps (no `continue-on-error`). Keep local and CI
commands identical so a green local run predicts a green CI run. Do not commit secrets; if
deployment credentials are ever needed, use GitHub Secrets and environment variables.
