#pragma once
#include <cstddef>
#include <filesystem>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace pixel::timeline {

// Times are seconds. A key's curve applies from that key to the next key.
enum class Curve { step, linear, ease, easeIn, easeOut };
struct Key { double time{}, value{}; Curve curve{Curve::linear}; };
struct Track { std::string property; std::vector<Key> keys; };
struct Marker { double time{}; std::string name; std::string payload; };
struct Event {
    double time{};       // Absolute playback time, not the time within a loop.
    std::string name;
    std::string payload;
};
struct Sample {
    double time{};       // Time within the clip (clamped or wrapped).
    std::map<std::string, double> values;
};

class Clip {
public:
    Clip(double duration, bool loop, std::vector<Track> tracks, std::vector<Marker> markers={});
    [[nodiscard]] double duration() const noexcept { return duration_; }
    [[nodiscard]] bool loop() const noexcept { return loop_; }
    [[nodiscard]] Sample sample(double time) const;
    // Returns occurrences in (from, to]. Pass a negative 'from' to include
    // markers at t=0. Looped markers must be strictly before clip duration.
    // Throws if the requested interval would emit more than 'limit' events.
    [[nodiscard]] std::vector<Event> events(double from, double to, std::size_t limit=10000) const;
private:
    double duration_;
    bool loop_;
    std::vector<Track> tracks_;
    std::vector<Marker> markers_;
};

[[nodiscard]] Clip load(const std::filesystem::path& file);
int main(int argc, char** argv);
}
