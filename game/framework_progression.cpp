#include "game/framework_progression.hpp"

#include <algorithm>
#include <functional>
#include <stdexcept>
#include <string_view>

namespace pixel::game::framework {
namespace {
constexpr int maxXp = 1'000'000'000;
constexpr int maxRelation = 10'000;
constexpr size_t maxEntries = 64;
constexpr size_t maxSpent = 4'096;

void require(bool condition, std::string_view error) {
    if (!condition) throw std::invalid_argument(std::string("progression: ") + std::string(error));
}

void fields(const Json& v, std::initializer_list<std::string_view> required,
            std::initializer_list<std::string_view> optional = {}) {
    require(v.is_object(), "expected an object");
    for (auto key : required) require(v.contains(key), "missing required field");
    for (auto it = v.begin(); it != v.end(); ++it) {
        require(std::find(required.begin(), required.end(), it.key()) != required.end()
                || std::find(optional.begin(), optional.end(), it.key()) != optional.end(), "unexpected field");
    }
}

bool alnum(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
}

std::string id(const Json& raw) {
    require(raw.is_string(), "expected an identifier");
    const auto& value = raw.get_ref<const std::string&>();
    require(!value.empty() && value.size() <= 64 && alnum(static_cast<unsigned char>(value[0]))
            && std::all_of(value.begin(), value.end(), [](unsigned char c) {
                return alnum(c) || c == '_' || c == '-' || c == '.';
            }), "invalid identifier");
    return value;
}

int integer(const Json& raw, int lo, int hi) {
    require(raw.is_number_integer(), "expected an integer");
    if (raw.is_number_unsigned()) {
        const auto n = raw.get<unsigned long long>();
        require(hi >= 0 && n <= static_cast<unsigned long long>(hi)
                && (lo <= 0 || n >= static_cast<unsigned long long>(lo)), "integer outside bounds");
        return static_cast<int>(n);
    }
    const auto n = raw.get<long long>();
    require(n >= lo && n <= hi, "integer outside bounds");
    return static_cast<int>(n);
}

void bounded_array(const Json& rows, size_t upper = maxEntries) {
    require(rows.is_array() && rows.size() <= upper, "expected a bounded array");
}

void relations(const Json& values, const Json* defined = nullptr) {
    require(values.is_object() && values.size() <= maxEntries, "expected a bounded relation table");
    for (auto it = values.begin(); it != values.end(); ++it) {
        const auto key = id(it.key());
        require(defined == nullptr || defined->contains(key), "unknown relation ID");
        (void)integer(it.value(), -maxRelation, maxRelation);
    }
}

void deltas(Json& table, const Json& grant, std::string_view key) {
    if (!grant.contains(key)) return;
    for (auto it = grant.at(key).begin(); it != grant.at(key).end(); ++it) {
        const int measured = table.at(it.key()).get<int>();
        table[it.key()] = std::clamp(measured + it.value().get<int>(), -maxRelation, maxRelation);
    }
}

constexpr std::string_view identities[] = {"item", "actor", "volume"};

bool matches(const Json& grant, const Json& event) {
    if (!event.is_object() || !event.contains("type") || event.at("type") != grant.at("event")) return false;
    for (const auto field : identities) {
        if (grant.contains(field) && (!event.contains(field) || event.at(field) != grant.at(field))) return false;
    }
    return true;
}

std::string identity(const Json& grant, const Json& event) {
    Json key = Json::array({grant.at("id")});
    for (const auto field : {"item", "actor", "volume", "instance"}) {
        Json value = nullptr;
        if (event.contains(field) && event.at(field).is_string()
            && event.at(field).get_ref<const std::string&>().size() <= 128) value = event.at(field);
        key.push_back(std::move(value));
    }
    return key.dump();
}
}

Progression::Progression(const Json& config) {
    fields(config, {"thresholds", "grants", "skills", "faction", "team", "reputation", "relationships"});
    bounded_array(config.at("thresholds"));
    int previous = -1;
    for (const auto& entry : config.at("thresholds")) {
        const int threshold = integer(entry, 0, maxXp);
        require(threshold > previous, "XP thresholds must increase strictly");
        thresholds_.push_back(threshold);
        previous = threshold;
    }
    require(!thresholds_.empty() && thresholds_.front() == 0, "XP thresholds must begin at zero");
    faction_ = id(config.at("faction"));
    team_ = id(config.at("team"));
    reputation_ = config.at("reputation");
    relationships_ = config.at("relationships");
    relations(reputation_);
    relations(relationships_);

    skillDefs_ = Json::object();
    bounded_array(config.at("skills"));
    for (const auto& entry : config.at("skills")) {
        fields(entry, {"id", "cost", "requires"}, {"perk"});
        const auto key = id(entry.at("id"));
        require(!skillDefs_.contains(key), "duplicate skill ID");
        (void)integer(entry.at("cost"), 1, 63);
        if (entry.contains("perk")) (void)id(entry.at("perk"));
        bounded_array(entry.at("requires"));
        std::set<std::string> keys;
        for (const auto& ref : entry.at("requires")) require(keys.insert(id(ref)).second, "duplicate skill prerequisite");
        skillDefs_[key] = entry;
    }
    std::set<std::string> seen, active;
    std::function<void(const std::string&)> visit = [&](const std::string& key) {
        if (seen.contains(key)) return;
        require(skillDefs_.contains(key), "unknown skill prerequisite");
        require(active.insert(key).second, "cyclic skill prerequisites");
        for (const auto& ref : skillDefs_.at(key).at("requires")) visit(ref.get<std::string>());
        active.erase(key);
        seen.insert(key);
    };
    for (auto it = skillDefs_.begin(); it != skillDefs_.end(); ++it) visit(it.key());

    grants_ = config.at("grants");
    bounded_array(grants_);
    std::set<std::string> grantIds;
    for (const auto& grant : grants_) {
        fields(grant, {"id", "event", "xp", "once"},
               {"item", "actor", "volume", "reputation", "relationships", "faction", "team", "perk"});
        require(grantIds.insert(id(grant.at("id"))).second, "duplicate grant ID");
        (void)id(grant.at("event"));
        (void)integer(grant.at("xp"), 0, maxXp);
        require(grant.at("once").is_boolean(), "expected boolean once grant");
        for (const auto field : identities) if (grant.contains(field)) (void)id(grant.at(field));
        for (const auto field : {"faction", "team", "perk"}) if (grant.contains(field)) (void)id(grant.at(field));
        if (grant.contains("reputation")) relations(grant.at("reputation"), &reputation_);
        if (grant.contains("relationships")) relations(grant.at("relationships"), &relationships_);
    }
}

Json Progression::inspect() const {
    return {{"xp", xp_}, {"level", level_}, {"skill_points", points_}, {"perks", perks_},
            {"skills", skills_}, {"faction", faction_}, {"team", team_},
            {"reputation", reputation_}, {"relationships", relationships_}};
}

Json Progression::step(int frame, const Json& events, const Json& actions) {
    require(frame >= 0 && frame <= 3000, "invalid frame");
    bounded_array(events, 4096);
    bounded_array(actions, 256);
    std::vector<std::string> attempts;
    for (const auto& action : actions) {
        require(action.is_object() && action.contains("type") && action.at("type").is_string(), "invalid action");
        if (action.at("type") != "unlock_skill") continue;
        fields(action, {"type", "skill"});
        const auto skill = id(action.at("skill"));
        require(skillDefs_.contains(skill), "unknown skill target");
        attempts.push_back(skill);
    }
    Json signals = Json::array();
    for (const auto& event : events) for (const auto& grant : grants_) {
        if (!matches(grant, event)) continue;
        if (grant.at("once").get<bool>()) {
            const auto key = identity(grant, event);
            if (spent_.contains(key)) continue;
            require(spent_.size() < maxSpent, "once grant ledger limit reached");
            spent_.insert(key);
        }
        xp_ += std::min(maxXp - xp_, grant.at("xp").get<int>());
        while (static_cast<size_t>(level_) < thresholds_.size() && xp_ >= thresholds_[level_]) {
            ++level_;
            ++points_;
        }
        deltas(reputation_, grant, "reputation");
        deltas(relationships_, grant, "relationships");
        if (grant.contains("faction")) faction_ = grant.at("faction").get<std::string>();
        if (grant.contains("team")) team_ = grant.at("team").get<std::string>();
        if (grant.contains("perk")) perks_.insert(grant.at("perk").get<std::string>());
        signals.push_back({{"type", "progression_grant"}, {"id", grant.at("id")}});
    }
    for (const auto& key : attempts) {
        const auto& skill = skillDefs_.at(key);
        const auto cost = skill.at("cost").get<int>();
        const auto& requirements = skill.at("requires");
        const bool ready = std::all_of(requirements.begin(), requirements.end(), [&](const Json& ref) {
            return skills_.contains(ref.get<std::string>());
        });
        if (skills_.contains(key) || !ready || points_ < cost) {
            signals.push_back({{"type", "progression_skill_denied"}, {"skill", key},
                               {"reason", skills_.contains(key) ? "already_unlocked" :
                                          !ready ? "prerequisite" : "insufficient_points"}});
            continue;
        }
        skills_.insert(key);
        points_ -= cost;
        if (skill.contains("perk")) perks_.insert(skill.at("perk").get<std::string>());
        signals.push_back({{"type", "progression_skill_unlocked"}, {"skill", key}});
    }
    auto state = inspect();
    state["signals"] = std::move(signals);
    return state;
}
}
