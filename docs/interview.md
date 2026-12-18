# Technical interview preparation

This guide has two parts:

1. A concise technical explanation of every WindowsPulse module.
2. Twenty-five questions and answers across the topics listed in the project brief.

Answers describe this project, what was actually measured, and where the limits are. Do not
claim Windows verification that did not happen.

---

## Part 1 — How each module works

### Project shape

FastAPI serves a typed REST API. A daemon thread samples the host through psutil and writes
validated rows to SQLite. A Next.js App Router dashboard polls the API through a same-origin
proxy. The database layer is SQLAlchemy, so a different engine is a configuration change.
Tests are Pytest for the backend and Vitest/Testing Library for frontend states, with a
Playwright smoke spec.

### A. System information

`collectors/system_info.py` reads OS and CPU identity, memory, mounted disks, interfaces and
boot time. On Windows it reads `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion` for the
product name, display version, build and UBR, and the processor key for the CPU model. Every
registry read is wrapped so a missing key adds a warning instead of failing the response.
Disks come from `psutil.disk_partitions` then `disk_usage`; access failures are attached to
that volume. Network interfaces omit MAC addresses on purpose. `feature_support()` reports
whether Windows-only features exist, and the UI renders a banner when they do not.

### B. Real-time monitoring

`collectors/metrics.py` keeps one warm psutil probe per process. CPU uses
`cpu_percent(interval=None)`, which compares against the previous call and never blocks.
Disk and network rates are computed from cumulative counter deltas divided by monotonic
elapsed time. The collector marks a rate missing when there is no previous reading, when a
counter resets, or when the platform does not expose the counter. Percentages are clamped and
NaN is rejected. A sample with no valid core metric is labelled `failed`; partial samples are
labelled `partial` and carry the missing field names.

### C. Process analyzer

The process collector enumerates processes and builds each row defensively: name, status,
thread count, RSS, memory share, start time, username and executable. CPU share is computed
from `cpu_times` deltas over wall time and logical CPU count, so it is stable between samples
and does not sleep. Access-denied fields are left null and the row is flagged
`access_denied`. A cache of previous CPU times is pruned to live PIDs. The API filters,
sorts and paginates. Critical Windows process names are marked, and there is no termination
endpoint or button anywhere in the product.

### D. Telemetry collection engine

`services/telemetry_service.py` validates before insert: percentages must be within 0–100,
counters non-negative, timestamps become UTC, and duplicates are rejected by a unique
timestamp plus a pre-check. `SystemMetric` and `ProcessSnapshot` have indexes on timestamp.
History queries filter by time, count separately, then page. Long ranges use ID-modulo
downsampling to keep payloads bounded. Cleanup deletes rows older than the configured
retention. The monitor owns its sessions; a database failure is logged, reflected in health,
and does not terminate the API.

### E. Anomaly detection

`analyzers/anomaly_rules.py` is pure: samples and thresholds in, candidate findings out.
Sustained rules need at least five samples and average a window. Spike rules compare the
newest value to the mean of the preceding window. Absolute rules check the newest sample for
available memory and disk free space. Network and disk changes require both a ratio and an
absolute floor, so idle-host noise does not fire. Severity is graded. Each finding carries a
plain explanation, the observed and threshold values, sample count and a concrete diagnostic
step. Persistence applies a per-rule cooldown so a persistent condition is not duplicated
every two seconds. Thresholds live in the settings table.

No ML: there is no model, no training data, no evaluation. The code and UI say so explicitly.

### F. Reliability analyzer

`collectors/windows_events.py` uses pywin32's modern `EvtQuery` API against the System and
Application channels in reverse order. It renders XML, parses event ID, provider, level,
timestamp, record ID and message, maps levels to severities and attaches factual explanations
for common reliability IDs. Unknown IDs get a generic explanation that names the source.
Import deduplicates by log and record number. On a non-Windows host the collector returns
`supported: false` with a reason, and the API stores nothing. No event is invented.

### G. Benchmarking

`services/benchmark_service.py` has four bounded tests: a SHA-256 chain (CPU), 4 MB block
allocation and touch (memory), a 16 MB temp-file write with fsync and read-back (file I/O),
and 20 in-process `/api/health` requests (API latency). Each stores configuration,
environment snapshot, metrics, timing and status. A lock rejects overlapping runs. Temp files
are removed in `finally`. The page compares stored runs side by side and warns that results
are only comparable on the same machine and power plan.

### H. Dashboard

Ten client-rendered routes use a shared polling hook that aborts in-flight requests, pauses
when the tab is hidden and keeps previous data during refresh. Charts use Recharts with
explicit empty states. Loading skeletons, error panels with retry, and connection status are
shared components. Dark and light themes are CSS variables, persisted and applied before
paint. All values come from the API; the only static text is labels and explanatory copy.

### I. Diagnostic reports

`services/report_service.py` builds one dictionary from real sources: a live system snapshot,
telemetry statistics and up to 2,000 points in the window, anomalies, reliability events,
benchmark runs, generated recommendations and stated limitations. JSON is written directly.
PDF is rendered with ReportLab platypus using tables and wrapped paragraphs. Files are written
to a configured directory, metadata is stored in `diagnostic_reports`, and download resolves
the path and verifies it is inside that directory.

---

## Part 2 — 25 questions and answers

### Windows operating systems

**1. Walk through what happens when a Windows process starts.**

User mode calls `CreateProcess`, which enters the kernel. The kernel opens the image, creates
a process object, an address space, a primary token (normally inherited from the parent), and
a primary thread, then maps `ntdll.dll` and the image. The first user-mode thread starts in
`LdrInitializeThunk`, the loader resolves imports, initialises TLS and runs DLL
initialisers. The entry point runs after that. WindowsPulse observes the result through
psutil, which itself gets process data from native APIs. It does not hook creation.

**2. What is the Windows registry and how does WindowsPulse use it?**

The registry is a hierarchical configuration database of hives (SYSTEM, SOFTWARE, SAM, user
hives) exposed through `HKLM` and `HKLM\...\CurrentVersion`. WindowsPulse reads only version
and CPU identity values under `CurrentVersion` and
`HARDWARE\DESCRIPTION\System\CentralProcessor\0`. It never writes to the registry. Reads use
`winreg` inside try/except, and a blocked key becomes a warning rather than a failure.

**3. User mode vs kernel mode — why does monitoring usually need no administrator rights?**

Windows enforces access through tokens, integrity levels and object ACLs. Most performance
counters, process basic information and disk usage are readable by a normal user. Some things
are not: protected processes (PPL), other users' process memory, and some Event Log channels.
Instead of requesting elevation, WindowsPulse reports partial rows and explicit access-denied
states. That is a deliberate least-privilege design.

**4. How does the Windows Event Log work, and how is it read here?**

Windows writes structured events to channels stored in `.evtx` files under
`%SystemRoot%\System32\winevt\Logs`. Each event has a provider, event ID, level, timestamp,
record number and provider-defined data. Modern APIs are `EvtQuery`, `EvtNext` and
`EvtRender`; the old `OpenEventLog`/`ReadEventLog` API is older and less flexible.
WindowsPulse uses `EvtQuery` in reverse direction on System and Application, renders each
event to XML and parses the XML rather than relying on message DLL formatting. That avoids
missing message resources and keeps the data portable.

**5. Why can a process field be access denied even for an administrator?**

Administrator is not a superuser in the Unix sense. Protected Process Light, kernel-mode
signing requirements, session isolation, and per-object ACLs can all deny access to an
elevated token. WindowsPulse handles this by returning partial data, keeping the PID and name
where possible and setting `access_denied`, rather than hiding the process or crashing the
list.

### CPU scheduling

**6. How does Windows schedule threads?**

Windows uses a priority-based preemptive scheduler. Threads have a priority class and a
relative priority, mapping to 32 priority levels (0–31); real-time levels are 16–31. Each
processor has ready queues; the scheduler picks the highest-priority ready thread and runs it
for a quantum. It applies priority boosts (for example after I/O completion or foreground
window changes) and decays them. It also supports processor affinity, ideal processor
selection and core parking. Long-running CPU threads can be preempted at quantum boundaries.

**7. Why can per-process CPU exceed 100%, and how does WindowsPulse report it?**

On a multi-core machine, a process using four full cores consumes 400% of one core. Task
Manager normalises against total capacity, so it shows 100% overall. WindowsPulse computes
process CPU as CPU-time delta divided by wall time and logical CPU count, giving a
capacity-normalised percentage, and clamps to 100 × logical CPUs. The dashboard treats 100% of
the machine as the normal scale. A future per-core view would need core-level counters.

**8. How do you measure CPU utilization correctly?**

Sample cumulative CPU time (idle + kernel + user) or ask the OS for a delta since the last
call, and divide by elapsed wall time and processor count. Never infer usage from clock speed
or temperature. The sampling interval sets the resolution: a 2-second sample cannot show a
200 ms spike. WindowsPulse uses `cpu_percent(interval=None)`, which the first call primes, and
process CPU-time deltas so it never blocks the monitor thread.

### Memory management

**9. Explain virtual memory, the working set, commit charge and paging on Windows.**

Each process has a private virtual address space. Pages are backed by RAM or by the page file.
The working set is the set of pages currently resident in physical RAM. Commit charge is
backed virtual memory (RAM plus page file); the commit limit is a system-wide budget.
When free physical pages run low, the memory manager trims working sets and pages out cold
data. A hard page fault requires disk I/O and is far slower than a soft fault. Low *available*
memory is more meaningful than low *free* memory because Windows uses free RAM for cache.

**10. What does psutil's memory percentage represent on Windows, and what are its limits?**

psutil uses the platform's memory status (on Windows, the equivalent of
`GlobalMemoryStatusEx`) to obtain total and available physical memory. `percent` is the used
fraction of physical memory. "Available" includes standby/cached pages that can be reused, so
it is a better pressure signal than "free". It does not show commit charge or paging rate, so
WindowsPulse cannot distinguish cache pressure from a commit-limit problem. That limitation
is documented.

**11. How does WindowsPulse detect memory pressure, and why is that not the whole story?**

It averages memory utilization over at least five samples and separately checks available
memory below a threshold, with critical severity below half the threshold. It also lists the
largest memory processes for diagnosis. It does not read hard-fault rates, commit charge,
standby list composition or per-process private bytes, so a memory problem caused by paging
with moderate utilization could be missed.

### Processes and threads

**12. Process vs thread: what is shared and what is private?**

A process owns an address space, handle table, token, job membership and loaded images. A
thread owns a stack, register state, TLS and scheduling state. Threads in one process share
the address space and handles, which makes communication cheap but a crash in one thread can
take down the process. WindowsPulse's monitor and FastAPI share a process, so the collector is
a daemon thread; it must not raise uncaught exceptions, and it uses its own database sessions.

**13. How would you enumerate processes on Windows, and what are the trade-offs?**

Options: Toolhelp32 (`CreateToolhelp32Snapshot`/`Process32Next`), native
`NtQuerySystemInformation` with `SystemProcessInformation`, WMI (`Win32_Process`), the
Performance Data Helper (PDH), or a library such as psutil that wraps some of these.
Toolhelp is simple but gives limited metrics. `NtQuerySystemInformation` is fast and rich but
undocumented in parts. WMI is convenient and remote-capable but heavier. PDH exposes counters
but needs setup and can have localization quirks. WindowsPulse uses psutil because it
centralises cross-platform quirks; a native C++ collector could later use
`NtQuerySystemInformation` plus PDH for lower overhead.

### System APIs

**14. How does psutil obtain these values on Windows, and why use it?**

psutil delegates to platform-specific implementations: Windows APIs such as
`GlobalMemoryStatusEx`, `GetDiskFreeSpaceEx`, `GetSystemTimes`, `GetProcessMemoryInfo`,
performance counters and network interface APIs. The exact call depends on the metric and
psutil version. Using it gives one tested interface across Windows, Linux and macOS, with
predictable fallbacks. The trade-off is abstraction overhead and less access to Windows-only
detail such as ETW events, commit charge and per-core idle distribution.

**15. Why use pywin32 for the Event Log instead of parsing .evtx files directly?**

`.evtx` is a binary format with per-channel files that Windows keeps open and rotates.
Reading it offline requires a parser and careful handling of locks and partial writes. The
supported API applies channel ACLs, handles concurrent writes and returns rendered XML.
pywin32 exposes `EvtQuery`/`EvtNext`/`EvtRender` cleanly. The cost is a dependency that only
installs on Windows, which is why it is conditioned on `sys_platform == "win32"`.

### Telemetry

**16. Design a telemetry pipeline with retention, validation and duplicate protection.**

Write one validated row per interval with a UTC timestamp; enforce a unique timestamp and check
before insert. Index the time column for range queries. Keep collection off the request path.
Apply a retention window with periodic deletes. Count separately for pagination and downsample
long ranges. Store a collection status and the names of missing metrics. Log failures with
context and expose the monitor's last error through health. WindowsPulse implements each of
these; anomaly rows and reports are intentionally not removed by metric retention.

**17. How do you compute rates from monotonic counters safely?**

Read cumulative counters and a monotonic clock together. On the next read, subtract the
previous counter and divide by elapsed seconds. Guard against negative deltas (counter reset),
zero/very small elapsed time, and first samples. Mark the value unavailable rather than
clamping to zero, because zero is a real measurement. WindowsPulse also treats gaps larger
than 300 seconds as unavailable, so a suspended laptop does not produce a meaningless spike.

### Debugging

**18. A user reports that the machine is slow. How do you investigate?**

Start broad, then narrow: Task Manager or Resource Monitor for CPU, memory, disk and network;
Resource Monitor for per-process disk and network; Process Explorer for handles, threads and
token; Performance Monitor for counters such as disk queue length and hard faults; Event Viewer
and Reliability Monitor for crashes and service failures; Windows Performance Recorder and
Windows Performance Analyzer for deep traces (CPU sampling, disk I/O, waits). Check whether
the pattern is time-based (scheduled task, update, backup), process-based or hardware-based.
WindowsPulse gives the first triage layer: trend charts, top processes, rule findings and
reliability events. It deliberately does not replace WPR/WPA.

**19. How would you debug a monitoring thread that stopped collecting?**

Check `/api/health`: it exposes `running`, `last_sample_at`, `consecutive_errors` and
`last_error`. Read structured JSON logs for `monitor_cycle_failed` or
`monitor_database_failed`. Confirm the database is writable and not locked; SQLite WAL plus a
busy timeout reduces lock errors. Check disk space, because a full disk breaks writes. Verify
the thread was started (lifespan, enabled flag) and not killed by a process-level failure.
Reproduce with a direct call to `collect_once()`. Do not silently swallow the exception, and do
not busy-restart in a tight loop.

### Performance profiling

**20. How would you profile the Python backend before optimising it?**

Measure first: request durations are already logged with a request ID; use those to find slow
endpoints. Use `cProfile`/`pstats` for a CPU profile of a specific call, and `py-spy` to sample
a running process without code changes. Check SQLAlchemy query counts and whether an index is
used. Check payload size and serialization time. For this project the likely costs are live
process enumeration, PDF rendering and long-range queries; downsampling and payload caps
address the last two. Never claim a speed-up without a before/after measurement on the same
machine.

### Python

**21. What is the GIL, and why is the monitor a thread rather than a process?**

CPython's global interpreter lock allows only one thread to execute Python bytecode at a time,
though I/O and many C calls release it. psutil calls release the GIL for much of their work,
and the monitor spends most of its time sleeping, so a thread is adequate and simpler than
inter-process coordination. CPU-bound work, such as report rendering at scale, would benefit
from a process pool or a separate service. FastAPI runs synchronous endpoints in a worker
threadpool, so a blocking psutil call does not block the event loop itself.

### C++

**22. How would you implement the collector in C++ with ETW, and why might you?**

Start a real-time ETW session with a provider such as the kernel provider
(`Microsoft-Windows-Kernel-Process`) and system provider, consume events through
`OpenTrace`/`ProcessTrace` callbacks, or use the newer TraceLogging/`TraceEvent` helpers. This
gives kernel-level process, thread, disk and network events with far lower overhead and better
fidelity than polling. You would pay for it in complexity: buffer sizing, lost-event handling,
provider GUIDs, session privileges and a much larger testing surface. A pragmatic design keeps
the Python API and analysis, and moves only the high-frequency capture into a small C++
service that feeds the same SQLite schema. WindowsPulse does not implement this; it is a
credible next step, not a claim.

### REST APIs

**23. Defend the REST design of WindowsPulse.**

Resources are nouns (`/system/metrics`, `/processes`, `/anomalies`). Reads are GET and safe;
state changes are POST or PUT. Validation is declarative through Pydantic, producing 422 with
field locations. Missing records produce 404, conflicts produce 409, unavailable storage
produces 503. Pagination is explicit with caps so a client cannot request an unbounded payload.
Every response is JSON with UTC ISO timestamps, and `null` means unavailable. OpenAPI is
generated at `/docs`. There is no authentication because the service is local-only; exposing it
would require auth, TLS and rate limiting, which are not implemented.

### Database design

**24. Explain the schema and index decisions, and the move to PostgreSQL.**

Seven tables separate raw telemetry (`system_metrics`), process snapshots, findings,
reliability events, benchmark runs, settings and report metadata. Metrics have a unique
timestamp and a descending time index because every read is a time range. Process snapshots
index `(pid, timestamp)`. Anomalies index type and time for cooldown lookups. Reliability
events have a unique `(log_name, record_number)` to make imports idempotent. Benchmarks and
reports index their creation times. SQLite runs WAL with a busy timeout for a local
single-writer workload. All timestamps go through a UTC type decorator. PostgreSQL is a URL
change because the ORM uses portable column types and no SQLite-specific SQL. Before schema
evolution, add Alembic.

### Testing

**25. What is your test strategy, and what is not covered?**

Unit tests for pure anomaly rules and sample validation. Adapter tests with mocked psutil
errors for access-denied and vanished processes. Integration tests against the real FastAPI
app and a temporary SQLite database for every endpoint, including database-failure 503,
duplicate samples, retention, report bytes, benchmark storage and settings validation. Frontend
tests cover loading, error, retry and empty states plus hook behaviour. Known gaps: no Windows
execution, no PostgreSQL test, no concurrent load test, no PDF text assertions, and the
Playwright spec was not run in the development environment. The README and testing doc state
these gaps rather than hiding them.

---

## Demo script (5 minutes)

1. Overview: point out hostname-free summary, real charts, monitor status, top processes.
2. Performance: pause/resume, note the two-second cadence and missing-metric behaviour.
3. Processes: sort by CPU, search, open a protected process, show the read-only banner.
4. Telemetry: change to 24 hours, show downsampling and retention meaning.
5. Anomalies: run detection, open a finding, show explanation and recommendation, then edit a
   threshold in Settings.
6. Reliability: explain the unsupported-host banner (or import events on Windows).
7. Benchmarks: run one test and compare two runs.
8. Reports: generate a PDF, download and show the sections.
9. Close with limits: no ML, no termination, Windows paths need first-run verification.

## Honest talking points

- "The code separates collectors, analysis and transport, so the expensive/OS-specific part is
  testable and replaceable."
- "I avoid fabricated data. On Linux, Windows-only features are visibly unsupported and the
  reports and docs repeat that."
- "Rule-based detection is the right first version: explainable, tunable, cheap. ML would need
  a labelled baseline and an evaluation method before it earned a place."
- "The biggest gap is Windows verification. The next step is a Windows CI runner plus a real
  Event Log integration test."
