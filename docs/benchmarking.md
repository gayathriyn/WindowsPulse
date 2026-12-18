# Benchmarking

## Purpose

The benchmark module exists to demonstrate repeatable measurement and honest reporting. It
does **not** produce a single "score", does not compare against other machines, and does not
claim that any change is faster without a stored before/after run.

## Running

Dashboard: **Benchmarking → select tests → choose scale → Run selected benchmarks**.

API:

```http
POST /api/benchmarks/run
Content-Type: application/json

{ "tests": ["cpu", "memory", "file_io", "api_latency"], "scale": 1, "label": "baseline" }
```

Only one benchmark run may execute at a time per process. A second request receives HTTP 409.

## Tests

### CPU workload (`cpu`)

- Work: `250,000 × scale` iterations of `SHA-256(previous digest)`.
- Metrics: iterations, `sha256_chain_ops_per_second`, duration, final digest prefix, host CPU
  and memory percent at completion.
- Why a hash chain: deterministic, dependency-free, CPU-bound, and not optimised away.
- Not measured: multi-thread scaling. The loop is single-threaded. A multi-core CPU will not
  show its full throughput.

### Memory allocation (`memory`)

- Work: allocates `32 × scale` blocks of 4 MB (128 MB at scale 1), writes one byte per 4096
  bytes, then computes a CRC32 over every byte of every block.
- Metrics: allocated MB, write and read MB/s, allocation and read seconds, checksum.
- Why: measures allocation and memory-touch throughput without swap pressure at default scale.
  It is not a CPU cache-bandwidth benchmark.
- Phase 2 correction: the read phase used to touch only two bytes per 4 MB block, so the
  reported read rate was not a real read rate. It now reads the whole allocation in C via
  `zlib.crc32`.

### File I/O (`file_io`)

- Work: writes `16 MB × scale` with `os.urandom` in 1 MB chunks, calls `fsync`, closes, then
  reads the file back.
- Metrics: size, write/read MB/s, durations, `fsync_used`, temp directory.
- The file is created with `tempfile.NamedTemporaryFile` and deleted in a `finally` block.
  No user document is touched.
- Results depend on the filesystem, free space, cache state and storage device. A second run
  often reads faster because of the OS cache; this is expected.

### API latency (`api_latency`)

- Work: 20 calls to `GET /api/health` through the in-process FastAPI test client.
- Metrics: median, p95, min, max in milliseconds, status codes, a note that network is
  excluded.
- This measures application and validation overhead, not HTTP network latency through the
  browser proxy.

## Recorded fields

Each `benchmark_runs` row stores:

- test name,
- configuration (`scale`, `label`),
- environment (OS, version, build, architecture, hostname, CPU model, logical/physical CPUs,
  total memory, Python version, psutil version, Windows flag),
- metrics JSON,
- start and finish timestamps, duration, status and error message.

The environment snapshot is what makes comparison defensible. Two runs from different hosts
are not comparable and the UI warns about this.

## Interpretation rules

1. Compare only runs from the same machine, same power plan, similar background load.
2. Use scale 1 first. Higher scales increase runtime and heat.
3. Run at least three times and compare medians, not one result.
4. Do not convert results into a single number.
5. Expect variance from CPU boost clocks and thermal throttling.
6. Do not use these numbers to claim a code change improved performance unless a controlled
   before/after run on the same machine is stored in the comparison view.

## Measured result from the development environment (Phase 2)

One run through the live API on 2026-12-16, Linux x86_64 VM (2 logical CPUs, 4 GB RAM,
Python 3.12.3, psutil 6.1.1), scale 1, label `phase2-review`:

| Test | Duration | Result |
| --- | --- | --- |
| CPU | 0.2425 s | 1,041,590.8 SHA-256 chain ops/s (250,000 iterations) |
| Memory | 0.1971 s | write 907.6 MB/s, full-pass read 3,149.4 MB/s (128 MB) |
| File I/O | 0.0763 s | write 233.9 MB/s, read 5,048.3 MB/s (16 MB + fsync, page cache) |
| API latency | 0.2635 s | median 10.31 ms, p95 16.63 ms, min 5.59 ms, max 21.50 ms, 20/20 HTTP 200 |

An earlier run on the same VM produced ~2.48 M CPU ops/s and ~8.5 M "MB/s" for the memory
read before the read-phase fix. The variation shows why single runs are not a performance
claim. Compare only runs from the same machine and conditions.

### Windows Performance Toolkit comparison

For before/after investigations deeper than these bounded benchmarks, use WPR/WPA as
described in [windows-performance-toolkit.md](windows-performance-toolkit.md): run the
WindowsPulse benchmark with labels `before` and `after`, capture the same WPR profiles for
the same workload, analyse in WPA and record the evidence. **No WPT trace has been captured
or analysed in this repository's development environment.**

## Safety

- Bounded workloads; default total runtime is a few seconds.
- No registry writes, no network calls, no user-file access, no process termination.
- Temporary file cleanup is in a `finally` block.
- A lock prevents overlapping runs.
