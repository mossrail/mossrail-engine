#pragma once
#include "core/types.hpp"
#include <array>
#include <filesystem>
#include <optional>
#include <span>
#include <string_view>

namespace pixel {
inline constexpr int sampleRate = 48000, frameSamples = sampleRate / fps;
enum class Wave { square, triangle, saw, white, pink };
Wave wave(std::string_view name);
struct Sfx {
    Wave shape = Wave::square;
    double from = 440, to = 880, attack = .005, decay = .15, sustain = .35;
    double hold = 0, release = .04, gain = .45, duty = .5;
};
Sfx loadSfx(const std::filesystem::path& path);
struct Note { int sample{}, length{}, midi{}, volume{}; };
using Song = std::array<std::vector<Note>, 4>;
std::vector<Note> parseMml(std::string_view score, std::string_view scale, int channel);
struct Voice {
    Sfx sound;
    double phase{}, pinkState{}, pinkMid{}, pinkHigh{};
    int age{}, duration{};
    Random rng;
    explicit Voice(Sfx params, uint32_t seed);
    double next();
};
class Mixer {
public:
    Mixer(const Song& song, uint32_t seed, bool loop);
    void trigger(const Sfx& sound);
    void frame(std::vector<int16_t>& out);
    void rawFrame(std::span<double,frameSamples> out);
private:
    double sample();
    void finishFrame();
    const Song& song;
    Random rng;
    int length{}, cursor{};
    bool loop;
    std::array<size_t, 4> nextNote{};
    std::array<std::optional<Voice>, 4> channels;
    std::vector<Voice> effects;
};
void writeWav(const std::filesystem::path& path, const std::vector<int16_t>& data);
}
