#include "physics/physics.hpp"
#include <algorithm>
#include <cmath>

namespace pixel {
bool overlaps(Box a, Box b) {
    return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}
bool blocked(const Map& map, Box box) {
    if (box.x < 0 || box.y < 0 || box.x + box.w > map.front().size() * tile ||
        box.y + box.h > map.size() * tile) return true;
    int xEnd = static_cast<int>(std::ceil((box.x + box.w) / tile));
    int yEnd = static_cast<int>(std::ceil((box.y + box.h) / tile));
    for (int y = static_cast<int>(box.y) / tile; y < yEnd; ++y)
        for (int x = static_cast<int>(box.x) / tile; x < xEnd; ++x)
            if (map[y][x]) return true;
    return false;
}

namespace {
template<class Collection>
Impact moveBody(Body& body, Vec delta, const Map& map, const Collection& platforms, int ignoredPlatform) {
    constexpr int none = -2, world = -1;
    auto collision = [&](Box box) {
        if (blocked(map, box)) return world;
        for (int p = 0; p < int(platforms.size()); ++p)
            if (p != ignoredPlatform && overlaps(box, platforms[p])) return p;
        return none;
    };
    auto moveAxis = [&](bool vertical, double distance) {
        int count = std::max(1, int(std::ceil(std::abs(distance))));
        double step = distance / count;
        for (int n = 0; n < count; ++n) {
            auto at = [&](double portion) {
                Box trial = body.bounds;
                (vertical ? trial.y : trial.x) += step * portion;
                return trial;
            };
            int hit = collision(at(1));
            if (hit == none) {
                body.bounds = at(1);
                continue;
            }
            double lo = 0, hi = 1;
            for (int iteration = 0; iteration < 18; ++iteration) {
                double mid = (lo + hi) / 2;
                if (collision(at(mid)) == none) lo = mid;
                else hi = mid;
            }
            body.bounds = at(lo);
            return hit;
        }
        return none;
    };
    int x = delta.x != 0 ? moveAxis(false, delta.x) : none;
    int y = delta.y != 0 ? moveAxis(true, delta.y) : none;
    Box floor = body.bounds;
    floor.y += .01;
    int support = delta.y < 0 ? none : collision(floor);
    body.grounded = support != none;
    body.support = support >= 0 ? support : -1;
    if (x != none) body.velocity.x = 0;
    if (y != none) body.velocity.y = 0;
    return {x != none, y != none, x, y};
}

struct IndexedAdapter {
    CollisionBoxes boxes;
    std::size_t size() const { return boxes.size; }
    Box operator[](std::size_t i) const { return boxes[i]; }
};
}

Impact move(Body& body, Vec delta, const Map& map, std::span<const Box> platforms, int ignoredPlatform) {
    return moveBody(body,delta,map,platforms,ignoredPlatform);
}
Impact moveIndexed(Body& body, Vec delta, const Map& map, CollisionBoxes platforms, int ignoredPlatform) {
    return moveBody(body,delta,map,IndexedAdapter{platforms},ignoredPlatform);
}

bool visible(const Map& map, Point from, Point to) {
    auto solid = [&](int x, int y) {
        return x < 0 || y < 0 || x >= int(map.front().size()) ||
            y >= int(map.size()) || map[y][x] != 0;
    };
    int dx = std::abs(to.x - from.x), dy = -std::abs(to.y - from.y);
    int sx = from.x < to.x ? 1 : -1, sy = from.y < to.y ? 1 : -1;
    int error = dx + dy;
    while (from.x != to.x || from.y != to.y) {
        int twice = 2 * error;
        Point old = from;
        if (twice >= dy) { error += dy; from.x += sx; }
        if (twice <= dx) { error += dx; from.y += sy; }
        if (from.x != old.x && from.y != old.y && solid(from.x, old.y) && solid(old.x, from.y)) return false;
        if (from.x == to.x && from.y == to.y) return true;
        if (solid(from.x, from.y)) return false;
    }
    return true;
}
}
