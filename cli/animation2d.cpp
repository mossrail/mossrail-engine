#include "author/animation2d_motion.hpp"
#include "author/animation2d_preview.hpp"
#include "author/rig.hpp"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <map>
#include <set>
#include <string_view>

namespace pixel::author::animation2d {
namespace {
constexpr char usage[] =
 "Usage: engine animation-2d sample PROFILE.json --rig RIG.json [--target-rig RIG.json]\n"
 "       [--palette SCENE.json --out NEW_DIR]\n"
 "Sample native 2D animation clips, transitions, layers, retarget and IK.\n";
void need(bool ok,const char* message) {
    if (!ok) throw Error(message,"/animation-2d");
}
bool keys(const Json& doc,std::initializer_list<std::string_view> fields) {
    if (!doc.is_object() || doc.size()>fields.size()) return false;
    for(const auto& [key,value]:doc.items()) {
        (void)value;
        if(std::find(fields.begin(),fields.end(),key)==fields.end()) return false;
    }
    return true;
}
int integer(const Json& j,int low,int high) {
    need(j.is_number_integer() && (!j.is_number_unsigned()||j.get<unsigned long long>()<=static_cast<unsigned long long>(high)),
         "animation value must be a bounded integer");
    const auto n=j.get<long long>();
    need(n>=low&&n<=high,"animation integer out of range");
    return static_cast<int>(n);
}
double real(const Json& j,double low,double high) {
    need(j.is_number(),"animation value must be finite numeric");
    const auto n=j.get<double>();
    need(std::isfinite(n)&&n>=low&&n<=high,"animation number out of range");
    return n;
}
std::string label(const Json& j) {
    need(j.is_string(),"animation clip or bone name must be a string");
    const auto s=j.get<std::string>();
    need(!s.empty()&&s.size()<=64,"animation clip or bone name is invalid");
    return s;
}
Json input(const Path& file,size_t limit) {
    auto bytes=readBytes(file,limit);
    std::map<int,std::set<std::string>> seen;
    auto guard=[&](int depth,Json::parse_event_t event,Json& j){
        need(depth<=30,"animation profile exceeds maximum nesting");
        if(event==Json::parse_event_t::object_start)seen[depth].clear();
        if(event==Json::parse_event_t::object_end)seen.erase(depth);
        if(event==Json::parse_event_t::key)
            need(seen[depth-1].insert(j.get<std::string>()).second,"duplicate animation profile field");
        return true;
    };
    return Json::parse(bytes.begin(),bytes.end(),guard);
}
Palette previewPalette(const Path& file) {
    const auto doc=input(file,1024*1024);
    const auto& colors=doc.is_array()?doc:doc.at("palette");
    need(colors.is_array()&&!colors.empty()&&colors.size()<=64,"provide 1 to 64 palette colors");
    Palette palette;
    for(const auto& value:colors) {
        const auto p=color(label(value));
        const Rgb rgb{p.r,p.g,p.b};
        need(p.a==255&&std::find(palette.colors.begin(),palette.colors.end(),rgb)==palette.colors.end(),
             "preview palette must contain unique opaque colors");
        palette.colors.push_back(rgb);
    }
    palette.build();
    return palette;
}
Vec vector(const Json& doc) {
    need(doc.is_array()&&doc.size()==2,"origin must have two numeric coordinates");
    return {real(doc[0],-32768,32768),real(doc[1],-32768,32768)};
}
struct EventState {
    std::map<std::string,int> previous;
    std::set<std::pair<std::string,std::string>> once;
    Json read(const Rig& rig,const std::vector<MotionSample>& samples) {
        Json result=Json::array();
        std::map<std::string,int> thisFrame;
        std::set<std::pair<std::string,std::string>> emitted;
        // If a clip appears on both sides of a fade, take its dominant
        // playback cursor for cues rather than firing the same clip twice.
        std::map<std::string,const MotionSample*> dominant;
        for(const auto& sample:samples) {
            if(sample.weight<=0)continue;
            auto [found,added]=dominant.emplace(sample.clip,&sample);
            if(!added&&sample.weight>found->second->weight)found->second=&sample;
        }
        for(const auto& [clip,selected]:dominant) {
            (void)clip;
            const auto& s=*selected;
            const auto& definition=rig.clip(s.clip);
            const int duration=definition.at("ticks").get<int>();
            const bool loop=definition.value("loop",false);
            const int cursor=loop?s.tick%duration:std::min(duration-1,s.tick);
            const int clock=loop?s.tick:cursor;
            thisFrame.insert_or_assign(s.clip,clock);
            if(previous.contains(s.clip)&&previous.at(s.clip)==clock)continue;
            for(const auto& event:definition.value("events",Json::array())) {
                if(event.at("tick")!=cursor) continue;
                const auto key=std::pair(s.clip,event.at("id").get<std::string>());
                if(emitted.contains(key))continue;
                if(event.value("once",false)&&!once.insert(key).second)continue;
                result.push_back({{"clip",s.clip},{"cursor",cursor},{"event",event}});
                emitted.insert(key);
            }
        }
        previous=std::move(thisFrame);
        return result;
    }
};
Json evaluate(const Json& profile,const Rig& source,const Rig* target,
              const Palette* palette,const Path& out) {
    need(keys(profile,{"version","motion","frames","retarget","preview","onion"})&&profile.size()==6,
         "animation profile v1 requires motion, frames, retarget, preview and onion");
    (void)integer(profile.at("version"),1,1);
    MotionPlan plan(profile.at("motion"));
    for(const auto& name:plan.clips()) (void)source.clip(name);
    const auto& rows=profile.at("frames");
    need(rows.is_array()&&!rows.empty()&&rows.size()<=360,"animation needs 1 to 360 frame samples");
    const auto& mapping=profile.at("retarget");
    need(target?mapping.is_object():mapping.is_null(),"retarget map and target rig must be supplied together");
    const auto& preview=profile.at("preview");
    need(preview.is_array()&&preview.size()<=32,"preview supports up to 32 frame indexes");
    need(profile.at("onion").is_boolean(),"onion flag must be Boolean");
    std::vector<int> requested;
    std::set<int> unique;
    for(const auto& j:preview) {
        const int i=integer(j,0,static_cast<int>(rows.size())-1);
        need(unique.insert(i).second,"preview index duplicated");
        requested.push_back(i);
    }
    const bool onion=profile.at("onion");
    need(!palette||!requested.empty(),"output requires at least one preview frame");
    Json reports=Json::array();
    std::size_t reportBytes=0;
    std::vector<RigPose> poses;
    poses.reserve(rows.size());
    EventState events;
    const Rig& finalRig=target?*target:source;
    const auto noList=Json::array();
    for(std::size_t index=0;index<rows.size();++index) {
        const auto& f=rows[index];
        need(keys(f,{"parameters","origin","layers","ik"})&&f.contains("parameters"),"invalid animation frame");
        auto origin=vector(f.value("origin",Json::array({160,90})));
        const auto sample=plan.step(static_cast<int>(index),f.at("parameters"));
        std::vector<std::pair<RigPose,double>> mix;
        Json sampleRows=Json::array();
        for(const auto& s:sample) {
            mix.emplace_back(source.pose(s.clip,s.tick,origin),s.weight);
            sampleRows.push_back({{"clip",s.clip},{"tick",s.tick},{"weight",s.weight}});
        }
        auto pose=source.blend(mix);
        const auto layers=f.value("layers",noList);
        need(layers.is_array()&&layers.size()<=4,"animation supports up to 4 overlays");
        for(const auto& layer:layers) {
            need(keys(layer,{"clip","tick","weight","mask","additive"})&&layer.size()==5,
                 "invalid animation layer");
            const auto& mask=layer.at("mask");
            need(mask.is_array()&&mask.size()<=32&&layer.at("additive").is_boolean(),"invalid layer mask or blend mode");
            std::vector<std::string> bones;
            for(const auto& bone:mask)bones.push_back(label(bone));
            auto overlay=source.pose(label(layer.at("clip")),integer(layer.at("tick"),0,3600),origin);
            pose=source.layer(pose,overlay,real(layer.at("weight"),0,1),bones,layer.at("additive"));
        }
        if(target) pose=target->retarget(source,pose,mapping,origin);
        pose=finalRig.applyIk(pose,f.value("ik",noList));
        auto declared=events.read(source,sample);
        Json report={{"frame",index},{"samples",std::move(sampleRows)},
                     {"pose",finalRig.report(pose)},{"events",std::move(declared)},{"motion",plan.inspect()}};
        reportBytes+=report.dump().size();
        need(reportBytes<=8*1024*1024,"animation report exceeds byte limit");
        reports.push_back(std::move(report));
        poses.push_back(std::move(pose));
    }
    Json result={{"ok",true},{"schema","mossrail.animation-2d/v1"},{"frames",std::move(reports)}};
    if(palette) {
        bundle(out,[&](const Path& directory) {
            result["preview"]=writePreview(directory,finalRig,*palette,poses,requested,onion);
            atomicFile(directory/"animation.json",result.dump(2)+"\n");
        });
    }
    return result;
}
}
int animationMain(int argc,char** argv) {
    if(argc==2||(argc==3&&std::string_view(argv[2])=="--help")) {
        std::cout<<usage;return 0;
    }
    need(argc>=6&&std::string_view(argv[2])=="sample","use animation-2d --help");
    std::map<std::string,Path> opts;
    for(int i=4;i<argc;i+=2) {
        const std::string name=argv[i];
        need(i+1<argc&&(name=="--rig"||name=="--target-rig"||name=="--palette"||name=="--out"),
             "unknown animation CLI option or missing value");
        const std::string val=argv[i+1];
        need(!val.empty()&&!val.starts_with("--")&&opts.emplace(name,val).second,"invalid duplicate animation option");
    }
    need(opts.contains("--rig")&&opts.contains("--palette")==opts.contains("--out"),
         "rig is required; palette and output are paired");
    const Rig source(opts.at("--rig"));
    const auto profile=input(argv[3],1024*1024);
    std::optional<Rig> target;
    std::optional<Palette> palette;
    if(opts.contains("--target-rig"))target.emplace(opts.at("--target-rig"));
    if(opts.contains("--palette"))palette=previewPalette(opts.at("--palette"));
    const auto result=evaluate(profile,source,target?&*target:nullptr,
                               palette?&*palette:nullptr,opts.contains("--out")?opts.at("--out"):Path{});
    std::cout<<result.dump()<<'\n';
    return 0;
}
}
