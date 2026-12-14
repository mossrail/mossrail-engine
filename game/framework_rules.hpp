#pragma once
#include "parsers/data.hpp"
#include <cstdint>
#include <set>
#include <string>
#include <vector>

namespace pixel::game::framework {

// Integer, event-driven match state, independent of the native pawn snapshot.
class Rules {
public:
    explicit Rules(const Json& config);
    [[nodiscard]] Json step(int frame, const Json& events, const Json& vitality);
    [[nodiscard]] Json inspect() const;

private:
    struct Matcher {
        Json fields;
        bool once = true;
        std::set<std::string> seen;
    };
    struct Objective {
        std::string id;
        Matcher match;
        int required = 0;
        int count = 0;
    };
    struct Reward {
        Matcher match;
        int points = 0;
    };

    static Matcher matcher(const Json& raw, bool once);
    bool qualifies(Matcher& match, const Json& event);

    std::string mode_, phase_ = "running";
    int timer_ = -1, lives_ = 0, delay_ = 0, frame_ = -1, elapsed_ = -1, respawnAt_ = -1;
    bool down_ = false, checkpoint_ = false, respawn_ = false;
    std::int64_t score_ = 0;
    std::size_t observedKeys_ = 0;
    std::vector<Objective> objectives_;
    std::vector<Reward> rewards_;
    std::vector<Matcher> checkpoints_;
};

}
