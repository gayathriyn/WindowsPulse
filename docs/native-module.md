# Optional native C++ module

## Assessment: is a native module worth adding?

The Python backend already covers every user-facing requirement through `psutil`,
`winreg` and `pywin32`. A large native rewrite would duplicate that work, add build and
packaging complexity and create a second source of truth. A native module is therefore
**not** part of the runtime path.

A small, independent native helper does add limited engineering value:

1. **Cross-check of key figures** — it reads memory, logical CPU count, OS/CPU identity,
   process count and CPU time directly from Win32 APIs (`GlobalMemoryStatusEx`,
   `GetNativeSystemInfo`, registry, Toolhelp32, `GetSystemTimes`), so discrepancies with
   psutil can be investigated without extra tools.
2. **A base for ETW work** — CPU time measurement from `GetSystemTimes` is the same style of
   cumulative counter logic used by WindowsPulse rates, and is a stepping stone for an
   optional ETW-based collector later.
3. **Demonstrates safe Windows API practice** — RAII handle ownership, error-checked calls,
   no leaked snapshots or registry keys.

It deliberately does **not** include a kernel driver, does not inject into processes, does not
terminate processes and is not linked into the Python service. The scope is one helper library
and one CLI executable.

## Layout

```
native/
├── CMakeLists.txt              C++20, warnings, CTest
├── include/windowspulse/
│   ├── handle.hpp              generic RAII unique_resource + Windows handle/registry traits
│   └── sysinfo.hpp             CpuTimes, cpu_usage_percent, SystemSnapshot, collector API
├── src/
│   ├── sysinfo.cpp             Win32 implementation + honest non-Windows stub
│   └── main.cpp                CLI: prints one JSON snapshot
└── tests/
    └── test_native.cpp         self-contained test runner (no external framework)
```

## Design

- **RAII**: `unique_resource<Traits>` owns a handle, closes it in the destructor, supports
  move-only semantics, `release()` and `reset()`. `WinHandleTraits` closes with `CloseHandle`;
  `RegistryKeyTraits` closes with `RegCloseKey`. The Toolhelp snapshot is wrapped in
  `unique_win_handle`; registry keys in `unique_registry_key`. All six registry reads use a
  local RAII key, so an early return cannot leak a key.
- **Error handling**: every Win32 call is checked. A missing registry value returns
  `std::nullopt`; missing memory or process data stays zero/empty rather than being
  calculated. The CLI reports `supported: false` and a reason on non-Windows.
- **Correct CPU math**: `GetSystemTimes` reports kernel time that already includes idle
  time, so `total = kernel_delta + user_delta` and `busy = total - idle_delta`. Counter
  resets (negative deltas, `idle > total`, zero elapsed time) return `std::nullopt` instead
  of a negative or huge percentage.
- **Safe API usage**: `GetNativeSystemInfo` for CPU count, `GlobalMemoryStatusEx` with
  `dwLength` set, `CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)` with `PROCESSENTRY32W`
  `dwSize` set, registry reads request `KEY_READ` only. No writes, no elevation, no process
  handles.
- **JSON output** escapes strings; `--cpu-ms` is bounded to 0–10000 ms.

## Building and testing

Windows (Visual Studio Build Tools, CMake 3.20+):

```powershell
cd native
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
.\build\Release\windowspulse_native.exe --cpu-ms 250
```

Linux/macOS (portable logic only; Win32 branch is compiled out):

```bash
cd native
cmake -S . -B build && cmake --build build && ctest --test-dir build --output-on-failure
# or without CMake:
g++ -std=c++20 -Wall -Wextra -Wpedantic -Iinclude src/sysinfo.cpp tests/test_native.cpp -o native_tests
./native_tests
```

Example output on Windows (fields filled from the live host):

```json
{
  "supported": true,
  "reason": null,
  "os_name": "Windows 11 Pro",
  "display_version": "24H2",
  "build": "26100.2033",
  "cpu_model": "AMD Ryzen 7 5800X 8-Core Processor",
  "logical_cpus": 16,
  "total_memory_bytes": 34359738368,
  "available_memory_bytes": 18874368000,
  "process_count": 241,
  "cpu_usage_percent": 4.17
}
```

The values above are an example of the shape only; they were **not** produced on a Windows
machine in this environment.

## Test coverage and status

`tests/test_native.cpp` runs three groups (18 checks):

| Group | Runs on | Checks |
| --- | --- | --- |
| `test_cpu_usage` | all platforms | 75% example, 0% idle, 100% busy, zero delta, counter reset, impossible idle > total |
| `test_raii_handle` | all platforms | empty handle, ownership move, move assignment, `release()`, `reset()` closes exactly once, destructor closes exactly once |
| `test_snapshot` | Windows: real registry/memory/process/CPU assertions; non-Windows: `supported=false`, a reason, and no invented values |

**Executed locally (Linux, g++ 13, `-std=c++20 -Wall -Wextra -Wpedantic`)**: compiled with no
warnings; **18/18 checks passed**; CLI returned exit 0 with `supported: false` and the honest
reason string.

**Not executed**: CMake configure/build (CMake is not installed in this environment; the
CMakeLists.txt was reviewed but not run) and the Win32 branch (no Windows compiler or host).
The GitHub Actions `native` job builds with CMake and runs CTest on both `ubuntu-latest` and
`windows-latest`; it has not been executed on GitHub yet.

## Limits

- Reads only the current machine, one snapshot per call.
- No physical core count, GPU, per-process or per-core data.
- Registry values match the ProductName/DisplayVersion behaviour described in
  [windows-validation.md](windows-validation.md).
- Not used by the dashboard or API; removing `native/` does not affect WindowsPulse.
