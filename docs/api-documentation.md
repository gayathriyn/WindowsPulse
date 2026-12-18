# API documentation

Base URL: `http://127.0.0.1:8000/api`
Interactive OpenAPI: `http://127.0.0.1:8000/docs`
All timestamps are ISO 8601 UTC. `null` means "not available"; it is never a placeholder for
zero.

## Conventions

- `limit` / `offset` pagination, with capped limits (usually 500).
- Validation errors: `422` with a Pydantic detail array.
- Missing resources: `404` with `{"detail": "..."}`.
- Database failure: `503` with a generic message; the server log has the traceback.
- Benchmark overlap: `409`.
- Every response includes an `X-Request-ID` header set by request logging.

---

## Health

### `GET /api/health`

Returns API, database, platform and monitor status.

```json
{
  "status": "ok",
  "app": "WindowsPulse",
  "version": "1.0.0",
  "environment": "development",
  "platform": {
    "platform": "windows",
    "windows_features": true,
    "event_log": true,
    "process_termination": true,
    "message": "Windows APIs are available on this host."
  },
  "database": { "status": "ok", "message": null },
  "monitor": {
    "running": true,
    "enabled": true,
    "sampling_interval_seconds": 2.0,
    "started_at": "2026-12-13T05:03:44Z",
    "last_sample_at": "2026-12-13T05:04:12Z",
    "samples_collected": 25,
    "consecutive_errors": 0,
    "last_error": null
  },
  "server_time": "2026-12-13T05:04:18Z"
}
```

`status` is `degraded` when the database check fails or the monitor has consecutive errors.

---

## System

### `GET /api/system/info`

Static host information. Fields: `os`, `cpu`, `memory`, `disks[]`, `network[]`,
`uptime_seconds`, `boot_time`, `platform`, `collected_at`, `warnings[]`.

```json
{
  "os": {
    "name": "Windows 11 Pro", "version": "23H2", "release": "11",
    "build": "22631.4460", "display_version": "23H2",
    "architecture": "AMD64", "hostname": "DESKTOP-EXAMPLE", "is_windows": true
  },
  "cpu": {
    "model": "AMD Ryzen 7 5800X 8-Core Processor", "architecture": "AMD64",
    "logical_count": 16, "physical_count": 8,
    "max_frequency_mhz": 3800.0, "current_frequency_mhz": 3793.0
  },
  "memory": { "total_gb": 32.0, "available_gb": 18.4, "used_gb": 13.6,
              "percent": 42.5, "swap_total_gb": 9.5, "swap_used_gb": 1.2 },
  "disks": [{ "device": "C:\\", "mountpoint": "C:\\", "filesystem": "NTFS",
              "total_gb": 931.5, "used_gb": 512.3, "free_gb": 419.2,
              "percent": 55.0, "accessible": true, "error": null }],
  "network": [{ "name": "Ethernet", "addresses": ["192.168.1.20"],
                "is_up": true, "speed_mbps": 1000 }],
  "uptime_seconds": 86400.0,
  "boot_time": "2026-12-12T05:00:00Z",
  "platform": { "...": "..." },
  "collected_at": "2026-12-13T05:00:00Z",
  "warnings": []
}
```

MAC addresses and identifiers are deliberately omitted.

### `GET /api/system/metrics`

Current sample. Reads the host synchronously; falls back to the last stored sample if live
collection throws.

```json
{
  "sample": {
    "timestamp": "2026-12-13T05:04:14Z",
    "cpu_percent": 21.0, "memory_percent": 22.7,
    "memory_used_mb": 929.5, "memory_available_mb": 3166.5,
    "disk_percent": 48.2, "disk_read_mb_s": 0.4, "disk_write_mb_s": 1.1,
    "net_sent_kb_s": 14.3, "net_recv_kb_s": 23.5,
    "disk_total_gb": 500.0, "disk_free_gb": 259.0, "uptime_seconds": 2160.0,
    "collection_status": "ok", "missing_metrics": []
  },
  "source": "live",
  "platform": { "...": "..." }
}
```

### `GET /api/system/metrics/history`

Query: `hours` (1–720, default 1), `limit` (1–2000), `offset` (≥0).
Returns `items[]`, `total`, `start`, `end`, `resolution_seconds`.

### `GET /api/system/uptime`

```json
{ "uptime_seconds": 86400.0, "boot_time": "2026-12-12T05:00:00Z",
  "collected_at": "2026-12-13T05:00:00Z" }
```

### `GET /api/system/overview`

Dashboard payload. Query: `history_minutes` (1–120, default 15).

Includes `sample`, `history[]`, `top_cpu[5]`, `top_memory[5]`, `anomalies[5]`,
`reliability_events[5]`, `monitor`, `platform`, `process_count`, `access_denied_count`,
`boot_time`.

---

## Processes

### `GET /api/processes`

Query:

| Name | Values | Default |
| --- | --- | --- |
| `search` | name fragment or exact PID | none |
| `sort_by` | `cpu`, `memory`, `name`, `pid` | `cpu` |
| `order` | `asc`, `desc` | `desc` |
| `status` | `all`, `running` | `all` |
| `limit` | 1–500 | 50 |
| `offset` | ≥0 | 0 |

Returns `items[]`, `total`, `limit`, `offset`, `sort_by`, `order`, `platform`,
`access_denied_count`.

```json
{
  "items": [{
    "pid": 4242, "name": "chrome.exe", "cpu_percent": 12.5,
    "memory_mb": 842.1, "memory_percent": 2.7, "num_threads": 34,
    "status": "running", "started_at": "2026-12-13T04:00:00Z",
    "username": "DESKTOP\\user", "exe": null,
    "access_denied": false, "is_critical": false
  }],
  "total": 212, "limit": 50, "offset": 0,
  "sort_by": "cpu", "order": "desc",
  "platform": { "...": "..." },
  "access_denied_count": 4
}
```

### `GET /api/processes/{pid}`

Returns `process` plus `notes[]` (for example, why CPU is 0.0 on first sight or which fields
need more privileges) and `platform`. `404` when the process is gone.

There is **no termination endpoint**. Monitoring is read-only.

---

## Telemetry

### `GET /api/telemetry/history`

Query: `hours` (1–720, default 6), `limit` (10–2000), `offset`.
Returns `items[]` with `timestamp`, `cpu_percent`, `memory_percent`, `disk_percent`,
`net_total_kb_s`, `uptime_seconds`, `collection_status`; plus `total`, `hours`, `start`, `end`.
Long ranges are downsampled evenly when `total > 2 × limit`.

### `GET /api/telemetry/stats`

Query: `hours` (default 24). Returns `sample_count`, `start`, `end`, `cpu_avg`, `cpu_max`,
`memory_avg`, `memory_max`, `disk_avg`, `sample_interval_seconds`.

---

## Anomalies

### `GET /api/anomalies`

Query: `hours` (default 24), `severity` (`info|warning|critical`), `anomaly_type`, `limit`
(1–500), `offset`.

```json
{
  "items": [{
    "id": 12, "anomaly_type": "sustained_high_cpu", "severity": "warning",
    "metric": "cpu_percent", "observed_value": 91.2, "threshold_value": 85.0,
    "detected_at": "2026-12-13T05:00:00Z",
    "explanation": "CPU utilization averaged 91.2% over the last 5 samples...",
    "recommendation": "Open Process Analyzer and sort by CPU...",
    "sample_count": 5
  }],
  "total": 1, "limit": 50, "offset": 0, "hours": 24,
  "active_thresholds": { "cpu_high_percent": 85.0, "...": 0 },
  "platform": { "...": "..." }
}
```

### `POST /api/anomalies/evaluate`

Body optional: `{"force": true}`. `force` bypasses the cooldown and can create duplicate
findings in the same window; use it for demos. Returns `evaluated_samples`, `new_anomalies[]`,
`message`.

### `GET /api/anomalies/{id}` — single finding, `404` if missing.

Types: `sustained_high_cpu`, `unusual_memory_consumption`, `cpu_spike`,
`low_available_memory`, `low_disk_space`, `network_activity_change`, `disk_activity_spike`.

---

## Reliability

### `GET /api/reliability/status`

Returns `supported` (Event Log readable), `stored_events`, `last_import_at`, `platform`,
`message`.

### `POST /api/reliability/refresh`

Reads the newest System and Application events, deduplicates by log + record number, stores
them and adds explanations. On a non-Windows host returns `200` with `imported: 0` and a
message that the log is unavailable. Returns `imported`, `skipped`, `scanned`, `platform`,
`messages[]`.

### `GET /api/reliability/events`

Query: `severity` (`critical|error|warning|information`), `search` (description, source,
explanation), `start`, `end` (ISO datetime), `limit` (1–500), `offset`.
Returns `items[]`, `total`, `limit`, `offset`, `platform`, `stored_total`, `note`.

```json
{
  "items": [{
    "id": 3, "log_name": "System", "record_number": 14233,
    "event_id": 41, "source": "Microsoft-Windows-Kernel-Power",
    "timestamp": "2026-12-13T04:31:00Z", "severity": "critical",
    "category": "System",
    "description": "The system has rebooted without cleanly shutting down first.",
    "explanation": "Windows lost power or restarted without a clean shutdown (Kernel-Power)..."
  }],
  "total": 1, "limit": 50, "offset": 0,
  "platform": { "...": "..." }, "stored_total": 1, "note": null
}
```

### `GET /api/reliability/events/{id}` — single stored event.

---

## Benchmarks

### `GET /api/benchmarks`

Query: `limit` (1–200), `offset`. Returns `items[]` with `test_name`, `configuration`,
`environment`, `metrics`, `started_at`, `finished_at`, `duration_seconds`, `status`,
`error_message`.

### `POST /api/benchmarks/run`

```json
{ "tests": ["cpu", "memory", "file_io", "api_latency"], "scale": 1, "label": "baseline" }
```

`scale` 1–5. Strings allowed: `cpu`, `memory`, `file_io`, `api_latency`. Returns `201` with an
array of run objects. `409` if another run is active, `422` for invalid input.

### `GET /api/benchmarks/{id}` — one run.

### `GET /api/benchmarks/compare?ids=1,2`

Returns `{"runs": [...]}`. Max 10 IDs. `404` for unknown IDs, `422` for malformed input.

---

## Reports

### `GET /api/reports`

Query: `limit` (1–200), `offset`. Returns `items[]` with `id`, `title`, `format`,
`size_bytes`, `created_at`, `summary`.

### `POST /api/reports/generate`

```json
{ "format": "pdf", "title": "WindowsPulse Diagnostic Report", "hours": 24 }
```

`format`: `pdf` or `json`. `hours`: 1–720. Returns `201` with report metadata.
Contents: system configuration, OS/CPU/memory/disk details, utilization summary, telemetry
overview, anomalies, reliability events, benchmarks, recommendations and limitations.

### `GET /api/reports/{id}` — metadata.

### `GET /api/reports/{id}/download`

Returns the file (`application/pdf` or `application/json`) with a download filename. The path
is resolved and checked against the configured report directory. `404` if missing.

---

## Settings

### `GET /api/settings`

```json
{
  "sampling_interval_seconds": 2.0,
  "retention_hours": 72,
  "thresholds": {
    "cpu_high_percent": 85.0,
    "cpu_sustained_samples": 5.0,
    "cpu_spike_delta": 40.0,
    "memory_high_percent": 90.0,
    "low_memory_mb": 1024.0,
    "low_disk_percent": 10.0,
    "network_change_ratio": 5.0,
    "anomaly_cooldown_minutes": 10.0
  },
  "platform": { "...": "..." }
}
```

### `PUT /api/settings`

All fields optional: `sampling_interval_seconds` (0.5–60), `retention_hours` (1–8760),
`thresholds` (known keys only, non-negative). Unknown keys or out-of-range values return
`422`. The monitor reads the new interval on its next loop.

---

## Error example

```json
{
  "detail": [
    {
      "loc": ["query", "hours"],
      "msg": "Input should be greater than or equal to 1",
      "type": "greater_than_equal"
    }
  ]
}
```
