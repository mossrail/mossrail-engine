// Standalone matching/timer/checkpoint test against the actual native Rules.
#include "game/framework_rules.hpp"
#include <cassert>
#include <iostream>
#include <stdexcept>

using pixel::Json;
using pixel::game::framework::Rules;

int main() {
    auto config=Json::parse(R"({
      "mode":"objective","timer_ticks":20,"lives":2,"respawn_delay_ticks":2,
      "score_rules":[{"match":{"type":"coin"},"points":100,"once":true},
                     {"match":{"type":"step"},"points":1,"once":false}],
      "objectives":[{"id":"supplies","match":{"type":"coin"},"count":2,"once":true}],
      "checkpoints":[{"match":{"type":"volume_enter","volume":"rest"},"once":true}]
    })");
    Rules rules(config);
    const Json alive={{"defeated",false}}, dead={{"defeated",true}};
    const auto none=Json::array();
    auto report=rules.step(0,Json::parse(R"([{"type":"coin","item":"key","instance":"pickup-0"},{"type":"coin","item":"key","instance":"pickup-0"},
                                           {"type":"volume_enter","volume":"rest","actor":"player"},
                                           {"type":"step"},{"type":"step"}])"),alive);
    assert(report["score"]==102 && report["checkpoint"]==true);
    assert(report["objectives"]["supplies"]["count"]==1 && report["phase"]=="running");
    report=rules.step(1,none,dead);
    assert(report["lives"]==1 && report["life_state"]=="down" && report["respawn_in"]==2);
    report=rules.step(2,none,dead);
    assert(report["lives"]==1 && report["respawn"]==false && report["respawn_in"]==1);
    report=rules.step(3,none,dead);
    assert(report["lives"]==1 && report["respawn"]==true && report["life_state"]=="alive");
    report=rules.step(4,Json::parse(R"([{"type":"coin","item":"key","instance":"pickup-0"},{"type":"volume_enter","volume":"rest","actor":"player"},
                                       {"type":"coin","item":"key","instance":"pickup-1"}])"),alive);
    assert(report["phase"]=="won" && report["score"]==202 && report["checkpoint"]==false);
    assert(report["objectives"]["supplies"]["complete"]==true);
    report=rules.step(5,Json::parse(R"([{"type":"coin","item":"third"}])"),dead);
    assert(report["phase"]=="won" && report["score"]==202 && report["elapsed"]==4);

    config["timer_ticks"]=2;
    config["mode"]="survival";
    Rules survival(config);
    assert(survival.step(0,none,alive)["timer_remaining"]==1);
    assert(survival.step(1,none,alive)["phase"]=="won");
    config["mode"]="native-goal";
    Rules timedGoal(config);
    assert(timedGoal.step(0,none,alive)["phase"]=="running");
    assert(timedGoal.step(1,none,alive)["phase"]=="lost");

    config["timer_ticks"]=nullptr;
    config["lives"]=1;
    Rules endLife(config);
    assert(endLife.step(0,none,dead)["phase"]=="lost");
    config["lives"]=std::uint64_t(-1);
    try { Rules malformed(config); assert(false); }
    catch(const std::runtime_error&) {}
    std::cout << "Framework rules: stable score/objectives/checkpoint receipts, delayed respawn, win/loss timers.\n";
}
