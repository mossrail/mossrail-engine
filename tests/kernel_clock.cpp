#include "core/kernel_clock.hpp"

#include <cassert>
#include <limits>

using pixel::kernel::Clock;
using pixel::kernel::ClockConfig;
using pixel::kernel::ClockMode;

int main() {
    Clock fixed({ClockMode::Fixed, 10, 100, 2, 1, 1}, 0b111);
    const auto first = fixed.advance(6, 0b010);
    assert(first.steps == 0 && first.alpha_num == 6 && first.alpha_den == 10);
    assert(first.active_mask == 0b101);
    const auto lag = fixed.advance(250, 0b110);
    assert(lag.steps == 2 && lag.step_ns == 10 && lag.dropped_ns == 80);
    assert(lag.input_clamped_ns == 150 && lag.alpha_num == 6 && lag.active_mask == 0b001);
    const auto exit = fixed.advance(4);
    assert(exit.steps == 1 && exit.total_steps == 3 && exit.alpha_num == 0);

    Clock fractional({ClockMode::Fixed, 10, 100, 16, 2, 3});
    Clock whole({ClockMode::Fixed, 10, 100, 16, 2, 3});
    for (int i = 0; i < 39; ++i) fractional.advance(1);
    const auto f = fractional.advance(1);
    const auto w = whole.advance(40);
    assert(f.total_steps == w.total_steps && w.total_steps == 2);
    assert(f.alpha_num == w.alpha_num && f.alpha_num == 20 && f.alpha_den == 30);

    Clock variable({ClockMode::Variable, 10, 100, 1, 1, 3});
    assert(variable.advance(2).steps == 0);
    const auto v = variable.advance(2);
    assert(v.steps == 1 && v.step_ns == 1 && v.alpha_num == 0 && v.alpha_den == 1);
    const auto edge = variable.advance(std::numeric_limits<std::uint64_t>::max());
    assert(edge.input_clamped_ns == std::numeric_limits<std::uint64_t>::max() - 100);
    assert(edge.steps == 1 && edge.step_ns == 33 && edge.dropped_ns == 0);

    Clock paused({ClockMode::Fixed, 1, 60'000'000'000, 256, 0, 1});
    assert(paused.advance(std::numeric_limits<std::uint64_t>::max()).steps == 0);
    try {
        ClockConfig bad;
        bad.scale_den = 0;
        Clock invalid(bad);
        return 1;
    } catch (const std::invalid_argument&) {}
}
