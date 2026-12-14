#include "navigation/grid.hpp"
#include <nlohmann/json.hpp>
#include <chrono>
#include <fstream>
#include <iostream>

using json = nlohmann::json;
using Clock = std::chrono::steady_clock;
using pixel::navigation::Diagonal;

int main(int argc, char** argv) {
    if (argc != 2 && argc != 3) return 2;
    const auto tie=argc==3 && std::string_view(argv[2])=="prefer_goal"
       ? pixel::navigation::TieBreak::preferGoal : pixel::navigation::TieBreak::legacy;
    std::ifstream stream(argv[1]);
    if (!stream) return 2;
    const auto fixture = json::parse(stream);
    json results = json::array();
    for (const auto& scenario : fixture) {
        pixel::Map map;
        for (const auto& row : scenario.at("grid").get<std::vector<std::string>>()) {
            auto& out = map.emplace_back();
            for (const char c : row) out.push_back(c == '#');
        }
        const auto queries = scenario.at("queries").get<std::vector<std::array<int,4>>>();
        using Key = std::pair<bool, int>;
        std::vector<std::vector<Key>> keys(7, std::vector<Key>(queries.size()));
        std::vector<int64_t> times;
        for (size_t round = 0; round < keys.size(); ++round) {
            const auto start = Clock::now();
            for (size_t i = 0; i < queries.size(); ++i) {
                const auto [sx, sy, gx, gy] = queries[i];
                const auto path = pixel::navigation::findPath(map, {sx,sy}, {gx,gy}, Diagonal::never, tie);
                keys[round][i] = {!path.cells.empty(), path.cost};
            }
            const auto stop = Clock::now();
            if (round > 1) times.push_back(std::chrono::duration_cast<std::chrono::nanoseconds>(stop-start).count());
            if (keys[round] != keys[0]) return 3;
        }
        results.push_back({{"id", scenario.at("id")}, {"keys", keys[0]}, {"times_ns", times}});
    }
    std::cout << "BENCH:" << results.dump() << '\n';
}
