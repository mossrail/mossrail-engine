#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace pixel {
inline constexpr int width = 320, height = 180, fps = 60, tile = 16;
struct Point { int x{}, y{}; };
struct Vec { double x{}, y{}; };
struct Box { double x{}, y{}, w{}, h{}; };
struct Rgb {
    uint8_t r{}, g{}, b{};
    bool operator==(const Rgb&) const = default;
};
using Map = std::vector<std::vector<int>>;
struct Random {
    uint32_t state;
    explicit Random(uint32_t seed) : state(seed ? seed : 1) {}
    uint32_t next() {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        return state;
    }
    int below(int limit) { return static_cast<int>(next() % static_cast<uint32_t>(limit)); }
};
struct Pose {
    std::vector<std::string> pixels;
    int duration{};
};
struct Sprite {
    Point pivot;
    Box hitbox;
    std::vector<Pose> frames;
};
struct Input {
    bool left{}, right{}, up{}, down{}, jump{}, interact{};
};
}
