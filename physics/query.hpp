#pragma once
#include "core/types.hpp"
#include <compare>
#include <optional>
#include <span>

namespace pixel::query {
using Id = std::uint32_t;
using Bits = std::uint32_t;
inline constexpr Bits allLayers = ~Bits{0};

struct Collider {
    Id id{};                 // Nonzero, unique within a world snapshot.
    Box box{};
    Bits layer{1}, mask{allLayers};
    bool area{};
};
struct Filter {
    Bits mask{allLayers};    // Which layers this query can see.
    Bits sourceLayer{};      // Nonzero additionally checks each collider's mask.
    bool bodies{true}, areas{};
    std::span<const Id> exclude{};
};
struct RayHit {
    Id id{};
    double fraction{};       // [0,1] along the specified segment.
    Vec point{}, normal{};   // Zero normal when starting inside a box.
    bool area{};
};
struct ShapeHit {
    Id id{};
    double fraction{};
    Vec position{},normal{}; // Moving box's top-left at impact.
    bool area{};
};
struct AreaPair {
    Id area{}, other{};
    auto operator<=>(const AreaPair&) const = default;
};
struct AreaChanges {
    std::vector<AreaPair> current, entered, exited;
};

// Area monitoring is directional: the area's mask must intersect the other
// shape's layer. Physical pair matching can use both directions.
bool canCollide(const Collider& a, const Collider& b) noexcept;

class World {
    std::vector<Collider> colliders_;
public:
    explicit World(std::vector<Collider> colliders);
    std::span<const Collider> colliders() const noexcept { return colliders_; }
    // Strict positive-area overlap; touching an edge is not a hit.
    std::vector<Id> overlap(Box bounds, Filter filter = {}) const;
    // Segment includes its endpoint; an inside start is opt-in. A boundary
    // start entering the box returns the entry normal at fraction zero.
    // Ties at the nearest fraction resolve to the smallest ID.
    std::optional<RayHit> raycast(Vec from, Vec to, Filter filter = {}, bool hitFromInside = false) const;
    // Sweep a translating AABB. Closest hit is inclusive, with the same
    // boundary/inside rules and tie breaking as raycast.
    std::optional<ShapeHit> shapeCast(Box moving,Vec delta,Filter filter = {},bool hitFromInside = false) const;
    AreaChanges areaChanges(std::span<const AreaPair> previous = {}, bool monitorAreas = false) const;
};
int main(int argc, char** argv); // engine physics-query SCENE.json
} // namespace pixel::query
