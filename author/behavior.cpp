#include "author/behavior.hpp"
#include <algorithm>
#include <set>
#include <cmath>

namespace pixel::author {
namespace {
bool type(const Json& a,const Json& b) {return a.type()==b.type() || (a.is_number() && b.is_number());}
const Json& field(const Json& fields,const Json& state,std::string_view key) {
    if (!fields.contains(key)) throw Error("unknown blackboard variable: "+std::string(key),"/blackboard");
    if (!type(fields[key],state)) throw Error("blackboard value changed type","/blackboard/"+std::string(key));
    return fields[key];
}
bool predicate(const Json& test,const Json& vars) {
    const auto& value=field(vars,test.at("value"),test.at("var").get<std::string>());
    auto cmp=test.value("cmp",std::string("eq"));
    if (cmp=="eq") return value==test["value"];
    if (cmp=="ne") return value!=test["value"];
    if (cmp=="ge") return value.get<double>()>=test["value"].get<double>();
    return value.get<double>()<=test["value"].get<double>();
}
}
Behavior::Behavior(Json definition) {
    only(definition,{"initial","blackboard","states"},"/behavior");
    state=string(required(definition,"initial","/behavior"),"/behavior/initial");
    blackboard=required(definition,"blackboard","/behavior");
    if (!blackboard.is_object() || blackboard.size()>32) throw Error("invalid blackboard","/behavior/blackboard");
    for (const auto& value:blackboard)
        if (!value.is_boolean() && !value.is_number() && !value.is_string()) throw Error("blackboard only accepts scalar types","/behavior/blackboard");
    states=required(definition,"states","/behavior");
    if (!states.is_object() || !states.contains(state) || states.size()>64) throw Error("invalid behavior state map","/behavior/states");
    std::set<std::string> ids;
    for (const auto& [name,node]:states.items()) {
        only(node,{"clip","parent","transitions"},"/behavior/states");
        std::string key=name;
        std::set<std::string> ancestry;
        while (!key.empty()) {
            if (!states.contains(key) || !ancestry.insert(key).second) throw Error("missing or cyclic parent state","/behavior/states/"+name);
            key=states[key].value("parent",std::string{});
        }
        if (node.contains("clip")) string(node["clip"],"/behavior/states/clip");
        const auto transitions=node.value("transitions",Json::array());
        list(transitions,0,32,"/behavior/transitions");
        for (const auto& tr:transitions) {
            only(tr,{"id","to","priority","after","cooldown","if","set"},"/behavior/transitions");
            auto id=string(required(tr,"id","/behavior/transitions"),"/behavior/transitions/id");
            if (!ids.insert(id).second) throw Error("duplicate transition id","/behavior/transitions/id");
            auto to=string(required(tr,"to","/behavior/transitions"),"/behavior/transitions/to");
            if (!states.contains(to)) throw Error("unknown target state","/behavior/transitions/to");
            integer(tr.value("priority",Json(0)),-100,100,"/behavior/transitions/priority");
            integer(tr.value("after",Json(0)),0,3600,"/behavior/transitions/after");
            integer(tr.value("cooldown",Json(0)),0,3600,"/behavior/transitions/cooldown");
            auto conditions=tr.value("if",Json::array());
            list(conditions,0,32,"/behavior/transitions/if");
            for (const auto& cond:conditions) {
                only(cond,{"var","value","cmp"},"/behavior/transitions/if");
                const auto& value=field(blackboard,required(cond,"value","/behavior"),string(required(cond,"var","/behavior"),"/behavior"));
                auto cmp=cond.value("cmp",std::string("eq"));
                if (cmp!="eq" && cmp!="ne" && !((cmp=="ge" || cmp=="le") && value.is_number()))
                    throw Error("invalid typed comparison","/behavior/transitions/if");
            }
            auto changes=tr.value("set",Json::object());
            if (!changes.is_object()) throw Error("expected set map","/behavior/transitions/set");
            for (const auto& [k,v]:changes.items()) field(blackboard,v,k);
        }
    }
}
std::string Behavior::clip() const {
    auto current=state;
    while (!current.empty()) {
        auto& node=states[current];
        if (node.contains("clip")) return node["clip"].get<std::string>();
        current=node.value("parent",std::string{});
    }
    return {};
}
Json Behavior::step(int tick,const Json& direct) {
    for (const auto& [name,value]:direct.items()) {
        field(blackboard,value,name);
        blackboard[name]=value;
    }
    Json candidates=Json::array(), best;
    int bestPriority=-101;
    auto before=state, current=state;
    while (!current.empty()) {
        auto& node=states[current];
        for (const auto& tr:node.value("transitions",Json::array())) {
            auto id=tr["id"].get<std::string>();
            std::string why="eligible";
            if (tr["to"]==state) why="already_active";
            else if (tick-since<tr.value("after",0)) why="minimum_state_age";
            else if (last.contains(id) && tick-last.at(id)<tr.value("cooldown",0)) why="cooldown";
            else for (const auto& c:tr.value("if",Json::array())) if (!predicate(c,blackboard)) {why="predicate_false";break;}
            int priority=tr.value("priority",0);
            candidates.push_back({{"id",id},{"from",current},{"reason",why},{"priority",priority}});
            if (why=="eligible" && priority>bestPriority) {bestPriority=priority;best=tr;}
        }
        current=node.value("parent",std::string{});
    }
    if (!best.is_null()) {
        state=best["to"];
        since=tick;
        last[best["id"].get<std::string>()]=tick;
        if (best.contains("set"))
            for (const auto& [key,value]:best["set"].items()) blackboard[key]=value;
    }
    return {{"before",before},{"state",state},{"blackboard",blackboard},{"input",direct},
            {"candidates",candidates},{"decision",best.is_null()?Json(nullptr):best["id"]},{"entered",since}};
}

PilotBoard::PilotBoard(Json config) {
    only(config,{"moves","flash_ticks"},"/board");
    flash=integer(config.value("flash_ticks",Json(28)),1,240,"/board/flash_ticks");
    moves=required(config,"moves","/board");
    list(moves,0,512,"/board/moves");
    int previous=-1;
    for (const auto& m:moves) {
        only(m,{"tick","cell","use_token"},"/board/moves");
        int t=integer(required(m,"tick","/board/moves"),0,3599,"/board/moves/tick");
        if (t<=previous) throw Error("moves must advance in time","/board/moves/tick");
        previous=t;
        integer(required(m,"cell","/board/moves"),0,8,"/board/moves/cell");
        // Validate the optional flag without advancing match state.
        m.value("use_token",false);
    }
}
Json PilotBoard::tick(int tick) {
    now=tick;
    Json events=Json::array();
    if (next==moves.size() || moves[next]["tick"].get<int>()!=tick) return events;
    const auto& m=moves[next++];
    if (done) throw Error("move after match conclusion","/board/moves",{},tick);
    if (rail>=0) { cells.fill(0);rail=-1; }
    if (std::ranges::none_of(cells,[](int value){return value==0;})) cells.fill(0);
    int at=m["cell"];
    if (cells[at]) throw Error("move on occupied cell","/board/moves",{},tick);
    bool spend=m.value("use_token",false);
    if (spend && !token) throw Error("token not available","/board/moves",{},tick);
    if (spend) token=false;
    cells[at]=side;
    events.push_back({{"type","move"},{"cell",at},{"side",side}});
    constexpr std::array<std::array<int,3>,8> lines{{{0,1,2},{3,4,5},{6,7,8},{0,3,6},{1,4,7},{2,5,8},{0,4,8},{2,4,6}}};
    for (size_t i=0;i<lines.size();++i) {
        auto [a,b,c]=lines[i];
        if (cells[a]!=side || cells[b]!=side || cells[c]!=side) continue;
        rail=i;wonAt=tick;
        int hit=spend?4:3;
        int target=2-side;
        health[target]=std::max(0,health[target]-hit);
        done=health[target]==0;
        events.push_back({{"type","trinca"},{"side",side},{"cells",lines[i]}});
        events.push_back({{"type","impact"},{"damage",hit},{"remaining",health[target]}});
        if (done) events.push_back({{"type","result"},{"winner",side}});
        ++round;
        break;
    }
    if (rail<0 && std::ranges::none_of(cells,[](int n){return n==0;})) {
        ++ties;++round;
        events.push_back({{"type","tie"},{"count",ties}});
        if (ties%2==0) {token=true;events.push_back({{"type","token_earned"}});}
    }
    side=3-side;
    return events;
}
Json PilotBoard::report() const {
    return {{"rules","provisional-pilot-v1"},{"cells",cells},{"health",health},{"ties",ties},
            {"token",token},{"round",round},{"done",done}};
}
void PilotBoard::draw(Canvas& out,int bg,int mid,int ink) const {
    out.rect(14,37,132,112,bg);
    out.rect(19,41,120,2,mid);
    for (int i=0;i<9;++i) {
        int x=28+(i%3)*33,y=49+(i/3)*30;
        out.rect(x,y,28,25,mid);
        out.rect(x+1,y+1,26,23,bg);
        for (int j=-6;j<=6 && cells[i];++j) {
            if (cells[i]==1) {
                out.rect(x+13+j,y+12+j,2,2,ink);
                out.rect(x+13+j,y+12-j,2,2,ink);
            } else {
                int s=int(std::lround(std::sqrt(37-j*j)));
                out.rect(x+14-s,y+12+j,2,1,ink);
                out.rect(x+14+s,y+12+j,2,1,ink);
            }
        }
    }
    for (int i=0;i<2;++i) {
        out.rect(174,55+i*15,110,5,bg);
        out.rect(175,56+i*15,12*health[i],3,i==0?ink:mid);
        drawText(out,{174,49+i*15},i==0?"GUARDIAO":"CONSORCIO",ink);
    }
    if (rail>=0 && now-wonAt<flash) {
        out.rect(168,132,std::max(2,111-4*(now-wonAt)),2,ink);
        drawText(out,{171,139},"TRINCA",ink);
    }
    if (token) out.rect(128,134,8,7,ink);
    if (done) drawText(out,{174,85},"FIM DA PARTIDA",ink);
}
}
