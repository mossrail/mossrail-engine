#include "game/framework_rules.hpp"
#include <algorithm>
#include <array>
#include <initializer_list>
#include <stdexcept>
#include <string_view>

namespace pixel::game::framework {
namespace {
constexpr int maxFrames = 3000;
constexpr int maxEvents = 256;
constexpr std::size_t maxRows = 64, maxKeys = 4096;
constexpr std::array<const char*,5> selectors{"type","item","actor","volume","instance"};

void need(bool valid, const char* message) {
    if (!valid) throw std::runtime_error(std::string("FRAMEWORK_RULES: ") + message);
}
void keys(const Json& raw, std::initializer_list<const char*> expected) {
    need(raw.is_object() && raw.size()==expected.size() &&
         std::all_of(expected.begin(),expected.end(),[&](auto key){return raw.contains(key);}),
         "Expected exact authored rule fields.");
}
int integer(const Json& raw, int low, int high) {
    need(raw.is_number_integer(),"Expected an integer rule value.");
    if (raw.is_number_unsigned()) {
        const auto value=raw.get<std::uint64_t>();
        need(value<=static_cast<std::uint64_t>(high) && (low<=0 || value>=static_cast<std::uint64_t>(low)),
             "Integer rule value outside its bounds.");
        return static_cast<int>(value);
    }
    const auto value=raw.get<std::int64_t>();
    need(value>=low && value<=high,"Integer rule value outside its bounds.");
    return static_cast<int>(value);
}
bool letter(unsigned char c) {return (c>='a'&&c<='z')||(c>='A'&&c<='Z');}
bool identifier(const Json& value) {
    if (!value.is_string()) return false;
    const auto& s=value.get_ref<const std::string&>();
    return !s.empty() && s.size()<=64 && letter(s.front()) &&
        std::all_of(s.begin(),s.end(),[](unsigned char c){
            return letter(c)||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.';
        });
}
bool label(const Json& value) {
    if (!value.is_string()) return false;
    const auto& s=value.get_ref<const std::string&>();
    return !s.empty() && s.size()<=128 &&
        std::none_of(s.begin(),s.end(),[](unsigned char c){return c<32||c==127;});
}
const Json& table(const Json& raw) {
    need(raw.is_array() && raw.size()<=maxRows,"Authored rule table exceeds its bounds.");
    return raw;
}
bool onceValue(const Json& raw) {
    need(raw.is_boolean(),"Expected a Boolean once rule.");
    return raw.get<bool>();
}
}

Rules::Matcher Rules::matcher(const Json& raw, bool once) {
    need(raw.is_object() && raw.contains("type") && identifier(raw["type"]),
         "An event rule needs one named native event type.");
    for (auto it=raw.begin();it!=raw.end();++it) {
        const auto& k=it.key();
        need(std::find(selectors.begin(),selectors.end(),k)!=selectors.end() && label(it.value()),
             "Expected only native type/item/actor/volume/instance event selectors.");
    }
    return {raw,once,{}};
}

Rules::Rules(const Json& config) {
    keys(config,{"mode","timer_ticks","lives","respawn_delay_ticks","score_rules","objectives","checkpoints"});
    need(config["mode"]=="objective"||config["mode"]=="native-goal"||config["mode"]=="survival",
         "Choose objective, native-goal or survival rules.");
    mode_=config["mode"].get<std::string>();
    if (!config["timer_ticks"].is_null()) timer_=integer(config["timer_ticks"],1,maxFrames);
    need(mode_!="survival" || timer_>0,"Survival mode requires an exact tick timer.");
    lives_=integer(config["lives"],1,99);
    delay_=integer(config["respawn_delay_ticks"],0,600);
    std::set<std::string> ids;
    for (const auto& row:table(config["objectives"])) {
        keys(row,{"id","match","count","once"});
        need(identifier(row["id"]) && ids.insert(row["id"].get<std::string>()).second,
             "Expected unique objective identifiers.");
        objectives_.push_back({row["id"].get<std::string>(),matcher(row["match"],onceValue(row["once"])),
                               integer(row["count"],1,maxFrames),0});
    }
    need(mode_!="objective" || !objectives_.empty(),"Objective mode requires at least one objective.");
    for (const auto& row:table(config["score_rules"])) {
        keys(row,{"match","points","once"});
        rewards_.push_back({matcher(row["match"],onceValue(row["once"])),integer(row["points"],-1000000,1000000)});
    }
    for (const auto& row:table(config["checkpoints"])) {
        keys(row,{"match","once"});
        checkpoints_.push_back(matcher(row["match"],onceValue(row["once"])));
    }
}

bool Rules::qualifies(Matcher& match, const Json& event) {
    for (auto it=match.fields.begin();it!=match.fields.end();++it) {
        if (!event.contains(it.key()) || event[it.key()]!=it.value()) return false;
    }
    if (!match.once) return true;
    // Stable physical identity, independent of the replay frame or pawn
    // snapshot. This authority persists while the native Scene is restored.
    auto key=Json::array();
    for (const auto* field:selectors) {
        key.push_back(event.contains(field) ? event[field] : Json(nullptr));
    }
    auto token=key.dump();
    if (match.seen.contains(token)) return false;
    need(observedKeys_<maxKeys,"Once-event identity budget exceeded.");
    match.seen.insert(std::move(token));
    ++observedKeys_;
    return true;
}

Json Rules::step(int frame, const Json& events, const Json& vitality) {
    need(frame>=0 && frame<maxFrames && frame==frame_+1,"Rules expect consecutive native frames.");
    need(events.is_array() && events.size()<=maxEvents,"Native event list exceeds its bounds.");
    need(vitality.is_object() && vitality.contains("defeated") && vitality["defeated"].is_boolean(),
         "Expected observed native vitality.");
    for (const auto& event:events) {
        need(event.is_object() && event.contains("type") && identifier(event["type"]),
             "Expected a named event in the native frame.");
        for (const auto* field:selectors) {
            need(!event.contains(field) || label(event[field]),"Invalid native event identity field.");
        }
    }
    frame_=frame;
    checkpoint_=respawn_=false;
    if (phase_!="running") return inspect();
    elapsed_=frame;
    const bool expired=timer_>0 && frame+1>=timer_;
    const auto timeout=[&]{
        if (expired) {
            phase_=(mode_=="survival"&&!down_) ? "won" : "lost";
            respawnAt_=-1;
        }
    };
    if (down_) {
        if (expired) timeout();
        else if (frame>=respawnAt_) {
            down_=false;
            respawn_=true;
            respawnAt_=-1;
        }
        return inspect();
    }
    if (vitality["defeated"].get<bool>()) {
        --lives_;
        down_=true;
        if (lives_==0 || expired) phase_="lost";
        else if (delay_==0) {
            respawn_=true;
            down_=false;
        } else respawnAt_=frame+delay_;
        return inspect();
    }

    bool nativeGoal=false;
    for (const auto& event:events) {
        nativeGoal=nativeGoal||event["type"]=="goal";
        for (auto& reward:rewards_) {
            if (qualifies(reward.match,event)) score_+=reward.points;
        }
        for (auto& objective:objectives_) {
            if (objective.count<objective.required && qualifies(objective.match,event)) ++objective.count;
        }
        for (auto& match:checkpoints_) {
            if (qualifies(match,event)) checkpoint_=true;
        }
    }
    if ((mode_=="native-goal"&&nativeGoal) ||
        (mode_=="objective"&&std::all_of(objectives_.begin(),objectives_.end(),
                                     [](const auto& o){return o.count==o.required;})))
        phase_="won";
    else timeout();
    return inspect();
}

Json Rules::inspect() const {
    Json objectives=Json::object();
    for (const auto& objective:objectives_) {
        objectives[objective.id]={{"count",objective.count},{"required",objective.required},
                                  {"complete",objective.count==objective.required}};
    }
    return {{"mode",mode_},{"phase",phase_},{"life_state",down_?"down":"alive"},
            {"lives",lives_},{"elapsed",elapsed_},{"score",score_},
            {"timer_remaining",timer_<0?Json(nullptr):Json(std::max(0,timer_-(elapsed_+1)))},
            {"respawn_in",respawnAt_<0?Json(nullptr):Json(std::max(0,respawnAt_-elapsed_))},
            {"checkpoint",checkpoint_},{"respawn",respawn_},{"objectives",objectives}};
}

}
