// windowspulse_native: prints one system snapshot as JSON.
//
// Usage: windowspulse_native [--cpu-ms 250]
// The CPU percentage is measured from two GetSystemTimes readings separated by
// the requested delay. Missing or unsupported fields are null, never invented.
#include "windowspulse/sysinfo.hpp"

#include <chrono>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <thread>

namespace {

std::string json_escape(const std::string& value) {
    std::ostringstream out;
    for (const unsigned char ch : value) {
        switch (ch) {
            case '"': out << "\\\""; break;
            case '\\': out << "\\\\"; break;
            case '\n': out << "\\n"; break;
            case '\r': out << "\\r"; break;
            case '\t': out << "\\t"; break;
            default:
                if (ch < 0x20) {
                    out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<int>(ch) << std::dec;
                } else {
                    out << static_cast<char>(ch);
                }
        }
    }
    return out.str();
}

}  // namespace

int main(int argc, char** argv) {
    int cpu_delay_ms = 250;
    for (int index = 1; index < argc; ++index) {
        const std::string argument = argv[index];
        if (argument == "--help" || argument == "-h") {
            std::cout << "Usage: windowspulse_native [--cpu-ms 250]\n";
            return 0;
        }
        if (argument == "--cpu-ms" && index + 1 < argc) {
            cpu_delay_ms = std::atoi(argv[++index]);
            if (cpu_delay_ms < 0 || cpu_delay_ms > 10000) {
                std::cerr << "--cpu-ms must be between 0 and 10000\n";
                return 2;
            }
        } else {
            std::cerr << "Unknown argument: " << argument << "\n";
            return 2;
        }
    }

    const windowspulse::SystemSnapshot first = windowspulse::collect_system_snapshot();
    std::optional<double> cpu_percent;
    if (first.supported) {
        std::this_thread::sleep_for(std::chrono::milliseconds(cpu_delay_ms));
        const windowspulse::SystemSnapshot second = windowspulse::collect_system_snapshot();
        cpu_percent = windowspulse::cpu_usage_percent(first.cpu_times, second.cpu_times);
    }

    std::cout << "{\n";
    std::cout << "  \"supported\": " << (first.supported ? "true" : "false") << ",\n";
    std::cout << "  \"reason\": ";
    if (first.reason.empty()) std::cout << "null";
    else std::cout << "\"" << json_escape(first.reason) << "\"";
    std::cout << ",\n";
    std::cout << "  \"os_name\": \"" << json_escape(first.os_name) << "\",\n";
    std::cout << "  \"display_version\": \"" << json_escape(first.display_version) << "\",\n";
    std::cout << "  \"build\": \"" << json_escape(first.build) << "\",\n";
    std::cout << "  \"cpu_model\": \"" << json_escape(first.cpu_model) << "\",\n";
    std::cout << "  \"logical_cpus\": " << first.logical_cpus << ",\n";
    std::cout << "  \"total_memory_bytes\": " << first.total_memory_bytes << ",\n";
    std::cout << "  \"available_memory_bytes\": " << first.available_memory_bytes << ",\n";
    std::cout << "  \"process_count\": " << first.process_count << ",\n";
    std::cout << "  \"cpu_usage_percent\": ";
    if (cpu_percent) {
        std::cout << std::fixed << std::setprecision(2) << *cpu_percent;
    } else {
        std::cout << "null";
    }
    std::cout << "\n}\n";
    return 0;
}
