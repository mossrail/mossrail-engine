#pragma once
#include "core/types.hpp"
#include <span>

namespace pixel::rigid2d {
using Id = std::uint32_t;
struct Body {
    Id id{};
    Box box{};                      // Top left, stable AABB dimensions; no spin.
    Vec velocity{};
    double mass{1.0};               // 0 = static.
    double restitution{}, friction{.4};
    std::uint32_t layer{1}, mask{~std::uint32_t{}};
};
struct Config {
    Vec gravity{0,980};
    unsigned hz{60}, substeps{2}, positionIterations{8}, maxImpacts{128};
    double speedLimit{100000}, bounceThreshold{24};
    bool broadphase{true};          // False selects the exact brute-force reference.
};
struct Contact {
    Id a{}, b{};                    // Sorted IDs with normal pointing from a to b.
    Vec normal{};
    double normalImpulse{};
};
struct PairStats {
    std::uint64_t sweepPasses{}, possiblePairs{}, xSlabPairs{}, narrowChecks{}, denseFallbacks{}, positionChecks{};
};
class World {
    Config config_;
    std::vector<Body> bodies_;
    std::vector<Vec> forces_;
    std::vector<Contact> contacts_;
    std::uint64_t tick_{};
    PairStats pairStats_{};
    bool saturated_{};
public:
    World(Config config, std::vector<Body> bodies);
    bool applyImpulse(Id id, Vec impulse);
    bool addForce(Id id, Vec force);  // For the next whole fixed step, then cleared.
    void step();
    std::span<const Body> bodies() const noexcept { return bodies_; }
    std::span<const Contact> contacts() const noexcept { return contacts_; }
    std::uint64_t tick() const noexcept { return tick_; }
    const PairStats& pairStats() const noexcept { return pairStats_; }  // Last fixed tick.
    bool saturated() const noexcept { return saturated_; } // Solver stopped motion before passing a budget.
};
int main(int argc,char** argv);
} // namespace pixel::rigid2d
