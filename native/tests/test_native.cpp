// Unit tests for the optional native module. No external test framework is
// used so the module builds on a clean Windows machine with only CMake and a
// C++20 compiler. Portable tests run everywhere; Windows API checks run only
// when compiled for Windows.
#include "windowspulse/handle.hpp"
#include "windowspulse/sysinfo.hpp"

#include <cmath>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>

namespace {

int failures = 0;
int checks = 0;

void expect(bool condition, const std::string& name) {
    ++checks;
    if (!condition) {
        ++failures;
        std::cerr << "FAIL: " << name << "\n";
    }
}

struct FakeTraits {
    using handle_type = int;
    static inline int closed_count = 0;
    static int invalid() noexcept { return -1; }
    static void close(int) noexcept { ++closed_count; }
};

void test_cpu_usage() {
    using windowspulse::CpuTimes;
    using windowspulse::cpu_usage_percent;

    CpuTimes before{};
    CpuTimes after{};
    before.idle = 100;
    before.kernel = 200;
    before.user = 100;
    after.idle = 150;   // +50 idle
    after.kernel = 300; // +100 kernel
    after.user = 200;   // +100 user -> total 200, busy 150 -> 75%
    const auto value = cpu_usage_percent(before, after);
    expect(value.has_value(), "cpu 75 percent is computed");
    if (value) {
        expect(std::fabs(*value - 75.0) < 1e-9, "cpu 75 percent value");
    }

    // Fully idle machine: kernel delta equals idle delta, user delta is 0.
    CpuTimes idle_after = before;
    idle_after.idle = 150;
    idle_after.kernel = 250;
    idle_after.user = 100;
    const auto idle_value = cpu_usage_percent(before, idle_after);
    expect(idle_value.has_value() && std::fabs(*idle_value) < 1e-9, "fully idle machine is 0 percent");

    // Fully busy machine: idle does not move.
    CpuTimes busy_after = before;
    busy_after.kernel = 300;
    busy_after.user = 200;
    const auto busy_value = cpu_usage_percent(before, busy_after);
    expect(busy_value.has_value() && std::fabs(*busy_value - 100.0) < 1e-9, "fully busy machine is 100 percent");

    // No elapsed time.
    const auto zero = cpu_usage_percent(before, before);
    expect(!zero.has_value(), "zero delta yields no value");

    // Counter reset (boot or wrap) must not produce a negative or huge value.
    CpuTimes reset = before;
    reset.idle = 1;
    reset.kernel = 2;
    reset.user = 1;
    expect(!cpu_usage_percent(before, reset).has_value(), "counter reset yields no value");

    // Impossible idle > total is rejected instead of clamped.
    CpuTimes weird = before;
    weird.idle = 500;
    weird.kernel = 210;
    weird.user = 100;
    expect(!cpu_usage_percent(before, weird).has_value(), "idle greater than total is rejected");
}

void test_raii_handle() {
    using windowspulse::unique_resource;
    FakeTraits::closed_count = 0;

    {
        unique_resource<FakeTraits> empty;
        expect(!empty, "default handle is empty");
    }
    expect(FakeTraits::closed_count == 0, "empty handle does not close");

    {
        unique_resource<FakeTraits> handle(7);
        expect(static_cast<bool>(handle) && handle.get() == 7, "handle stores its value");
        unique_resource<FakeTraits> moved(std::move(handle));
        expect(!handle && moved.get() == 7, "move transfers ownership");
        unique_resource<FakeTraits> assigned;
        assigned = std::move(moved);
        expect(!moved && assigned.get() == 7, "move assignment transfers ownership");
        const int released = assigned.release();
        expect(released == 7 && !assigned, "release returns the handle without closing");
        assigned.reset(released);
        assigned.reset(9); // closes 7, keeps 9
        expect(FakeTraits::closed_count == 1, "reset closes the previous handle once");
    }
    expect(FakeTraits::closed_count == 2, "destructor closes the last handle once");
}

void test_snapshot() {
    const windowspulse::SystemSnapshot snapshot = windowspulse::collect_system_snapshot();
#if defined(_WIN32)
    expect(snapshot.supported, "snapshot is supported on Windows");
    expect(snapshot.os_name.find("Windows") != std::string::npos, "registry OS name contains Windows");
    expect(!snapshot.build.empty(), "registry build number is present");
    expect(!snapshot.cpu_model.empty(), "registry CPU model is present");
    expect(snapshot.logical_cpus >= 1, "logical CPU count is positive");
    expect(snapshot.total_memory_bytes > 0, "total memory is positive");
    expect(snapshot.available_memory_bytes > 0, "available memory is positive");
    expect(snapshot.available_memory_bytes <= snapshot.total_memory_bytes, "available <= total memory");
    expect(snapshot.process_count > 0, "process enumeration finds at least one process");
    expect(snapshot.cpu_times.kernel > 0, "GetSystemTimes returns kernel time");
#else
    expect(!snapshot.supported, "snapshot reports unsupported on non-Windows");
    expect(!snapshot.reason.empty(), "unsupported snapshot explains why");
    expect(snapshot.os_name.empty() && snapshot.logical_cpus == 0, "unsupported snapshot invents no values");
#endif
}

}  // namespace

int main() {
    test_cpu_usage();
    test_raii_handle();
    test_snapshot();
    std::cout << (checks - failures) << "/" << checks << " native checks passed\n";
    return failures == 0 ? 0 : 1;
}
