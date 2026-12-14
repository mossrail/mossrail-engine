#pragma once
#include "core/types.hpp"
#include <span>

namespace pixel {
bool overlaps(Box a, Box b);
bool blocked(const Map& map, Box box);
bool visible(const Map& map, Point from, Point to);
struct Body {
    Box bounds;
    Vec velocity;
    bool grounded{};
    int support{-1};
};
struct Impact {
    bool x{}, y{};
    int obstacleX{-1}, obstacleY{-1};
};
Impact move(Body& body, Vec delta, const Map& map, std::span<const Box> platforms = {},
            int ignoredPlatform = -1);
// Read-only indexed collection. Indices preserve the caller's collision priority.
struct CollisionBoxes {
    std::size_t size;
    const void* context;
    Box (*at)(const void*,std::size_t);
    Box operator[](std::size_t i) const { return at(context,i); }
};
Impact moveIndexed(Body& body, Vec delta, const Map& map, CollisionBoxes platforms,
                   int ignoredPlatform = -1);
Map dungeon(int columns, int rows, uint32_t seed, Point& spawn, Point& exit, std::vector<Point>& loot);
}
