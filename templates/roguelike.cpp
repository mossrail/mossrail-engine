#include "templates/template.hpp"
#include "physics/physics.hpp"
#include <algorithm>
#include <queue>
#include <ranges>
#include <stdexcept>

namespace pixel {
namespace {
void walk(const Map& map, Point source, Point target, Json& events, int& frame) {
    constexpr std::array<Point,4> offsets{{{1,0},{-1,0},{0,1},{0,-1}}};
    constexpr std::array keys{"right","left","down","up"};
    std::vector<std::vector<int>> back(map.size(),std::vector<int>(map[0].size(),-1));
    std::queue<Point> pending;
    pending.push(source);
    back[source.y][source.x] = 4;
    while (!pending.empty() && back[target.y][target.x] == -1) {
        Point pos = pending.front();
        pending.pop();
        for (int d = 0; d < 4; ++d) {
            Point at{pos.x + offsets[d].x,pos.y + offsets[d].y};
            if (map[at.y][at.x] == 0 && back[at.y][at.x] == -1) {
                back[at.y][at.x] = d;
                pending.push(at);
            }
        }
    }
    if (back[target.y][target.x] == -1) throw std::logic_error("unreachable dungeon target");
    std::vector<int> route;
    while (back[target.y][target.x] != 4) {
        int d = back[target.y][target.x];
        route.push_back(d);
        target.x -= offsets[d].x;
        target.y -= offsets[d].y;
    }
    for (int d : route | std::views::reverse) {
        events.push_back({{"frame",frame++},{"keys",{keys[d]}}});
        events.push_back({{"frame",frame++},{"keys",Json::array()}});
    }
}
}
void roguelike(const Path& root, Json& p) {
    p["preset"] = "dungeon_torch";
    p["background"] = 0;
    p["fog"] = 15;
    p["seed"] = 73;
    p["player"]["effect"] = "sway";
    p["player"]["amplitude"] = 1;
    p["dungeon"] = {{"columns",25},{"rows",15}};
    p["rules"] = {{"fov",7}};
    p["loot"] = "loot.json";
    Json loot = {{{"id","ember"},{"weight",6},{"color",9}},{{"id","jade"},{"weight",3},{"color",26}},
                 {{"id","star_shard"},{"weight",1},{"color",30}}};
    writeText(root / "loot.json",loot.dump(2) + "\n");
    Point spawn, exit;
    std::vector<Point> locations;
    Map map = dungeon(25,15,73,spawn,exit,locations);
    Json events = Json::array();
    int frame = 1;
    walk(map,spawn,locations.front(),events,frame);
    walk(map,locations.front(),exit,events,frame);
    inputScript(root,std::move(events));
    music(root,p,{"t112 o4 l8 a r8 e r8 a c e r8 g r8 e r8 f d e r8",
                  "t112 o3 l8 r8 e r8 a r8 g r8 a r8 e r8 g r8 f r8 e",
                  "t112 o2 l4 a r4 a e g r4 f e",
                  "t112 l8 C2 r8 r8 C3 C2 r8 C4 r8 C2 r8 r8 C3 C2 r8 C4 r8"},"A minor");
}
}
