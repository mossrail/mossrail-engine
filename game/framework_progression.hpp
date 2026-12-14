#pragma once

#include "parsers/data.hpp"
#include <set>
#include <string>
#include <vector>

namespace pixel::game::framework {
class Progression {
public:
    explicit Progression(const Json& config);
    [[nodiscard]] Json step(int frame, const Json& events, const Json& actions);
    [[nodiscard]] Json inspect() const;

private:
    std::vector<int> thresholds_;
    Json grants_;
    Json skillDefs_;
    Json reputation_;
    Json relationships_;
    std::set<std::string> skills_, perks_, spent_;
    std::string faction_, team_;
    int xp_ = 0, level_ = 1, points_ = 0;
};
}
