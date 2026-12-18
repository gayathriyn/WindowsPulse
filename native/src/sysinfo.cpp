#include "windowspulse/sysinfo.hpp"

#include <algorithm>
#include <limits>

#if defined(_WIN32)
#include "windowspulse/handle.hpp"

#include <tlhelp32.h>
#include <vector>
#endif

namespace windowspulse {

std::optional<double> cpu_usage_percent(const CpuTimes& previous, const CpuTimes& current) noexcept {
    // Counters are cumulative and must never decrease; a decrease means a reset.
    if (current.idle < previous.idle || current.kernel < previous.kernel || current.user < previous.user) {
        return std::nullopt;
    }
    const std::uint64_t idle_delta = current.idle - previous.idle;
    const std::uint64_t kernel_delta = current.kernel - previous.kernel;
    const std::uint64_t user_delta = current.user - previous.user;
    // GetSystemTimes: kernel time includes idle time, so total = kernel + user.
    const std::uint64_t total = kernel_delta + user_delta;
    if (total == 0 || idle_delta > total) {
        return std::nullopt;
    }
    const std::uint64_t busy = total - idle_delta;
    const double percent = static_cast<double>(busy) / static_cast<double>(total) * 100.0;
    return std::clamp(percent, 0.0, 100.0);
}

#if defined(_WIN32)
namespace {

std::string wide_to_utf8(const std::wstring& value) {
    if (value.empty()) {
        return {};
    }
    const int size = ::WideCharToMultiByte(CP_UTF8, 0, value.data(), static_cast<int>(value.size()), nullptr, 0,
                                           nullptr, nullptr);
    if (size <= 0) {
        return {};
    }
    std::string result(static_cast<std::size_t>(size), '\0');
    ::WideCharToMultiByte(CP_UTF8, 0, value.data(), static_cast<int>(value.size()), result.data(), size, nullptr,
                          nullptr);
    return result;
}

std::optional<std::wstring> read_registry_string(HKEY root, const wchar_t* subkey, const wchar_t* name) {
    HKEY raw = nullptr;
    if (::RegOpenKeyExW(root, subkey, 0, KEY_READ, &raw) != ERROR_SUCCESS) {
        return std::nullopt;
    }
    unique_registry_key key(raw);
    DWORD type = 0;
    DWORD size = 0;
    if (::RegQueryValueExW(key.get(), name, nullptr, &type, nullptr, &size) != ERROR_SUCCESS || size == 0) {
        return std::nullopt;
    }
    if (type != REG_SZ && type != REG_EXPAND_SZ) {
        return std::nullopt;
    }
    std::wstring value(size / sizeof(wchar_t), L'\0');
    if (::RegQueryValueExW(key.get(), name, nullptr, &type, reinterpret_cast<LPBYTE>(value.data()), &size) !=
        ERROR_SUCCESS) {
        return std::nullopt;
    }
    while (!value.empty() && value.back() == L'\0') {
        value.pop_back();
    }
    return value;
}

std::optional<std::wstring> read_registry_dword_as_string(HKEY root, const wchar_t* subkey, const wchar_t* name) {
    HKEY raw = nullptr;
    if (::RegOpenKeyExW(root, subkey, 0, KEY_READ, &raw) != ERROR_SUCCESS) {
        return std::nullopt;
    }
    unique_registry_key key(raw);
    DWORD type = 0;
    DWORD value = 0;
    DWORD size = sizeof(value);
    if (::RegQueryValueExW(key.get(), name, nullptr, &type, reinterpret_cast<LPBYTE>(&value), &size) != ERROR_SUCCESS) {
        return std::nullopt;
    }
    if (type == REG_DWORD) {
        return std::to_wstring(value);
    }
    if (type == REG_SZ) {
        std::wstring text(256, L'\0');
        DWORD text_size = static_cast<DWORD>(text.size() * sizeof(wchar_t));
        if (::RegQueryValueExW(key.get(), name, nullptr, &type, reinterpret_cast<LPBYTE>(text.data()), &text_size) !=
            ERROR_SUCCESS) {
            return std::nullopt;
        }
        text.resize(text_size / sizeof(wchar_t));
        while (!text.empty() && text.back() == L'\0') {
            text.pop_back();
        }
        return text;
    }
    return std::nullopt;
}

void read_cpu_times(CpuTimes& times) {
    FILETIME idle{};
    FILETIME kernel{};
    FILETIME user{};
    if (::GetSystemTimes(&idle, &kernel, &user) == 0) {
        return;
    }
    auto to_u64 = [](const FILETIME& ft) -> std::uint64_t {
        ULARGE_INTEGER value{};
        value.LowPart = ft.dwLowDateTime;
        value.HighPart = ft.dwHighDateTime;
        return value.QuadPart;
    };
    times.idle = to_u64(idle);
    times.kernel = to_u64(kernel);
    times.user = to_u64(user);
}

std::uint32_t count_processes() {
    unique_win_handle snapshot(::CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0));
    if (!snapshot || snapshot.get() == INVALID_HANDLE_VALUE) {
        return 0;
    }
    PROCESSENTRY32W entry{};
    entry.dwSize = sizeof(entry);
    std::uint32_t count = 0;
    if (::Process32FirstW(snapshot.get(), &entry) != 0) {
        do {
            ++count;
        } while (::Process32NextW(snapshot.get(), &entry) != 0);
    }
    return count;
}

}  // namespace

SystemSnapshot collect_system_snapshot() {
    SystemSnapshot snapshot;
    snapshot.supported = true;

    constexpr wchar_t kCurrentVersion[] = L"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion";
    constexpr wchar_t kCpuKey[] = L"HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0";

    if (auto name = read_registry_string(HKEY_LOCAL_MACHINE, kCurrentVersion, L"ProductName")) {
        snapshot.os_name = wide_to_utf8(*name);
    }
    if (auto version = read_registry_string(HKEY_LOCAL_MACHINE, kCurrentVersion, L"DisplayVersion")) {
        snapshot.display_version = wide_to_utf8(*version);
    }
    const auto build = read_registry_string(HKEY_LOCAL_MACHINE, kCurrentVersion, L"CurrentBuildNumber");
    const auto ubr = read_registry_dword_as_string(HKEY_LOCAL_MACHINE, kCurrentVersion, L"UBR");
    if (build) {
        snapshot.build = wide_to_utf8(*build);
        if (ubr) {
            snapshot.build += "." + wide_to_utf8(*ubr);
        }
    }
    if (auto cpu = read_registry_string(HKEY_LOCAL_MACHINE, kCpuKey, L"ProcessorNameString")) {
        snapshot.cpu_model = wide_to_utf8(*cpu);
        // Trim leading and trailing spaces that some drivers leave in the value.
        const auto first = snapshot.cpu_model.find_first_not_of(" \t");
        const auto last = snapshot.cpu_model.find_last_not_of(" \t");
        snapshot.cpu_model = first == std::string::npos ? std::string{} : snapshot.cpu_model.substr(first, last - first + 1);
    }

    SYSTEM_INFO system_info{};
    ::GetNativeSystemInfo(&system_info);
    snapshot.logical_cpus = system_info.dwNumberOfProcessors;

    MEMORYSTATUSEX memory{};
    memory.dwLength = sizeof(memory);
    if (::GlobalMemoryStatusEx(&memory) != 0) {
        snapshot.total_memory_bytes = memory.ullTotalPhys;
        snapshot.available_memory_bytes = memory.ullAvailPhys;
    }

    snapshot.process_count = count_processes();
    read_cpu_times(snapshot.cpu_times);
    return snapshot;
}

#else  // non-Windows

SystemSnapshot collect_system_snapshot() {
    SystemSnapshot snapshot;
    snapshot.supported = false;
    snapshot.reason = "The native Windows helper uses Win32 APIs only. Build and run it on Windows 10 or 11.";
    return snapshot;
}

#endif

}  // namespace windowspulse
