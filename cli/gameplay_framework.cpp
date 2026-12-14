#include "core/scene.hpp"
#include "game/framework_checkpoint.hpp"
#include "game/framework_effects.hpp"
#include "game/framework_progression.hpp"
#include "game/framework_rules.hpp"
#include <charconv>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>

namespace pixel::game::framework {
namespace {
constexpr char usage[] =
    "Usage: engine gameplay-framework run PROFILE.json --project PROJECT --frames N [--input INPUT]\n"
    "Run an opt-in, deterministic local 2D Scene with native gameplay rules.\n"
    "Writes a versioned JSON report to stdout. Does not modify the project.\n";

void need(bool yes, const char* error) {
    if (!yes) throw std::runtime_error(error);
}

bool id(const Json& item) {
    if (!item.is_string()) return false;
    const auto& s=item.get_ref<const std::string&>();
    const auto alpha=[](char c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z');};
    if(s.empty() || s.size()>64 || !alpha(s.front())) return false;
    for(char c:s) if(!alpha(c) && !(c>='0'&&c<='9') && c!='-' && c!='_' && c!='.') return false;
    return true;
}

int number(const Json& item,int min,int max) {
    need(item.is_number_integer() &&
         (!item.is_number_unsigned() || item.get<unsigned long long>()<=static_cast<unsigned long long>(max)),
         "FRAMEWORK_SCHEMA: expected bounded integer");
    const auto value=item.get<long long>();
    need(value>=min && value<=max,"FRAMEWORK_SCHEMA: integer outside bounds");
    return static_cast<int>(value);
}
void exact(const Json& object,std::initializer_list<std::string_view> keys) {
    need(object.is_object() && object.size()==keys.size(),"FRAMEWORK_SCHEMA: wrong object shape");
    for(const auto key:keys) need(object.contains(key),"FRAMEWORK_SCHEMA: missing field or unknown key");
}
Json inputProfile(const std::filesystem::path& path) {
    need(std::filesystem::is_regular_file(std::filesystem::symlink_status(path)),
         "FRAMEWORK_PROFILE: regular profile file required");
    constexpr int cap=256*1024;
    std::ifstream stream(path,std::ios::binary);
    std::string input(cap+1,'\0');
    stream.read(input.data(),input.size());
    const auto n=stream.gcount();
    need(!stream.bad()&&n>0&&n<=cap,"FRAMEWORK_PROFILE: invalid profile read or size");
    input.resize(n);
    std::map<int,std::set<std::string>> seen;
    auto callback=[&](int depth,Json::parse_event_t event,Json& value) {
        need(depth<=30,"FRAMEWORK_PROFILE: excessive nesting");
        if(event==Json::parse_event_t::object_start) seen[depth].clear();
        if(event==Json::parse_event_t::object_end) seen.erase(depth);
        if(event==Json::parse_event_t::key)
            need(seen[depth-1].insert(value.get<std::string>()).second,"FRAMEWORK_PROFILE: duplicate JSON field");
        return true;
    };
    return Json::parse(input,callback);
}
Json pivot(const Scene& scene,int frame) {
    return scene.report(frame).at("entities").at(0).at("pivot");
}
// The base engine emits the loot type, not its placement. A stable
// previous/current snapshot diff disambiguates repeated items without
// changing the base engine's telemetry, replay format or saves.
void annotatePickups(const Scene& scene,int frame,Json& events,Json& pickupFlags) {
    std::vector<Json*> coins;
    for(auto& e:events) if(e.at("type")=="coin") coins.push_back(&e);
    if(coins.empty()) return;
    auto actual=scene.checkpoint(frame+1).at("pickups");
    need(actual.size()==pickupFlags.size(),"FRAMEWORK_PICKUP: scene placement count changed");
    std::size_t next=0;
    for(std::size_t i=0;i<actual.size();++i) {
        if(actual[i]==true && pickupFlags[i]==false) {
            need(next<coins.size(),"FRAMEWORK_PICKUP: event ledger mismatch");
            (*coins[next++])["instance"]="pickup-"+std::to_string(i);
        }
    }
    need(next==coins.size(),"FRAMEWORK_PICKUP: unbound pickup event");
    pickupFlags=std::move(actual);
}
std::string_view genre(const Genre value) {
    switch(value) {
    case Genre::platformer: return "platformer";
    case Genre::topdown: return "topdown-rpg";
    case Genre::rogue: return "roguelike";
    }
    throw std::runtime_error("FRAMEWORK_SCHEMA: unknown genre");
}

struct Commands { Json effects=Json::array(); Json progression=Json::array(); };

std::vector<Commands> commandTrack(const Json& profile,int frames) {
    const auto& rows=profile.at("commands");
    need(rows.is_array() && rows.size()<=256,"FRAMEWORK_COMMAND: command track limit");
    std::vector<Commands> schedule(static_cast<std::size_t>(frames));
    for(const auto& row:rows) {
        exact(row,{"frame","action"});
        const int frame=number(row.at("frame"),0,frames-1);
        const auto& action=row.at("action");
        need(action.is_object() && action.contains("type") && action.at("type").is_string(),"FRAMEWORK_COMMAND: action type required");
        const std::string type=action.at("type");
        if(type=="unlock_skill") {
            exact(action,{"type","skill"});
            need(id(action.at("skill")),"FRAMEWORK_COMMAND: invalid skill ID");
            schedule[frame].progression.push_back(action);
        } else if(type=="ability") {
            exact(action,{"type","id"});
            need(id(action.at("id")),"FRAMEWORK_COMMAND: invalid ability ID");
            schedule[frame].effects.push_back(action);
        } else if(type=="damage" || type=="heal") {
            exact(action,{"type","amount"});
            (void)number(action.at("amount"),1,1000000);
            schedule[frame].effects.push_back(action);
        } else need(false,"FRAMEWORK_COMMAND: unknown action type");
        need(schedule[frame].effects.size()+schedule[frame].progression.size()<=16,
             "FRAMEWORK_COMMAND: commands per frame limit");
    }
    const auto available=[&](std::string_view block,std::string_view table,const Json& name){
        const auto& items=profile.at(block).at(table);
        for(const auto& item:items) if(item.at("id")==name) return true;
        return false;
    };
    for(const auto& entry:schedule){
        for(const auto& action:entry.progression)
            need(available("progression","skills",action.at("skill")),"FRAMEWORK_COMMAND: unknown skill");
        for(const auto& action:entry.effects)
            if(action.at("type")=="ability")
                need(available("effects","abilities",action.at("id")),"FRAMEWORK_COMMAND: unknown ability");
    }
    return schedule;
}

Json run(const Json& profile,const Project& project,const std::vector<Input>& inputs,int frames) {
    exact(profile,{"version","id","controller","rules","effects","progression","commands"});
    (void)number(profile.at("version"),1,1);
    need(id(profile.at("id")),"FRAMEWORK_PROFILE: invalid profile ID");
    const auto& control=profile.at("controller");
    exact(control,{"id","pawn"});
    need(id(control.at("id")) && id(control.at("pawn")) && control.at("pawn")==project.player.id,
         "FRAMEWORK_CONTROLLER: controller must reference this project's native player pawn");
    Rules rules(profile.at("rules"));
    Effects effects(profile.at("effects"));
    Progression progression(profile.at("progression"));
    const auto schedule=commandTrack(profile,frames);
    Scene scene(project,false);
    Checkpoints checkpoints(scene);
    const auto first=pivot(scene,0);
    auto last=first;
    Json traces=Json::array(), priorEvents=Json::array();
    Json pickupFlags=scene.checkpoint(1).at("pickups");
    std::size_t traceBytes=0;
    Json rule=rules.inspect();
    int count=0;
    for(int frame=0;frame<frames;++frame) {
        const auto& command=schedule[frame];
        const bool down=rule.value("life_state",std::string("alive"))=="down";
        std::set<std::string> tags;
        for(const auto& e:priorEvents) tags.insert(e.at("type").get<std::string>());
        const auto beforeProgress=progression.inspect();
        for(const auto kind:{"skills","perks"}) {
            for(const auto& v:beforeProgress.at(kind)) tags.insert(v.get<std::string>());
        }
        const Json tag_list=tags;
        const auto oldMovement=effects.inspect().at("attributes").value("movement",1);
        const auto effect=effects.step(frame,down?Json::array():command.effects,tag_list);
        const bool defeated=effect.at("vitality").at("defeated").get<bool>();
        const auto movement=effect.at("attributes").value("movement",1);
        Input input=inputs.at(static_cast<std::size_t>(frame));
        const bool blocked=movement<=0;
        if(blocked) input.left=input.right=input.up=input.down=input.jump=false;
        Json observed=Json::array();
        bool stepped=false;
        if(!down&&!defeated) {
            scene.step(frame,input);
            const auto report=scene.report(frame);
            observed=report.at("events");
            annotatePickups(scene,frame,observed,pickupFlags);
            last=report.at("entities").at(0).at("pivot");
            stepped=true;
        }
        const auto prog=progression.step(frame,observed,down||defeated?Json::array():command.progression);
        rule=rules.step(frame,observed,effect.at("vitality"));
        if(rule.at("checkpoint")==true && stepped) checkpoints.capture(scene,frame);
        const auto preRestore=last;
        if(rule.at("respawn")==true) {
            checkpoints.restore(scene);
            effects.respawn();
            pickupFlags=scene.checkpoint(frame+1).at("pickups");
            last=pivot(scene,frame);
        }
        count=frame+1;
        const auto lv=rule.at("phase").get<std::string>();
        if(!observed.empty() || !command.effects.empty() || !command.progression.empty() ||
           rule.at("checkpoint")==true || rule.at("respawn")==true || lv!="running" ||
           (oldMovement<=0)!=blocked || !effect.at("signals").empty()) {
            Json trace={{"frame",frame},{"engine",observed},{"rules",rule},{"effects",effect},
                              {"progression",prog},{"pivot",last},{"pre_restore_pivot",preRestore},
                              {"movement_blocked",blocked},{"scene_stepped",stepped}};
            traceBytes+=trace.dump().size();
            need(traceBytes<=12*1024*1024,"FRAMEWORK_LIMIT: trace byte bound");
            traces.push_back(std::move(trace));
            need(traces.size()<=3000,"FRAMEWORK_LIMIT: trace bound");
        }
        priorEvents=std::move(observed);
        if(lv!="running") break;
    }
    return {{"schema","mossrail.gameplay-framework/v1"},{"profile",profile.at("id")},
            {"controller",control.at("id")},{"pawn",project.player.id},{"genre",genre(project.genre)},
            {"rules",rules.inspect()},{"effects",effects.inspect()},{"progression",progression.inspect()},
            {"checkpoints",checkpoints.inspect()},{"events",traces},{"initial_pivot",first},
            {"final_pivot",last},{"processed_frames",count}};
}
}

int frameworkMain(int argc,char** argv) {
    if(argc==2 || (argc==3 && std::string_view(argv[2])=="--help")) {
        std::cout<<usage;
        return 0;
    }
    need(argc>=8 && std::string_view(argv[2])=="run","FRAMEWORK_USAGE: use gameplay-framework --help");
    std::map<std::string,std::string> options;
    for(int index=4;index<argc;index+=2) {
        need(index+1<argc,"FRAMEWORK_USAGE: missing option value");
        const std::string opt=argv[index];
        need(opt=="--project" || opt=="--input" || opt=="--frames","FRAMEWORK_USAGE: unknown option");
        const std::string value=argv[index+1];
        need(!value.empty()&&!value.starts_with("--")&&options.emplace(opt,value).second,
             "FRAMEWORK_USAGE: invalid or duplicate option value");
    }
    need(options.contains("--project")&&options.contains("--frames"),"FRAMEWORK_USAGE: project and frames are required");
    const auto& count=options.at("--frames");
    int frames=0;
    const auto result=std::from_chars(count.data(),count.data()+count.size(),frames);
    need(result.ec==std::errc()&&result.ptr==count.data()+count.size()&&frames>=1&&frames<=3000,
         "FRAMEWORK_USAGE: frames must be 1..3000");
    const auto profile=inputProfile(argv[3]);
    const auto project=loadProject(options.at("--project"));
    const auto inputs=loadInput(options.contains("--input")?options.at("--input"):"",frames);
    const auto output=run(profile,project,inputs,frames).dump();
    need(output.size()<=16*1024*1024,"FRAMEWORK_LIMIT: report size");
    std::cout<<output<<'\n';
    return 0;
}
}
