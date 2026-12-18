# Architecture

## Goals

1. Read real host metrics; never invent values.
2. Keep collection independent of HTTP traffic and frontend polling.
3. Keep OS-specific code behind adapters so the API stays honest on non-Windows hosts.
4. Keep the database layer portable to PostgreSQL.
5. Make failures visible: structured logs, status fields, explicit error responses.

## Component map

```
Windows host
  ├─ psutil ───────────────► collectors/metrics.py ─────► telemetry_service
  ├─ psutil processes ─────► collectors/processes.py ───► API + snapshots
  ├─ registry / platform ──► collectors/system_info.py ─► API
  └─ Event Log (pywin32) ──► collectors/windows_events.py ► reliability_service
                                                              │
 monitor_service (daemon thread) ──► SQLite (SQLAlchemy) ◄────┘
        │                                   │
        └─ anomaly_rules ◄── recent samples ─┘
                                            │
                                    FastAPI routers
                                            │
                                  Next.js dashboard (proxy)
```

### Backend packages

- `app/collectors/` — OS access only. No SQL, no FastAPI imports. Functions and one
  stateful collector per domain.
- `app/analyzers/` — pure functions. `detect_anomalies` takes samples plus thresholds and
  returns candidates; it can be unit tested without a database.
- `app/services/` — orchestration. Telemetry validation/persistence, monitor thread,
  anomaly persistence and cooldown, benchmark execution, report rendering, Event Log import,
  settings and threshold resolution.
- `app/api/` — HTTP contract. Request validation through Pydantic, pagination, status codes,
  ORM-to-schema conversion.
- `app/models/` — SQLAlchemy declarative tables and indexes.
- `app/database/` — engine creation, session factory, idempotent `init_db()`.
- `app/utils/` — JSON logging, UTC datetime type, platform/feature detection.

## Monitoring lifecycle

`app.main.lifespan`:

1. `init_db()` creates tables and seeds settings. If it fails, the API stays online and health
   reports `degraded`.
2. If monitoring is enabled and the database is ready, `MonitorService.start()` starts one
   daemon thread.
3. On shutdown, `stop()` sets a `threading.Event` and joins the thread with a 5-second bound.

One cycle:

1. `MetricCollector.collect()` reads psutil values and computes rates from the previous
   counters and monotonic elapsed time. It never sleeps and never calls
   `cpu_percent(interval=...)`.
2. `telemetry_service.store_sample()` validates the values, rejects duplicates and writes one
   row. A sample with no valid core metric (CPU, memory, disk) is rejected.
3. `anomaly_service.evaluate_and_store()` runs the rules on the newest 40 samples and stores
   candidates outside the per-rule cooldown.
4. Every 30 seconds the top 40 processes by CPU and memory are stored as one snapshot batch.
5. Every hour expired `system_metrics` and `process_snapshot` rows are deleted according to
   retention.

Failures increment `consecutive_errors`, set `last_error`, and are logged with a traceback.
The loop continues. The wait uses `Event.wait(interval - elapsed)` so it does not drift.

### Why an in-process thread

A desktop-local analyzer needs no broker. One thread has low overhead and keeps deployment
simple. Trade-offs:

- Multiple uvicorn workers would each run a collector. Run one worker.
- A crash of the whole process stops collection, but stored data is intact on restart.
- Collection pauses while the process is stopped; gaps are visible as missing timestamps.

For a service deployment, the same `MonitorService` can move into a separate process with a
small control API; the database schema and services do not change.

## Metric semantics

| Field | Source | Notes |
| --- | --- | --- |
| `cpu_percent` | `psutil.cpu_percent(None)` | Non-blocking; average since the previous call. |
| `memory_percent` | `psutil.virtual_memory()` | Used / total as the OS reports it. |
| `memory_used_mb` | total − available | Available, not free, is the useful Windows figure. |
| `disk_percent` | `psutil.disk_usage(root)` | System volume: `%SystemDrive%\` on Windows, `/` elsewhere. |
| `disk_read_mb_s`, `disk_write_mb_s` | `psutil.disk_io_counters()` deltas | Missing on counter resets or first read. |
| `net_sent_kb_s`, `net_recv_kb_s` | `psutil.net_io_counters()` deltas | Include loopback as psutil reports it. |
| `uptime_seconds` | `psutil.boot_time()` | Wall-clock difference. |

Rate fields are `null` when the platform does not expose counters or the delta is invalid.
The UI prints “—” and the missing list names the reason. Nothing is zero-filled.

Process CPU is computed from `cpu_times` deltas divided by wall time and logical CPU count.
This avoids blocking and gives stable readings between two collections. A process seen for
the first time reports `0.0` with an explanatory note in the detail endpoint.

## Database

All timestamps are stored through `UTCDateTime`: UTC on write, UTC-aware on read. SQLite
otherwise loses timezone information.

```
system_metrics
  id PK, timestamp UNIQUE, cpu_percent, memory_percent, memory_used_mb,
  memory_available_mb, disk_percent, disk_read_mb_s, disk_write_mb_s,
  net_sent_kb_s, net_recv_kb_s, disk_total_gb, disk_free_gb, uptime_seconds,
  collection_status, missing_metrics, created_at
  INDEX (timestamp DESC), (created_at)

process_snapshots
  id PK, timestamp, pid, name, cpu_percent, memory_mb, memory_percent,
  num_threads, status, started_at, username, access_denied
  INDEX (timestamp), (pid, timestamp)

anomalies
  id PK, anomaly_type, detected_at, severity, metric, observed_value,
  threshold_value, explanation, recommendation, sample_count, created_at
  INDEX (detected_at), (anomaly_type, detected_at), (severity)

reliability_events
  id PK, log_name, record_number, event_id, source, timestamp, severity,
  category, description, explanation, imported_at
  UNIQUE (log_name, record_number), INDEX (timestamp), (severity)

benchmark_runs
  id PK, test_name, configuration JSON text, environment JSON text,
  metrics JSON text, started_at, finished_at, duration_seconds, status,
  error_message
  INDEX (started_at)

application_settings
  key PK, value, description, updated_at

diagnostic_reports
  id PK, title, format, file_path, summary, size_bytes, created_at
  INDEX (created_at)
```

### Query strategy

- History is filtered by indexed timestamp and ordered ascending.
- Total counts use a subquery count rather than loading rows.
- `query_downsampled` uses `id % step = 0` for long ranges. IDs are monotonic, so this gives
  an even sample without loading hundreds of thousands of rows. It is an approximation, and
  the API returns the true total separately.
- SQLite runs in WAL mode, with `foreign_keys=ON` and `busy_timeout=5000`.

### PostgreSQL path

Only `WINDOWSPULSE_DATABASE_URL` changes. The ORM uses portable types. JSON is stored as text
today; switching to `JSONB` would be a model-level optimisation, not a redesign. Indexes,
UTC handling and session management already work on both engines. Add Alembic before the
schema evolves in production.

## Anomaly rules

| Rule | Data needed | Trigger |
| --- | --- | --- |
| `sustained_high_cpu` | ≥ max(5, N) CPU samples | Mean of last N ≥ 85% |
| `unusual_memory_consumption` | ≥ N memory samples | Mean of last N ≥ 90% |
| `cpu_spike` | baseline + newest | Newest − baseline ≥ 40 points and newest ≥ 60% |
| `low_available_memory` | newest sample | Available < 1024 MB |
| `low_disk_space` | newest sample | Used ≥ 90% (free ≤ 10%) |
| `network_activity_change` | baseline + newest | Newest ≥ 5× baseline and ≥ 512 KB/s |
| `disk_activity_spike` | baseline + newest | Newest ≥ 8× baseline and ≥ 5 MB/s |

Sustained rules prevent one busy moment from being labelled a failure. Severity is graded,
not maximal: a 90% average is a warning; near-saturation becomes critical. Findings are
deduplicated per rule with a configurable cooldown (default 10 minutes). The thresholds are
stored in `application_settings` and editable at runtime.

Limitations: the baseline is a short moving window, not a per-hour seasonal model. Detection
has no paging-rate input, no per-core imbalance analysis and no ML. Those are stated in the
report too.

## Windows-specific adapters

### Registry

`collect_system_info` reads `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion` for
`ProductName`, `DisplayVersion`, `CurrentBuildNumber`, `UBR`, and
`HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0` for the CPU model. Every read fails soft
to a platform fallback and adds a warning.

### Event Log

`collect_windows_events`:

1. Imports `win32evtlog`; if missing on Windows, returns an actionable message.
2. Queries `System` and `Application` with reverse direction, newest first.
3. Renders event XML, parses EventID, Provider, Level, TimeCreated, EventRecordID and message.
4. Maps Level 1/2/3/4 to critical/error/warning/information.
5. Adds an explanation for common reliability IDs (41, 1001, 6008, 6005, 6006, 7000, 7009,
   7011, 7023, 7031, 7034, 1000, 1002, 51, 153, 129, 55, 98). Unknown IDs get a generic,
   clearly labelled explanation.
6. Deduplicates by `(log_name, record_number)` on import.

Windows API failures are caught and returned as messages. Events are never synthesised.

### Platform honesty

`feature_support()` supplies `platform`, `windows_features`, `event_log` and
`process_termination`. The dashboard shows a persistent banner when Windows features are
absent. API responses include the same object, so clients do not have to guess.

## Frontend

- Next.js App Router, all dashboard pages are client components that use a shared `useApi`
  polling hook. Polling pauses when the tab is hidden.
- Requests are relative (`/api/...`) and proxied by Next.js to the backend, avoiding CORS and
  keeping the preview working through one origin.
- Charts (Recharts) only render after data exists, with explicit empty states.
- Theme is a CSS-variable palette with a `dark` class, persisted in localStorage and applied
  before paint by a tiny inline script.
- Loading skeletons, error panels with retry, and empty states are shared components so every
  page behaves consistently.

## Reliability and performance decisions

- Collection is non-blocking; rates use counters, not sleeps.
- No polling loop starts duplicate timers; the hook cleans up intervals and aborts requests.
- API payload caps: 2,000 history rows, 500 processes, 500 events, 500 anomalies, 200 reports.
- Batched process snapshots (one timestamp per batch), one commit per batch.
- Long-range telemetry is downsampled before serialization.
- Exceptions are logged with context; background failures are visible in `/api/health` and in
  the dashboard monitoring card.
- Request logging is JSON with method, path, status, duration and request ID.

## Phase 2 review improvements

- **Monitor lifecycle**: `start()`/`stop()` are guarded by a lock; `running` is set before the
  thread starts and only cleared after the thread exits. The settings-interval read is inside
  the loop's error handling and falls back to the last interval, so a database or settings
  error cannot kill the collector thread. `collect_once()` owns the error counters for every
  failure. A join timeout keeps reporting `running = true`.
- **Anomaly timing**: the monitor evaluates rules with `now = stored.timestamp` (the newest
  sample time), keeping cooldown ordering correct for delayed or replayed samples.
- **Request validation**: a custom `RequestValidationError` handler returns a safe
  `{type, loc, msg}` list with HTTP 422. The default handler echoed raw input and crashed
  when the input contained `NaN` or `Infinity`.
- **Telemetry validation**: non-finite numbers (`NaN`, `±inf`) and booleans are dropped;
  ISO-8601 string timestamps are parsed; failed commits roll back for every exception type.
  Retention cleanup now also deletes expired anomaly rows (report files are kept).
- **Process CPU cache**: keyed by `(pid, create_time)` instead of PID so a reused PID does
  not inherit the previous process's CPU counters; entries are pruned and bounded.
- **Windows Event Log**: both the `EvtQuery` handle and each event handle close in `finally`
  blocks. Import loads existing `(log_name, record_number)` keys in one query and dedupes
  records inside the same batch before insert; timestamps are normalised to UTC.
- **Thresholds**: per-key ranges are enforced in the API schema; non-finite values are
  rejected; direct callers of the anomaly rules get invalid threshold values ignored or
  clamped.
- **Reports**: filenames use a UTC microsecond stamp plus collision counter. Error responses
  for reports, benchmarks and the reliability import return a generic message and keep the
  detail in logs.
- **Benchmarks**: the memory read phase computes CRC32 over every byte, so read MB/s is a
  full-pass measurement.
- **Frontend polling**: `useApi` skips an interval tick while a request is in flight.
- **Optional native helper**: `native/` contains an independent C++20 helper (RAII handles,
  registry/memory/Toolhelp/GetSystemTimes) for cross-checking host data. It is not used by the
  Python runtime. See [native-module.md](native-module.md).
- **CI**: `.github/workflows/ci.yml` and `windows-validation.yml` define mandatory Linux,
  Windows, frontend, E2E and native jobs. See [ci-cd.md](ci-cd.md).
