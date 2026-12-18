// Windows system information and CPU time sampling.
//
// This is an optional, standalone helper. It is not part of the Python runtime
// path. It uses raw Win32 APIs (registry, GlobalMemoryStatusEx, Toolhelp32,
// GetSystemTimes) so the values behind the Python/psutil dashboard can be
// cross-checked without third-party libraries.
#pragma once

#include <cstdint>
#include <optional>
#include <string>

namespace windowspulse {

struct CpuTimes {
    std::uint64_t idle = 0;
    std::uint64_t kernel = 0;  // includes idle time, as GetSystemTimes reports it
    std::uint64_t user = 0;
};

// Busy CPU percentage between two cumulative counter readings.
// Returns nullopt when the counters went backwards or no time elapsed.
[[nodiscard]] std::optional<double> cpu_usage_percent(const CpuTimes& previous, const CpuTimes& current) noexcept;

struct SystemSnapshot {
    bool supported = false;
    std::string reason;
    std::string os_name;
    std::string display_version;
    std::string build;
    std::string cpu_model;
    std::uint32_t logical_cpus = 0;
    std::uint64_t total_memory_bytes = 0;
    std::uint64_t available_memory_bytes = 0;
    std::uint32_t process_count = 0;
    CpuTimes cpu_times{};
};

// Reads the host through Win32 APIs. On non-Windows builds returns
// supported = false with a reason; it never invents values.
[[nodiscard]] SystemSnapshot collect_system_snapshot();

}  // namespace windowspulse
