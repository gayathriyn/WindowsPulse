# Phase 2 code review

This review covered the whole backend (`backend/app`, `backend/tests`) and frontend
(`frontend/app`, `components`, `hooks`, `services`, `types`, `tests`, `e2e`) before Phase 2
changes. Each reproducible defect received a fix and at least one regression test. Tests are
in `backend/tests/test_regressions.py`, `test_boundaries.py`, `test_db_failures.py`,
`test_concurrency.py`, `test_long_run.py`, `test_api_contract.py` and
`frontend/tests/components.test.tsx`.

## Issues found and fixed

| # | Area | Issue | Impact | Fix | Regression test |
| --- | --- | --- | --- | --- | --- |
| 1 | Monitor lifecycle | A failed settings read (`effective_sampling_interval`) happened outside the loop's error handling. The exception killed the daemon thread while `running` stayed `true`. | Collection stopped silently until process restart. | The interval read is guarded and falls back to the last known interval. `collect_once()` owns all error counters; `_run()` always clears `running` in `finally`. | `test_monitor_loop_survives_settings_read_failure`, `test_monitor_collect_failure_increments_error_and_recovers` |
| 2 | Monitor lifecycle | `start()` set `running = true` after `Thread.start()`, had no lock, and `stop()` reported stopped even if the join timed out. | Race on start; false "stopped" state with a live thread. | A lock guards start/stop; `running` is set before start and only cleared when the thread has exited; a join timeout keeps `running = true` and logs a warning. | `test_monitor_start_is_idempotent_and_stop_reports_stopped`, `test_monitor_start_from_many_threads_starts_one_worker` |
| 3 | Anomaly timing | The monitor passed wall-clock time into anomaly evaluation. Replayed or delayed samples could be compared with the wrong cooldown window. | Wrong cooldown decisions for delayed samples; poor replay determinism. | `evaluate_and_store(..., now=stored.timestamp)` uses the newest sample time. | `test_simulated_long_run_respects_anomaly_cooldown` |
| 4 | API validation | A JSON body containing `NaN` (valid to Python's JSON parser) caused FastAPI's default 422 handler to crash while encoding the rejected input, returning 500 and logging an unhandled error. | A client mistake could raise server errors; raw input was echoed in error bodies. | Custom `RequestValidationError` handler returns a safe `{type, loc, msg}` list and never echoes input. | `test_nan_json_body_returns_422_not_500`, `test_validation_error_does_not_echo_internal_state` |
| 5 | Telemetry validation | `validate_sample` accepted `NaN` and `Infinity` for non-negative fields because `nan < 0` is false; non-datetime timestamps raised `AttributeError`. | Garbage values could be stored; malformed input crashed validation. | `_finite_number` requires finite floats, rejects booleans; ISO-8601 string timestamps are parsed; other timestamp types raise `InvalidSample`. | `test_nan_and_infinity_are_rejected_not_stored`, `test_nan_core_metric_is_rejected_entirely`, `test_iso_string_timestamp_is_accepted_and_bad_timestamp_rejected` |
| 6 | Telemetry write | `store_sample()` rolled back on `IntegrityError` only. Other commit failures left the failed transaction open. | A failed write could poison the session for the rest of the request/cycle. | Any exception during flush/commit rolls back before re-raising. | `test_store_sample_rolls_back_after_commit_failure` |
| 7 | Reports | Report filenames had one-second precision, so two reports created in the same second overwrote the same file and two rows pointed at it. | Data loss / wrong download content. | UTC microsecond stamp plus collision counter in `_unique_report_path`. | `test_reports_created_in_the_same_instant_get_distinct_files` |
| 8 | Error handling | Report, benchmark and reliability endpoints returned raw exception text to clients; the catch-all handler returned the exception class name. | Internal paths and details disclosed. | Logs keep details; responses return a generic message that points to the logs. | `test_report_failure_does_not_leak_internal_exception_text` and the two sibling tests |
| 9 | Process collector | The CPU delta cache was keyed by PID only. A new process that reused a PID inherited the old counters and could show a large false CPU percentage. | Incorrect CPU metric; possible false high-CPU findings. | Cache key is `(pid, create_time)`; entries are pruned by PID and bounded at 4096 entries for `get_process()` callers. | `test_reused_pid_does_not_inherit_previous_process_counters`, `test_process_cpu_still_works_when_create_time_is_denied` |
| 10 | Windows Event Log | The `EvtQuery` handle returned by `EvtQuery` was never closed; only per-event handles were closed. | Native handle leak on every import on Windows. | `_close_evt_handle` closes both query and event handles in `finally` blocks. | `test_collect_closes_query_and_event_handles` (mocked Win32 API; real Windows run still required) |
| 11 | Reliability import | Duplicate detection issued one `SELECT` per event (N+1) and did not deduplicate records inside the same batch before insert. | Extra database round trips; a duplicate event inside one batch hit the unique constraint and rolled back the whole import. | One query loads existing `(log_name, record_number)` keys per scanned log set; the in-memory set handles intra-batch duplicates; timestamps are normalised to UTC. | `test_refresh_imports_and_dedupes_events_on_any_platform`, `test_refresh_dedupes_duplicate_records_inside_one_batch` |
| 12 | Settings | Threshold validation only rejected negative numbers. Values such as `cpu_high_percent: 500` or `cpu_sustained_samples: 0` were accepted. | Rules could be silently disabled, fire constantly, or raise in `mean([])`-style edge cases. | Per-key ranges are enforced with 422 responses, non-finite values are rejected, and `_merge_thresholds` clamps/ignores invalid values passed by direct callers. | `test_invalid_threshold_values_are_rejected` (12 cases), `test_non_finite_threshold_is_rejected`, `test_boundary_thresholds_are_accepted_and_restored`, `test_invalid_custom_thresholds_are_ignored_or_clamped` |
| 13 | Retention | `cleanup_expired` deleted old metrics and snapshots but not old anomalies, although the UI said findings are kept forever. | Unbounded `anomalies` growth. | Cleanup now also removes expired anomalies; settings text was updated; report files remain untouched. | `test_cleanup_also_removes_expired_anomalies` |
| 14 | Benchmarks | The memory benchmark reported `read_mb_per_second` after touching only 2 bytes of each 4 MB block. The number was not a read rate. | Misleading metric. | The read pass now runs `zlib.crc32` over every block, so the rate covers the full allocation. | Existing `test_run_cpu_benchmark` / `test_benchmark_list_and_detail_and_compare` (memory run) and the stored run in `docs/test-report.md` |
| 15 | Frontend polling | `useApi` allowed a slow request to overlap the next interval tick. | Stacked requests and out-of-order updates. | An `inFlight` flag skips overlapping poll ticks; a new path or manual refresh still aborts the old request. | `does not stack overlapping poll requests` (Vitest) |
| 16 | System uptime | `GET /api/system/uptime` let a psutil failure escape as an unhandled error. | 500 with no helpful message. | Returns 503 with a short message. | Covered by the API error-handling path; route smoke test in `test_api_system.py` |

## Correctness and security checks that passed without changes

- **Read-only guarantee**: the OpenAPI schema contains no terminate, kill, suspend, priority or delete route. `test_no_process_termination_or_modification_route_exists` fails if one is added.
- **Report download path**: `download()` resolves the stored path and requires the configured report directory to be a parent. Traversal is not possible through the API because clients only pass an integer ID.
- **Duplicate timestamps**: the unique constraint plus the pre-check reject duplicates; the database constraint wins under concurrency (`test_concurrent_duplicate_store_keeps_exactly_one_row`).
- **SQLite settings**: WAL, `foreign_keys=ON`, `busy_timeout=5000`, `check_same_thread=False` with a short-lived session per request/cycle. The concurrent read/write test passed without lock errors.
- **CORS**: only configured local origins receive `Access-Control-Allow-Origin`; disallowed origins receive no header (`test_cors_preflight_allows_local_frontend_only`).
- **Request IDs**: log lines and response headers share a request ID; caller-supplied IDs are echoed.
- **Resource cleanup**: benchmark temp files are closed and removed in `finally`; collector sessions and response-only sessions close via context managers/dependency; Event Log handles now close in `finally`.
- **Query efficiency**: history queries use indexes and limits; totals use count subqueries; anomalies use a per-rule max query (one per candidate, bounded to seven rules); reports cap telemetry at 2,000 points and lists at 100/20 rows; the reliability N+1 was removed.
- **No secrets in state**: no credentials, tokens or MAC addresses are collected or stored; configuration comes from environment variables and Pydantic settings.

## Reviewed and left as documented design choices

- **In-process daemon thread**: one uvicorn worker only. Multiple workers would duplicate collection. This is stated in the README and architecture.
- **No authentication/TLS**: the API is local-first and bound to `127.0.0.1` by the start scripts. A multi-user deployment would need authentication and is explicitly not claimed.
- **SQLite single writer**: adequate for a local single-user monitor; heavy concurrency is not a target.
- **Synchronous PDF generation and benchmarks**: bounded and short; they occupy a worker thread, not the event loop (sync FastAPI routes run in the threadpool).
- **Downsampling by `id % step`**: an approximation that avoids loading every row. The API reports the true total separately.
- **Windows code paths**: registry reads, the Event Log adapter and the Windows-specific assertions are implemented and reviewed statically, but could not be executed on Windows in this environment. Mocked tests cover parse/import/cleanup logic only. See [windows-validation.md](windows-validation.md).

## Verification after changes

```
backend:  200 tests collected, 191 passed, 9 skipped (Windows-only), 0 failed in ~27–44 s
          coverage 89% statements (--cov-fail-under=80 passes)
          ruff check app tests: All checks passed
frontend: 19 tests passed (2 files), typecheck passed, lint passed, build passed
          coverage 21.51% statements across app/components/hooks/lib/services
e2e:      14 Playwright tests passed against real servers (~48–60 s)
native:   18/18 portable checks passed with g++ -std=c++20 (Windows path not built here)
```

Full details and honest gaps are in [test-report.md](test-report.md).
