#pragma once

#include <algorithm>
#include <cstdint>
#include <limits>
#include <stdexcept>

namespace pixel::kernel {

enum class ClockMode { Fixed, Variable };

struct ClockConfig {
    ClockMode mode = ClockMode::Fixed;
    std::uint64_t fixed_ns = 16'666'667;
    std::uint64_t max_frame_ns = 250'000'000;
    std::uint32_t max_steps = 8;
    std::uint32_t scale_num = 1;
    std::uint32_t scale_den = 1;
};

struct ClockStep {
    std::uint32_t steps = 0;
    std::uint64_t step_ns = 0;
    std::uint64_t alpha_num = 0;
    std::uint64_t alpha_den = 1;
    std::uint64_t dropped_ns = 0;       // Whole, scaled fixed ticks discarded to cap catch-up.
    std::uint64_t input_clamped_ns = 0; // Unscaled, real input beyond max_frame_ns.
    std::uint64_t active_mask = 0;      // Configured systems not selectively paused.
    std::uint64_t total_steps = 0;
};

class Clock {
    static constexpr std::uint64_t MaxInputNs = 60'000'000'000;
    static constexpr std::uint32_t MaxScaleTerm = 1'000'000;
    ClockConfig config_;
    std::uint64_t systems_;
    std::uint64_t available_ns_ = 0;
    std::uint64_t scale_remainder_ = 0;
    std::uint64_t total_steps_ = 0;

public:
    explicit Clock(ClockConfig config = {}, std::uint64_t system_mask = ~std::uint64_t{0})
        : config_(config), systems_(system_mask) {
        if ((config.mode != ClockMode::Fixed && config.mode != ClockMode::Variable) ||
            config.fixed_ns == 0 || config.fixed_ns > MaxInputNs ||
            config.max_frame_ns == 0 || config.max_frame_ns > MaxInputNs ||
            config.max_steps == 0 || config.max_steps > 256 || config.scale_den == 0 ||
            config.scale_den > MaxScaleTerm || config.scale_num > MaxScaleTerm ||
            config.scale_num > 16 * config.scale_den) {
            throw std::invalid_argument("Invalid kernel clock budget or time scale");
        }
    }

    // Non-owning scheduler: only emits the bitmask; caller runs participating systems.
    // The selective pause does not affect global time, and paused systems never catch up.
    ClockStep advance(std::uint64_t elapsed_ns, std::uint64_t paused_mask = 0) {
        const auto elapsed = std::min(elapsed_ns, config_.max_frame_ns);
        // Conservative bounds ensure the multiplication/addition below fit uint64_t.
        const auto scaled = elapsed * config_.scale_num + scale_remainder_;
        const auto quantum = scaled / config_.scale_den;
        const auto rem = scaled % config_.scale_den;
        auto remainder_ns = available_ns_;
        ClockStep out;
        out.input_clamped_ns = elapsed_ns - elapsed;
        out.active_mask = systems_ & ~paused_mask;
        if (config_.mode == ClockMode::Variable) {
            out.steps = quantum != 0 ? 1u : 0u;
            out.step_ns = quantum;
        } else {
            const auto accumulated = remainder_ns + quantum;
            const auto ticks = accumulated / config_.fixed_ns;
            out.steps = static_cast<std::uint32_t>(std::min<std::uint64_t>(ticks, config_.max_steps));
            out.step_ns = config_.fixed_ns;
            out.dropped_ns = (ticks - out.steps) * config_.fixed_ns;
            remainder_ns = accumulated % config_.fixed_ns;
            out.alpha_num = remainder_ns * config_.scale_den + rem;
            out.alpha_den = config_.fixed_ns * config_.scale_den;
        }
        if (out.steps > std::numeric_limits<std::uint64_t>::max() - total_steps_) {
            throw std::overflow_error("Kernel clock tick counter exhausted");
        }
        scale_remainder_ = rem;
        available_ns_ = remainder_ns;
        total_steps_ += out.steps;
        out.total_steps = total_steps_;
        return out;
    }
};

} // namespace pixel::kernel
