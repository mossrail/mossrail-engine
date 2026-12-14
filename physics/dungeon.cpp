#include "physics/physics.hpp"
#include <algorithm>

namespace pixel {
namespace {
struct Room {
    int x, y, w, h;
    Point center() const { return {x + w / 2, y + h / 2}; }
};
}
Map dungeon(int columns, int rows, uint32_t seed, Point& spawn, Point& exit, std::vector<Point>& loot) {
    Map map(rows, std::vector<int>(columns, 2));
    Random rng(seed);
    std::vector<Room> rooms;
    for (int attempt = 0; attempt < 180 && rooms.size() < 14; ++attempt) {
        int w = 3 + rng.below(5), h = 3 + rng.below(4);
        Room room{1 + rng.below(columns - w - 1), 1 + rng.below(rows - h - 1), w, h};
        bool near = std::ranges::any_of(rooms, [&](Room other) {
            return overlaps({double(room.x - 1), double(room.y - 1), double(w + 2), double(h + 2)},
                            {double(other.x), double(other.y), double(other.w), double(other.h)});
        });
        if (!near) rooms.push_back(room);
    }
    if (rooms.size() < 2) rooms = {{1,1,4,4}, {columns - 6, rows - 5, 4, 4}};
    auto corridor = [&](Point a, Point b, bool horizontalFirst) {
        auto advance = [&](int& current, int goal) {
            while (current != goal) {
                current += current < goal ? 1 : -1;
                map[a.y][a.x] = 0;
            }
        };
        if (horizontalFirst) { advance(a.x, b.x); advance(a.y, b.y); }
        else { advance(a.y, b.y); advance(a.x, b.x); }
    };
    for (size_t i = 0; i < rooms.size(); ++i) {
        auto room = rooms[i];
        for (int y = room.y; y < room.y + room.h; ++y)
            for (int x = room.x; x < room.x + room.w; ++x) map[y][x] = 0;
        if (i) corridor(rooms[i - 1].center(), room.center(), rng.below(2));
        if (i > 0 && i + 1 < rooms.size()) loot.push_back(room.center());
    }
    spawn = rooms.front().center();
    exit = rooms.back().center();
    if (loot.empty()) loot.push_back({spawn.x + 1, spawn.y});
    return map;
}
}
