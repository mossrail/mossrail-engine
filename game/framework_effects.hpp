#pragma once

#include "parsers/data.hpp"
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace pixel::game::framework {

class Effects {
public:
    explicit Effects(const Json& config);
    Json step(int frame, const Json& actions, const Json& tags);
    void respawn();
    Json inspect() const;

private:
    using Values = std::map<std::string, int>;
    struct Status {
        int duration{};
        Values modifiers;
    };
    struct Cost {
        std::string attribute;
        int amount{};
    };
    struct Ability {
        int cooldown{};
        std::optional<Cost> cost;
        std::vector<std::string> tags;
        std::optional<std::string> status;
        int heal{};
    };

    Values baseline_, attributes_, active_, cooldowns_;
    std::map<std::string, Status> statuses_;
    std::map<std::string, Ability> abilities_;
    int health_{}, lastFrame_{-1};

    Values effective() const;
    void clampHealth();
};

}
