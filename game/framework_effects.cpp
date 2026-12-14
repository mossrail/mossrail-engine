#include "game/framework_effects.hpp"

#include <algorithm>
#include <cstdint>
#include <initializer_list>
#include <set>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace pixel::game::framework {
namespace {
constexpr int Limit = 1'000'000, Ticks = 3000;
constexpr std::size_t MaxRows = 64, MaxTags = 512;

[[noreturn]] void invalid(std::string_view message){
    throw std::invalid_argument("gameplay-framework effects: " + std::string(message));
}
void need(bool condition,std::string_view message){
    if(!condition) invalid(message);
}
void exact(const Json& row,std::initializer_list<std::string_view> keys){
    need(row.is_object() && row.size()==keys.size(),"Unexpected or missing effect fields.");
    for(const auto key:keys) need(row.contains(key),"Unexpected or missing effect fields.");
}
bool letter(char c){
    return (c>='A' && c<='Z') || (c>='a' && c<='z') || (c>='0' && c<='9');
}
bool name(std::string_view value){
    return !value.empty() && value.size()<=64 && letter(value.front()) &&
        std::ranges::all_of(value,[](char c){return letter(c) || c=='_' || c=='-' || c=='.' || c==':';});
}
std::string symbol(const Json& value){
    need(value.is_string(),"Expected a symbolic effect identifier.");
    auto id=value.get<std::string>();
    need(name(id),"Invalid effect identifier.");
    return id;
}
int integer(const Json& raw,int low,int high){
    need(raw.is_number_integer(),"Expected a bounded integer effect value.");
    if(raw.is_number_unsigned()){
        const auto x=raw.get<std::uint64_t>();
        need(x<=static_cast<std::uint64_t>(high) && (low<0 || x>=static_cast<std::uint64_t>(low)),
             "Effect integer is out of range.");
        return static_cast<int>(x);
    }
    const auto x=raw.get<std::int64_t>();
    need(x>=low && x<=high,"Effect integer is out of range.");
    return static_cast<int>(x);
}
void list(const Json& value,std::size_t max){
    need(value.is_array() && value.size()<=max,"Invalid effect array or size limit exceeded.");
}
struct Action {
    std::string type, id;
    int amount{};
};
}

Effects::Effects(const Json& config){
    exact(config,{"attributes","statuses","abilities"});
    const auto& attributeConfig=config.at("attributes");
    need(attributeConfig.is_object() && !attributeConfig.empty() && attributeConfig.size()<=MaxRows &&
         attributeConfig.contains("max_health"),"Effects need bounded attributes including max_health.");
    for(const auto& [id,value]:attributeConfig.items()){
        need(name(id) && id!="health","Invalid or reserved effect attribute.");
        baseline_.emplace(id,integer(value,id=="max_health"?1:0,Limit));
    }
    attributes_=baseline_;
    health_=baseline_.at("max_health");

    const auto& statusConfig=config.at("statuses");
    list(statusConfig,MaxRows);
    for(const auto& row:statusConfig){
        exact(row,{"id","duration_frames","modifiers"});
        auto id=symbol(row.at("id"));
        const auto& modifiers=row.at("modifiers");
        need(modifiers.is_object() && !modifiers.empty() && modifiers.size()<=MaxRows,
             "Status requires a bounded nonempty modifier map.");
        Status status{integer(row.at("duration_frames"),1,Ticks),{}};
        for(const auto& [attribute,value]:modifiers.items()){
            need(attributes_.contains(attribute),"Status references an unknown attribute.");
            status.modifiers.emplace(attribute,integer(value,-Limit,Limit));
        }
        need(statuses_.emplace(std::move(id),std::move(status)).second,"Duplicate status identifier.");
    }

    const auto& abilityConfig=config.at("abilities");
    list(abilityConfig,MaxRows);
    for(const auto& row:abilityConfig){
        exact(row,{"id","cooldown_frames","cost","required_tags","status","heal"});
        auto id=symbol(row.at("id"));
        Ability ability;
        ability.cooldown=integer(row.at("cooldown_frames"),0,Ticks);
        ability.heal=integer(row.at("heal"),0,Limit);
        const auto& cost=row.at("cost");
        if(!cost.is_null()){
            exact(cost,{"attribute","amount"});
            auto attribute=symbol(cost.at("attribute"));
            need(attribute!="max_health" && attributes_.contains(attribute),
                 "Ability cost references a nonspendable attribute.");
            ability.cost=Cost{std::move(attribute),integer(cost.at("amount"),1,Limit)};
        }
        const auto& status=row.at("status");
        if(!status.is_null()){
            auto statusId=symbol(status);
            need(statuses_.contains(statusId),"Ability references an unknown status.");
            ability.status=std::move(statusId);
        }
        const auto& tags=row.at("required_tags");
        list(tags,MaxRows);
        std::set<std::string> unique;
        for(const auto& value:tags){
            auto tag=symbol(value);
            need(unique.insert(tag).second,"Duplicate required ability tag.");
            ability.tags.push_back(std::move(tag));
        }
        need(abilities_.emplace(std::move(id),std::move(ability)).second,"Duplicate ability identifier.");
    }
}

Effects::Values Effects::effective() const{
    std::map<std::string,std::int64_t> result(attributes_.begin(),attributes_.end());
    for(const auto& [id,expiry]:active_){
        if(expiry<=lastFrame_) continue;
        for(const auto& [attribute,delta]:statuses_.at(id).modifiers) result.at(attribute)+=delta;
    }
    Values bounded;
    for(const auto& [id,value]:result)
        bounded.emplace(id,static_cast<int>(std::clamp<std::int64_t>(value,id=="max_health"?1:0,Limit)));
    return bounded;
}

void Effects::clampHealth(){
    health_=std::min(health_,effective().at("max_health"));
}

void Effects::respawn(){
    attributes_=baseline_;
    active_.clear();
    cooldowns_.clear();
    health_=baseline_.at("max_health");
}

Json Effects::inspect() const{
    const auto values=effective();
    Json active=Json::array(), cooldowns=Json::object();
    for(const auto& [id,expiry]:active_)
        if(expiry>lastFrame_) active.push_back({{"id",id},{"expires_frame",expiry},{"remaining_frames",expiry-lastFrame_}});
    for(const auto& [id,expiry]:cooldowns_)
        if(expiry>lastFrame_) cooldowns[id]=expiry-lastFrame_;
    return {{"vitality",{{"defeated",health_==0},{"health",health_},{"max_health",values.at("max_health")}}},
            {"attributes",values},{"statuses",active},{"cooldowns",cooldowns}};
}

Json Effects::step(int frame,const Json& actions,const Json& tags){
    need(frame>=0 && frame<Ticks && frame>lastFrame_,"Effects require increasing native frame indices.");
    list(actions,256);
    list(tags,MaxTags);
    std::set<std::string> available;
    for(const auto& tag:tags) available.insert(symbol(tag));
    std::vector<Action> validated;
    validated.reserve(actions.size());
    for(const auto& row:actions){
        need(row.is_object() && row.contains("type"),"Expected a typed effect action.");
        const auto type=symbol(row.at("type"));
        if(type=="ability"){
            exact(row,{"type","id"});
            auto id=symbol(row.at("id"));
            need(abilities_.contains(id),"Action references an unknown ability.");
            validated.push_back({type,std::move(id),0});
        }else{
            need(type=="damage" || type=="heal","Unsupported effect action.");
            exact(row,{"type","amount"});
            validated.push_back({type,{},integer(row.at("amount"),1,Limit)});
        }
    }

    lastFrame_=frame;
    Json signals=Json::array();
    for(auto it=active_.begin();it!=active_.end();){
        if(it->second<=frame){
            signals.push_back({{"type","status_expired"},{"id",it->first}});
            it=active_.erase(it);
        }else ++it;
    }
    for(auto it=cooldowns_.begin();it!=cooldowns_.end();)
        if(it->second<=frame) it=cooldowns_.erase(it); else ++it;
    clampHealth();

    const auto heal=[&](int amount){
        const auto before=health_;
        health_=std::min(health_+amount,effective().at("max_health"));
        if(health_>before) signals.push_back({{"type","heal"},{"amount",health_-before}});
    };
    for(const auto& action:validated){
        if(action.type=="ability"){
            const auto& ability=abilities_.at(action.id);
            const auto denied=[&](std::string_view reason){
                signals.push_back({{"type","ability_denied"},{"id",action.id},{"reason",reason}});
            };
            if(!health_){denied("defeated");continue;}
            if(cooldowns_.contains(action.id)){denied("cooldown");continue;}
            if(!std::ranges::all_of(ability.tags,[&](const auto& tag){return available.contains(tag);})){
                denied("missing_tag");continue;
            }
            if(ability.cost){
                const auto& [attribute,amount]=*ability.cost;
                if(attributes_.at(attribute)<amount || effective().at(attribute)<amount){
                    denied("cost");continue;
                }
                attributes_.at(attribute)-=amount;
            }
            if(ability.cooldown) cooldowns_[action.id]=frame+ability.cooldown;
            signals.push_back({{"type","ability_used"},{"id",action.id}});
            if(ability.status){
                const auto& id=*ability.status;
                active_[id]=frame+statuses_.at(id).duration;
                clampHealth();
                signals.push_back({{"type","status_applied"},{"id",id},{"expires_frame",active_.at(id)}});
            }
            if(ability.heal) heal(ability.heal);
        }else if(health_ && action.type=="damage"){
            const auto damage=std::min(action.amount,health_);
            health_-=damage;
            signals.push_back({{"type","damage"},{"amount",damage}});
            if(!health_) signals.push_back({{"type","defeated"}});
        }else if(health_ && action.type=="heal") heal(action.amount);
    }

    auto result=inspect();
    result["signals"]=signals;
    return result;
}

}
