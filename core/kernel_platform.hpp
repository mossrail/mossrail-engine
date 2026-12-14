#pragma once
// Compile-target facts are usable without libc or a device driver.
namespace pixel::kernel {
enum class Architecture { unknown, x86_64, arm64, wasm32 };
struct Platform {
    Architecture architecture;
    unsigned pointer_bits;
    bool linux_target, hosted;
};
constexpr Platform platform() noexcept {
    return {
#if defined(__wasm32__)
        Architecture::wasm32,
#elif defined(__x86_64__) || defined(_M_X64)
        Architecture::x86_64,
#elif defined(__aarch64__) || defined(_M_ARM64)
        Architecture::arm64,
#else
        Architecture::unknown,
#endif
        unsigned(sizeof(void*) * 8),
#if defined(__linux__)
        true,
#else
        false,
#endif
#if defined(__STDC_HOSTED__) && __STDC_HOSTED__
        true
#else
        false
#endif
    };
}
struct Capabilities {
    bool monotonic_clock, host_files, explicit_log_sink;
    bool window_opened, audio_device_opened, input_device_opened, gpu_context_opened;
};
constexpr Capabilities capabilities() noexcept {
    // CPU facts are not probes for graphics hardware or connected devices.
    constexpr bool native_host = platform().hosted && platform().linux_target;
    return {native_host, native_host, native_host, false, false, false, false};
}
} // namespace pixel::kernel

#if defined(__STDC_HOSTED__) && __STDC_HOSTED__ && defined(__linux__)
#include <charconv>
#include <chrono>
#include <cstdint>
#include <string>
#include <string_view>

namespace pixel::kernel {
enum class Level : unsigned { error, warn, info, debug };
constexpr std::string_view level_name(Level level) noexcept {
    switch (level) {
        case Level::error: return "error";
        case Level::warn: return "warn";
        case Level::info: return "info";
        case Level::debug: return "debug";
    }
    return {};
}
struct Config {
    unsigned workers = 1;
    Level level = Level::info;
    bool headless = true;
};
enum class ConfigError { none, invalid, duplicate, unsupported };
struct ConfigResult {
    Config data;
    ConfigError error;
};
// Exact bounded newline records, no environment, quoting, or paths. Errors never
// expose partially applied preferences.
inline ConfigResult parse_config(std::string_view input) noexcept {
    constexpr ConfigResult invalid{{}, ConfigError::invalid};
    constexpr ConfigResult duplicate{{}, ConfigError::duplicate};
    constexpr ConfigResult unsupported{{}, ConfigError::unsupported};
    if (input.size() > 256) return invalid;
    Config cfg{};
    unsigned seen = 0;
    while (!input.empty()) {
        auto end = input.find('\n');
        auto line = input.substr(0, end);
        input.remove_prefix(end == input.npos ? input.size() : end + 1);
        auto eq = line.find('=');
        if (eq == line.npos || eq == 0) return invalid;
        auto key = line.substr(0, eq), value = line.substr(eq + 1);
        unsigned flag = key == "workers" ? 1 : key == "level" ? 2 : key == "headless" ? 4 : 0;
        if (!flag) return invalid;
        if (seen & flag) return duplicate;
        seen |= flag;
        if (flag == 1) {
            if (value.size() != 1 || value[0] < '1' || value[0] > '8') return invalid;
            cfg.workers = unsigned(value[0] - '0');
        } else if (flag == 2) {
            bool found = false;
            for (Level level : {Level::error, Level::warn, Level::info, Level::debug})
                if (level_name(level) == value) { cfg.level = level; found = true; break; }
            if (!found) return invalid;
        } else {
            if (value == "false") return unsupported;
            if (value != "true") return invalid;
        }
    }
    return {cfg, ConfigError::none};
}
using Sink = bool (*)(void*, std::string_view);
enum class LogResult { written, filtered, invalid, sink_failed };
struct Logger {
    Sink sink;
    void* context;
    Level threshold = Level::info;
    // Printable ASCII diagnostic messages, not untrusted raw lines. Stable
    // field order and host-supplied tick; no implicit wall time or file IO.
    LogResult write(Level level, std::uint64_t tick, std::string_view code,
                    std::string_view message) const {
        if (level_name(level).empty() || level_name(threshold).empty() ||
            code.empty() || code.size() > 48 || message.size() > 192)
            return LogResult::invalid;
        for (char c : code)
            if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_'))
                return LogResult::invalid;
        for (unsigned char c : message)
            if (c < 0x20 || c > 0x7e) return LogResult::invalid;
        if (unsigned(level) > unsigned(threshold)) return LogResult::filtered;
        if (!sink) return LogResult::sink_failed;
        char digits[20];
        const auto stamp = std::to_chars(digits, digits + sizeof digits, tick);
        std::string row = "{\"level\":\"";
        row += level_name(level); row += "\",\"tick\":";
        row.append(digits, stamp.ptr); row += ",\"code\":\""; row += code;
        row += "\",\"message\":\"";
        for (char c : message) {
            if (c == '"' || c == '\\') row += '\\';
            row += c;
        }
        row += "\"}\n";
        return sink(context, row) ? LogResult::written : LogResult::sink_failed;
    }
};
using MonotonicClock = std::chrono::steady_clock;
} // namespace pixel::kernel
#endif
