#include "game/framework_effects.hpp"

#include <iostream>
#include <stdexcept>

using pixel::Json;
using pixel::game::framework::Effects;
using namespace nlohmann::literals;

static void expect(bool ok,const char* message){
    if(!ok) throw std::runtime_error(message);
}

int main(){
    auto config=R"({
      "attributes":{"max_health":100,"movement":100,"mana":6},
      "statuses":[{"id":"freeze","duration_frames":3,"modifiers":{"movement":-150}}],
      "abilities":[{"id":"cast","cooldown_frames":2,"cost":{"attribute":"mana","amount":3},
                    "required_tags":["rune"],"status":"freeze","heal":8}]
    })"_json;
    Effects effects(config);
    const auto cast=R"([{"type":"ability","id":"cast"}])"_json;
    const auto tags=R"(["rune"])"_json;
    auto row=effects.step(0,cast,Json::array());
    expect(row["signals"][0]["reason"]=="missing_tag","missing tag was not rejected");
    row=effects.step(1,R"([{"type":"damage","amount":31},{"type":"ability","id":"cast"}])"_json,tags);
    expect(row["vitality"]==R"({"defeated":false,"health":77,"max_health":100})"_json,"wrong clamped heal");
    expect(row["attributes"]["movement"]==0 && row["attributes"]["mana"]==3,"wrong status or cost");
    expect(row["statuses"][0]["expires_frame"]==4 && row["cooldowns"]["cast"]==2,"wrong first expiry");
    row=effects.step(2,cast,tags);
    expect(row["signals"][0]["reason"]=="cooldown","cooldown was not enforced");
    row=effects.step(3,cast,tags);
    expect(row["attributes"]["mana"]==0 && row["statuses"].size()==1 &&
           row["statuses"][0]["expires_frame"]==6,"status did not refresh or cost double counted");
    row=effects.step(5,cast,tags);
    expect(row["signals"][0]["reason"]=="cost","ability cost was not enforced");
    row=effects.step(6,Json::array(),tags);
    expect(row["statuses"].empty() && row["attributes"]["movement"]==100 &&
           row["signals"][0]["type"]=="status_expired","status was not expired at exact frame");

    const auto prior=effects.inspect();
    try{
        effects.step(7,R"([{"type":"damage","amount":5},{"type":"ability","id":"unknown"}])"_json,tags);
        throw std::runtime_error("invalid batch succeeded");
    }catch(const std::invalid_argument&){
        expect(effects.inspect()==prior,"invalid batch partly mutated state");
    }
    row=effects.step(7,R"([{"type":"damage","amount":999999}])"_json,tags);
    expect(row["vitality"]["defeated"]==true && row["vitality"]["health"]==0 &&
           row["signals"][1]["type"]=="defeated","health/defeat was not clamped");
    row=effects.step(8,R"([{"type":"heal","amount":100},{"type":"ability","id":"cast"}])"_json,tags);
    expect(row["vitality"]["health"]==0 && row["signals"][0]["reason"]=="defeated","defeat was bypassed");
    effects.respawn();
    row=effects.inspect();
    expect(row["vitality"]["health"]==100 && row["attributes"]["mana"]==6 &&
           row["statuses"].empty() && row["cooldowns"].empty(),"respawn did not clear effects");
    std::cout<<"Effects: cost, tag, cooldown, exact expiry, movement clamp, health/defeat, respawn and atomic validation.\n";
}
