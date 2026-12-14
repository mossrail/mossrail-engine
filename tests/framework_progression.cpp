#include "game/framework_progression.hpp"
#include <iostream>
#include <stdexcept>

using pixel::Json;
using pixel::game::framework::Progression;

void verify(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

int main() try {
    auto profile = Json::parse(R"({
      "thresholds":[0,10,20,30],"faction":"neutral","team":"solo",
      "reputation":{"guild":-1},"relationships":{"keeper":2},
      "grants":[
        {"id":"pick","event":"coin","xp":10,"once":true,"reputation":{"guild":3}},
        {"id":"friendly","event":"interact","actor":"keeper","xp":0,"once":false,
         "relationships":{"keeper":4},"team":"guild","faction":"allies"}
      ],
      "skills":[
        {"id":"focus","cost":1,"requires":[],"perk":"concentration"},
        {"id":"guide","cost":1,"requires":["focus"],"perk":"tracker"}
      ]
    })");
    Progression progression(profile);
    auto skills = Json::parse(R"([{"type":"unlock_skill","skill":"guide"},{"type":"unlock_skill","skill":"focus"}])");
    const auto coin = Json::parse(R"([{"type":"coin","item":"same","instance":"pickup-1"}])");
    auto first = progression.step(0, coin, skills);
    verify(first.at("xp") == 10 && first.at("level") == 2 && first.at("skill_points") == 0, "XP threshold and point use");
    verify(first.at("perks") == Json::array({"concentration"}), "skill grant");
    verify(first.at("signals").at(1).at("reason") == "prerequisite", "prerequisite denial");
    auto recovered = progression.step(1, coin, Json::array());
    verify(recovered.at("xp") == 10 && recovered.at("signals").empty(), "repeat once grant after world rewind");
    auto second = progression.step(2, Json::parse(R"([{"type":"coin","item":"same","instance":"pickup-2"},
      {"type":"interact","actor":"outsider"},{"type":"interact","actor":"keeper"}])"),
      Json::parse(R"([{"type":"unlock_skill","skill":"guide"}])"));
    verify(second.at("xp") == 20 && second.at("level") == 3 && second.at("skill_points") == 0, "distinct item instance");
    verify(second.at("faction") == "allies" && second.at("team") == "guild", "event membership changes");
    verify(second.at("reputation").at("guild") == 5 && second.at("relationships").at("keeper") == 6, "matching relation changes");
    verify(second.at("perks") == Json::array({"concentration", "tracker"}), "dependent skill unlock");
    verify(progression.inspect().size() == 9, "expected stable inspection keys");
    auto snapshot = progression.inspect();
    try {
        const auto invalid = progression.step(3, Json::parse(R"([{"type":"coin","item":"third"}])"),
                Json::parse(R"([{"type":"unlock_skill","skill":"unknown"}])"));
        (void)invalid;
        throw std::runtime_error("unrecognized skill action accepted");
    } catch (const std::invalid_argument&) {
        verify(progression.inspect() == snapshot, "invalid action changes state");
    }
    profile.at("skills").at(0).at("requires") = Json::array({"guide"});
    try {
        const Progression invalid(profile);
        (void)invalid;
        throw std::runtime_error("cycle accepted");
    } catch (const std::invalid_argument&) {}
    std::cout << "Framework progression: native event identity, DAG skills, relation grants and rollback-resistant once state.\n";
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
