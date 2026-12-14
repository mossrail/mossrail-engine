#include "author/behavior.hpp"
#include "author/workshop_driver.hpp"
#include "author/mix.hpp"
#include "author/composition.hpp"
#include "author/ui.hpp"
#include "author/font.hpp"
#include "author/production.hpp"
#include "core/scene.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <set>
#include <sstream>

namespace pixel::author {
namespace {
using Keys=Json;
const Json empty=Json::array();

std::string frameFile(int tick) {
    std::ostringstream name;
    name<<"frame-"<<std::setw(5)<<std::setfill('0')<<tick<<".png";
    return name.str();
}
Vec vector(const Json& value,std::string_view path) {
    list(value,2,2,path);
    return {real(value[0],-8192,8192,path),real(value[1],-8192,8192,path)};
}
Keys track(const Json& node,int ticks,std::string_view path,std::initializer_list<std::string_view> fields) {
    list(node,0,512,path);
    int previous=-1;
    for (const auto& key:node) {
        int t=integer(required(key,"tick",path),0,ticks-1,path);
        if (t<=previous) throw Error("keys must be strictly increasing",std::string(path));
        previous=t;
        auto curve=key.value("curve",std::string("linear"));
        if (curve!="step" && curve!="linear" && curve!="ease") throw Error("unknown curve",std::string(path));
        for (const auto& [name,value]:key.items())
            if (name!="tick" && name!="curve" && std::ranges::find(fields,name)==fields.end())
                throw Error("unknown track property: "+name,std::string(path));
    }
    return node;
}
struct SpriteLayer {
    Sprite sprite;
    Point at;
    Vec scroll;
    int order{},amplitude{};
    bool repeat{};
    double fog{};
    Json keys;
    int material{};
};
struct DirectedActor {
    std::string id,clip;
    std::shared_ptr<Rig> rig;
    Vec at;
    std::optional<Behavior> behavior;
    Json keys,inputs,eventInputs;
    std::string active;
    std::set<std::string> fired;
    int order{},age{},previousCursor{-1},material{};
    bool contactShadow{};
    Vec shadowOffset{};
};
struct Current {Region area; Vec flow;};
struct Water {
    Region body;
    Vec flow;
    Rows mask;
    std::vector<Region> obstacles;
    std::vector<Current> currents;
    int depth{},foam{},rate{};
    Point source;
    bool reflection{};
};
struct Foam {Vec at;int life{};size_t water{};};
bool contains(Region r,int x,int y) {return x>=r.x && y>=r.y && x<r.x+r.w && y<r.y+r.h;}
class Stage {
public:
    Stage(const Path& path,int requested,bool live=false);
    Palette palette;
    int ticks,scale,capture,seed;
    int background{},ink{},fog{};
    std::string_view kind() const {return (replay||workshop)?"gameplay":board?"gameplay_pilot":"directed_scene";}
    Canvas step(int tick,bool debug,std::string_view action={});
    auto latestAudio() const {return mix->latest();}
    Json state;
    Json finalize(const Path& output) const {return mix->write(output);}
    Json dependencies=Json::array();
    std::unique_ptr<Composition> composition;
    bool reducedMotion{};
private:
    Json camera,mixTrack,dialogue,effects;
    std::unique_ptr<Project> project;
    std::unique_ptr<Scene> replay;
    std::unique_ptr<WorkshopDriver> workshop;
    bool workshopFollow{},workshopExact{};
    Json eventDialogue=Json::object(), activeDialogue;
    std::vector<Input> inputs;
    std::unique_ptr<ProductionMix> mix;
    std::unique_ptr<BitmapFont> font;
    std::unique_ptr<Interface> dialogueInterface;
    std::string dialogueView;
    int shown{},lastDialogue{-1};
    bool pausedDialogue{},skipDialogue{};
    std::vector<SpriteLayer> layers;
    std::vector<DirectedActor> actors;
    std::optional<PilotBoard> board;
    std::vector<Water> water;
    std::vector<Foam> foam;
    std::vector<std::pair<Vec,int>> sparks;
    Random rng{1};
    int boardColor{},boardAccent{};
    Json cues;
    std::vector<int> replayMaterials;
    bool replayShadow{};
    std::vector<int16_t> replayAudio;
    size_t dIndex{};
    void openEventDialogue(std::string_view key,int tick,Json& markers);
    void layer(Canvas& canvas,const SpriteLayer& layer,Point camera,int tick) const;
    void waterLayer(Canvas& canvas,Point camera,int tick);
};
Stage::Stage(const Path& path,int requested,bool live) {
    const auto data=readJson(path);
    only(data,{"version","ticks","scale","capture","seed","palette","background","fog","ink","camera","layers",
               "actors","prefabs","dialogue","font","effects","water","audio","mix","board","replay","event_cues","composition","reduced_motion","dialogue_ui","workshop"},"");
    integer(required(data,"version",""),1,1,"/version");
    ticks=integer(required(data,"ticks",""),1,3600,"/ticks");
    if (requested>=ticks) throw Error("seek tick is outside the timeline","/ticks",{},requested);
    scale=integer(data.value("scale",Json(3)),1,4,"/scale");
    capture=integer(data.value("capture",Json(60)),1,600,"/capture");
    seed=integer(data.value("seed",Json(1)),0,INT32_MAX,"/seed");
    rng=Random(uint32_t(seed)^0xc590c655u);
    auto root=path.parent_path();
    dependencies.push_back({{"file",path.filename().string()},{"sha256",hash(readBytes(path))}});
    if(live&&!data.contains("workshop")) throw Error("live scene requires a workshop stage","/workshop");
    if (data.contains("replay")) {
        auto& ref=data["replay"];
        only(ref,{"project","input","materials","contact_shadow"},"/replay");
        auto game=dependencyPath(root,string(required(ref,"project","/replay"),"/replay/project"));
        auto script=ref.contains("input")?dependencyPath(root,string(ref["input"],"/replay/input")):Path{};
        project=std::make_unique<Project>(loadProject(game));
        palette=project->palette;
        replay=std::make_unique<Scene>(*project);
        inputs=loadInput(script,ticks);
        auto gamePath=std::filesystem::is_directory(game)?game/(std::filesystem::exists(game/"project.json")?"project.json":"project.toml"):game;
        dependencies.push_back({{"kind","gameplay_project"},{"file",ref["project"]},{"sha256",hash(readBytes(gamePath))}});
        if (std::filesystem::is_directory(game)) {
            std::vector<Path> assets;
            for (const auto& entry:std::filesystem::recursive_directory_iterator(game)) {
                if (entry.is_regular_file()) assets.push_back(entry.path());
                if (assets.size()>256) throw Error("replay has more than 256 source files","/replay/project");
            }
            std::ranges::sort(assets);
            uintmax_t bytes=0;
            for (const auto& asset:assets) {
                bytes+=std::filesystem::file_size(asset);
                if (bytes>64*1024*1024) throw Error("replay dependency budget exceeds 64 MiB","/replay/project");
                dependencies.push_back({{"kind","gameplay_asset"},{"file",asset.lexically_relative(game).generic_string()},
                                        {"sha256",hash(readBytes(asset))}});
            }
        }
        if (!script.empty()) dependencies.push_back({{"kind","input"},{"file",ref["input"]},{"sha256",hash(readBytes(script))}});
    } else {
        const auto& table=required(data,"palette","");
        list(table,16,64,"/palette");
        if (table.size()!=16 && table.size()!=32 && table.size()!=64) throw Error("scene needs 16, 32 or 64 palette colors","/palette");
        for (auto& value:table) {
            auto c=color(string(value,"/palette"));
            Rgb rgb{c.r,c.g,c.b};
            if (c.a!=255 || std::ranges::find(palette.colors,rgb)!=palette.colors.end()) throw Error("scene palette must be unique and opaque","/palette");
            palette.colors.push_back(rgb);
        }
        palette.build();
    }
    if(data.contains("workshop")) {
        if(replay||data.contains("composition")||data.contains("board")) throw Error("workshop is exclusive with legacy replay, composition and pilot board","/workshop");
        const auto& ref=data.at("workshop");
        only(ref,{"world","input","camera","palette_mode","dialogue_events"},"/workshop");
        auto mode=ref.value("palette_mode",std::string("exact"));
        if(mode!="exact"&&mode!="nearest") throw Error("workshop palette_mode expects exact or nearest","/workshop/palette_mode");
        workshopExact=mode=="exact";
        auto cameraMode=ref.value("camera",std::string("follow"));
        if(cameraMode!="follow"&&cameraMode!="authored") throw Error("workshop camera expects follow or authored","/workshop/camera");
        if(cameraMode=="follow"&&data.contains("camera")&&!data.at("camera").empty()) throw Error("camera track requires authored workshop camera mode","/camera");
        workshopFollow=cameraMode=="follow";
        workshop=std::make_unique<WorkshopDriver>(
            dependencyPath(root,string(ref.at("world"),"/workshop/world")),
            live?Path{}:dependencyPath(root,string(ref.at("input"),"/workshop/input")),ticks);
        for(const auto& dep:workshop->dependencies()) dependencies.push_back(dep);
        eventDialogue=ref.value("dialogue_events",Json::object());
        if(!eventDialogue.is_object()||eventDialogue.size()>32) throw Error("expected up to 32 event dialogue bindings","/workshop/dialogue_events");
        for(const auto& [key,value]:eventDialogue.items()) {
            auto ptr="/workshop/dialogue_events/"+key;
            only(value,{"speaker","text","ticks","reveal","cue","choices"},ptr);
            if(characterCount(string(value.at("text"),ptr+"/text"))>160) throw Error("dialogue exceeds 160 Unicode scalars",ptr+"/text");
            integer(value.at("ticks"),1,600,ptr+"/ticks");
            if(value.contains("speaker")) string(value.at("speaker"),ptr+"/speaker");
            if(value.contains("cue")) string(value.at("cue"),ptr+"/cue");
            if(value.contains("reveal")) integer(value.at("reveal"),0,12,ptr+"/reveal");
            if(value.contains("choices")) {
                if(!data.contains("dialogue_ui")) throw Error("choice dialogue requires a UI view",ptr+"/choices");
                list(value.at("choices"),1,4,ptr+"/choices");
                std::set<std::string> signals;
                for(const auto& choice:value.at("choices")) {
                    only(choice,{"label","signal","next"},ptr+"/choices");
                    auto label=string(choice.at("label"),ptr+"/choices/label");
                    if(characterCount(label)>72) throw Error("choice label exceeds 72 scalars",ptr+"/choices/label");
                    auto signal=string(choice.at("signal"),ptr+"/choices/signal");
                    if(!signals.insert(signal).second) throw Error("duplicate choice signal",ptr+"/choices/signal");
                    if(choice.contains("next")) {
                        auto next=string(choice.at("next"),ptr+"/choices/next");
                        if(!eventDialogue.contains(next)) throw Error("unknown next dialogue",ptr+"/choices/next",next);
                    }
                }
            }
        }
    }
    int top=palette.colors.size()-1;
    background=integer(data.value("background",Json(0)),0,top,"/background");
    ink=integer(data.value("ink",Json(top)),0,top,"/ink");
    fog=integer(data.value("fog",Json(background)),0,top,"/fog");
    camera=track(data.value("camera",empty),ticks,"/camera",{"at","marker"});
    for (auto& key:camera) if (key.contains("at")) vector(key["at"],"/camera/at");
    mixTrack=track(data.value("mix",empty),ticks,"/mix",{"music","ambience","sfx","voice_ui","marker"});
    for (const auto& key:mixTrack) for (auto bus:busNames) if (key.contains(bus)) real(key[bus],0,4,"/mix");
    mix=std::make_unique<ProductionMix>(data.value("audio",Json::object()),root,ticks,seed);
    for (const auto& source:mix->dependencies()) dependencies.push_back(source);
    cues=data.value("event_cues",Json::object());
    if (!cues.is_object()) throw Error("expected event name to cue map","/event_cues");
    for (const auto& entry:cues) string(entry,"/event_cues");
    if (data.contains("font")) {
        auto file=dependencyPath(root,string(data["font"],"/font"));
        font=std::make_unique<BitmapFont>(file);
        auto desc=readJson(file);
        auto atlas=dependencyPath(file.parent_path(),desc["atlas"].get<std::string>());
        dependencies.push_back({{"kind","font"},{"file",data["font"]},{"sha256",hash(readBytes(file))},
                                {"atlas_sha256",hash(readBytes(atlas))}});
    }
    if (data.contains("dialogue_ui")) {
        const auto& ui=data.at("dialogue_ui");
        only(ui,{"interface","view"},"/dialogue_ui");
        auto file=dependencyPath(root,string(ui.at("interface"),"/dialogue_ui/interface"));
        dialogueInterface=std::make_unique<Interface>(file);
        dialogueView=string(ui.at("view"),"/dialogue_ui/view");
        dependencies.push_back({{"kind","interface"},{"file",ui.at("interface")},{"sha256",hash(readBytes(file))}});
    }
    dialogue=track(data.value("dialogue",empty),ticks,"/dialogue",{"text","until","reveal","cue","marker","speaker","controls"});
    for (const auto& key:dialogue) {
        int t=key["tick"], until=integer(required(key,"until","/dialogue"),t+1,ticks,"/dialogue/until");
        (void)until;
        if (characterCount(string(required(key,"text","/dialogue"),"/dialogue/text"))>160)
            throw Error("dialogue exceeds 160 Unicode scalars","/dialogue/text");
        if (key.contains("reveal")) integer(key["reveal"],0,12,"/dialogue/reveal");
        if (key.contains("speaker")) string(key["speaker"],"/dialogue/speaker");
        if (key.contains("controls")) {
            int previous=t-1;
            list(key["controls"],0,32,"/dialogue/controls");
            for (const auto& control:key["controls"]) {
                only(control,{"tick","action"},"/dialogue/controls");
                previous=integer(control.at("tick"),previous+1,until-1,"/dialogue/controls/tick");
                auto action=string(control.at("action"),"/dialogue/controls/action");
                if (action!="pause" && action!="resume" && action!="skip") throw Error("unknown dialogue control","/dialogue/controls/action");
            }
        }
    }
    effects=track(data.value("effects",empty),ticks,"/effects",{"cue","at","actor","anchor","marker"});
    auto layerData=data.value("layers",empty);
    reducedMotion=data.value("reduced_motion",false);
    if (data.contains("composition")) {
        composition=std::make_unique<Composition>(data.at("composition"),palette);
        layerData=composition->place(layerData,root,seed,dependencies);
    }
    if (replay && data["replay"].contains("materials")) {
        const auto& mapping=data["replay"]["materials"];
        replayShadow=data["replay"].value("contact_shadow",false);
        if (!composition || !mapping.is_object()) throw Error("replay materials require a composition and an entity map","/replay/materials");
        std::vector<std::string> ids{project->player.id};
        for (const auto& actor:project->actors) ids.push_back(actor.id);
        for (const auto& id:ids) replayMaterials.push_back(mapping.contains(id)
            ? composition->material(string(mapping[id],"/replay/materials")):0);
        for (const auto& [id,name]:mapping.items()) if (std::ranges::find(ids,id)==ids.end())
            throw Error("unknown replay actor","/replay/materials",id);
    }
    if (replay && data["replay"].value("contact_shadow",false) &&
        (replayMaterials.empty() || replayMaterials.front()==0))
        throw Error("replay contact shadow requires a player material","/replay/contact_shadow");
    list(layerData,0,48,"/layers");
    for (const auto& value:layerData) {
        only(value,{"asset","at","scroll","order","fog","repeat_x","sway","keys","material"},"/layers");
        auto filename=string(required(value,"asset","/layers"),"/layers/asset");
        auto asset=loadAsset(dependencyPath(root,filename));
        dependencies.push_back({{"kind","layer"},{"file",filename},{"revision",asset.revision()}});
        if (!asset.doc["frames"][0].contains("hitbox"))
            for (auto& f:asset.doc["frames"]) f["hitbox"]={0,0,1,1};
        auto keys=track(value.value("keys",empty),ticks,"/layers/keys",{"at","visible"});
        for (const auto& key:keys) if (key.contains("at")) vector(key["at"],"/layers/keys/at");
        layers.push_back({indexedSprite(asset,palette),point(required(value,"at","/layers"),"/layers/at"),
                          vector(value.value("scroll",Json::array({1,1})),"/layers/scroll"),
                          integer(value.value("order",Json(-1)),-100,100,"/layers/order"),
                          integer(value.value("sway",Json(0)),0,8,"/layers/sway"),value.value("repeat_x",false),
                          real(value.value("fog",Json(0)),0,1,"/layers/fog"),std::move(keys)});
        if (value.contains("material")) {
            if (!composition) throw Error("named sprite materials require composition","/layers/material");
            layers.back().material=composition->material(string(value["material"],"/layers/material"));
        }
    }
    std::ranges::stable_sort(layers,{},&SpriteLayer::order);
    auto actorData=data.value("actors",empty);
    list(actorData,0,16,"/actors");
    std::map<std::string,std::shared_ptr<Rig>> rigCache;
    std::set<std::string> used;
    auto prefabData=data.value("prefabs",Json::object());
    if (!prefabData.is_object() || prefabData.size()>32) throw Error("invalid prefab catalog","/prefabs");
    std::set<std::string> visiting;
    std::map<std::string,Json> prefabs;
    std::function<Json(const std::string&)> prefab=[&](const std::string& name) {
        if (prefabs.contains(name)) return prefabs.at(name);
        if (!prefabData.contains(name) || !visiting.insert(name).second) throw Error("missing or cyclic prefab","/prefabs/"+name);
        auto def=prefabData[name];
        if (def.is_string()) {
            auto path=dependencyPath(root,def.get<std::string>());
            dependencies.push_back({{"kind","prefab"},{"file",def},{"sha256",hash(readBytes(path))}});
            def=readJson(path);
        }
        only(def,{"extends","rig","clip","order","behavior","event_inputs","contact_shadow","shadow_offset","material"},"/prefabs/"+name);
        Json merged=def.contains("extends")?prefab(string(def["extends"],"/prefabs/extends")):Json::object();
        def.erase("extends");
        merged.update(def,true);
        visiting.erase(name);
        prefabs.emplace(name,merged);
        return merged;
    };
    for (const auto& [name,value]:prefabData.items()) prefab(name);
    for (auto value:actorData) {
        if (value.contains("prefab")) {
            auto merged=prefab(string(value["prefab"],"/actors/prefab"));
            value.erase("prefab");
            merged.update(value,true);
            value=std::move(merged);
        }
        only(value,{"id","rig","clip","at","order","keys","behavior","inputs","event_inputs","contact_shadow","shadow_offset","material"},"/actors");
        DirectedActor a;
        a.id=string(required(value,"id","/actors"),"/actors/id");
        if (!used.insert(a.id).second) throw Error("duplicate actor id","/actors/id",a.id);
        auto source=string(required(value,"rig","/actors"),"/actors/rig");
        if (!rigCache.contains(source)) {
            rigCache[source]=std::make_shared<Rig>(dependencyPath(root,source));
            dependencies.push_back({{"kind","rig"},{"file",source},{"origins",rigCache[source]->dependencies()}});
        }
        a.rig=rigCache.at(source);
        a.clip=string(required(value,"clip","/actors"),"/actors/clip");
        a.rig->clip(a.clip);
        a.at=vector(required(value,"at","/actors"),"/actors/at");
        if (value.contains("material")) {
            if (!composition) throw Error("named actor materials require composition","/actors/material");
            a.material=composition->material(string(value["material"],"/actors/material"));
        }
        a.order=integer(value.value("order",Json(0)),-100,100,"/actors/order");
        a.contactShadow=value.value("contact_shadow",false);
        a.shadowOffset=vector(value.value("shadow_offset",Json::array({0,0})),"/actors/shadow_offset");
        a.keys=track(value.value("keys",empty),ticks,"/actors/keys",{"at","clip","paused","visible","marker"});
        for (const auto& key:a.keys) {
            if (key.contains("clip")) a.rig->clip(string(key["clip"],"/actors/keys/clip"));
            if (key.contains("at")) vector(key["at"],"/actors/keys/at");
        }
        if (value.contains("behavior")) {
            a.behavior.emplace(value["behavior"]);
            for (const auto& [id,node]:value["behavior"]["states"].items()) if (node.contains("clip")) a.rig->clip(node["clip"].get<std::string>());
        }
        a.eventInputs=value.value("event_inputs",Json::object());
        if (!a.eventInputs.is_object() || a.eventInputs.size()>32) throw Error("invalid actor event inputs","/actors/event_inputs",a.id);
        if (!a.behavior && !a.eventInputs.empty()) throw Error("event inputs require a behavior","/actors/event_inputs",a.id);
        for (const auto& input:a.eventInputs) if (!input.is_object()) throw Error("invalid actor event values","/actors/event_inputs",a.id);
        a.inputs=track(value.value("inputs",empty),ticks,"/actors/inputs",{"values"});
        for (const auto& key:a.inputs) if (!required(key,"values","/actors/inputs").is_object())
            throw Error("expected blackboard inputs","/actors/inputs/values",a.id);
        actors.push_back(std::move(a));
    }
    const auto wet=data.value("water",empty);
    list(wet,0,8,"/water");
    for (auto& block:wet) {
        only(block,{"area","flow","source","obstacles","color","foam","rate","reflection","mask","currents"},"/water");
        Water w;
        w.body=region(required(block,"area","/water"),4096,4096,"/water/area");
        w.flow=vector(required(block,"flow","/water"),"/water/flow");
        if (std::hypot(w.flow.x,w.flow.y)>8) throw Error("flow exceeds 8px/tick","/water/flow");
        if (block.contains("mask")) {
            const auto& mask=block["mask"];
            list(mask,w.body.h,w.body.h,"/water/mask");
            w.mask=mask.get<Rows>();
            for (const auto& row:w.mask) if (int(row.size())!=w.body.w || row.find_first_not_of(".#")!=std::string::npos)
                throw Error("water mask must match area and use '.' or '#'","/water/mask");
        }
        auto zones=block.value("currents",empty);
        list(zones,0,16,"/water/currents");
        for (const auto& zone:zones) {
            only(zone,{"area","flow"},"/water/currents");
            auto area=region(required(zone,"area","/water/currents"),4096,4096,"/water/currents/area");
            auto flow=vector(required(zone,"flow","/water/currents"),"/water/currents/flow");
            if (std::hypot(flow.x,flow.y)>8) throw Error("flow exceeds 8px/tick","/water/currents/flow");
            w.currents.push_back({area,flow});
        }
        w.source=point(required(block,"source","/water"),"/water/source");
        if (!contains(w.body,w.source.x,w.source.y) ||
            (!w.mask.empty() && w.mask[w.source.y-w.body.y][w.source.x-w.body.x]!='#'))
            throw Error("foam source outside water","/water/source");
        auto obstacles=block.value("obstacles",empty);
        list(obstacles,0,16,"/water/obstacles");
        for (auto& obstacle:obstacles) {
            auto rect=region(obstacle,4096,4096,"/water/obstacles");
            if (contains(rect,w.source.x,w.source.y)) throw Error("foam source inside an obstacle","/water/source");
            w.obstacles.push_back(rect);
        }
        w.depth=integer(required(block,"color","/water"),0,top,"/water/color");
        w.foam=integer(required(block,"foam","/water"),0,top,"/water/foam");
        w.rate=integer(block.value("rate",Json(4)),1,120,"/water/rate");
        w.reflection=block.value("reflection",false);
        water.push_back(std::move(w));
    }
    if (data.contains("board")) {
        auto config=data["board"];
        boardColor=integer(config.value("background",Json(background)),0,top,"/board/background");
        boardAccent=integer(config.value("accent",Json(fog)),0,top,"/board/accent");
        config.erase("accent");config.erase("background");
        board.emplace(std::move(config));
    }
}
void Stage::layer(Canvas& canvas,const SpriteLayer& l,Point cameraAt,int tick) const {
    if (!interpolate(l.keys,tick,"visible",true).get<bool>()) return;
    auto pos=vector(interpolate(l.keys,tick,"at",Json::array({l.at.x,l.at.y})),"/layers/at");
    Point at{int(std::lround(pos.x-cameraAt.x*l.scroll.x)),int(std::lround(pos.y-cameraAt.y*l.scroll.y))};
    const auto& pose=poseAt(l.sprite,tick);
    auto look=makeLook(palette,0,fog,l.fog);
    look.sway=reducedMotion?0:std::lround(std::sin(.09*tick+pos.x*.12)*l.amplitude);
    std::optional<Canvas> stamp;
    if (l.material) stamp.emplace(255);
    Canvas& target=stamp?*stamp:canvas;
    if (!l.repeat) drawSprite(target,l.sprite,pose,at,look);
    else {
        int w=pose.pixels.front().size();
        int phase=((at.x-l.sprite.pivot.x)%w+w)%w;
        for (int x=phase-w;x<width+w;x+=w) drawSprite(target,l.sprite,pose,{x+l.sprite.pivot.x,at.y},look);
    }
    if (l.material) composition->stamp(canvas,*stamp,l.material);
}
void Stage::waterLayer(Canvas& canvas,Point cameraAt,int tick) {
    for (size_t i=0;i<water.size();++i) {
        auto& w=water[i];
        auto legal=[&](int x,int y) {
            return contains(w.body,x,y) && (w.mask.empty() || w.mask[y-w.body.y][x-w.body.x]=='#') &&
                std::ranges::none_of(w.obstacles,[&](auto obstacle){return contains(obstacle,x,y);});
        };
        auto velocity=[&](int x,int y) {
            for (const auto& current:w.currents) if (contains(current.area,x,y)) return current.flow;
            return w.flow;
        };
        int left=std::max(w.body.x,cameraAt.x),right=std::min(w.body.x+w.body.w,cameraAt.x+width);
        int top=std::max(w.body.y,cameraAt.y),bottom=std::min(w.body.y+w.body.h,cameraAt.y+height);
        // Multi-frequency wave breaks regular diagonal banding while remaining deterministic.
        // Primary drift follows flow; secondary terms add structural variation by position.
        for (int y=top;y<bottom;++y) for (int x=left;x<right;++x) {
            if (!legal(x,y)) continue;
            auto flow=velocity(x,y);
            double fx=x-flow.x*tick, fy=y-flow.y*tick;
            int wave=int(fx+1.7*fy) + int(0.37*fx-0.9*fy) + ((x*13+y*7+tick*3)&31);
            int highlight=0;
            if ((wave%23)==0) highlight=1;
            else if ((wave%41)==0) highlight=-1;
            int color=palette.shade(w.depth,highlight);
            // Reflection limited to a shallow band near the water body top edge, with opacity falloff.
            // Mirror samples only from above the surface; never invents content below or outside the body.
            if (w.reflection) {
                int depthFromTop=y-w.body.y;
                if (depthFromTop>=0 && depthFromTop<16) {
                    int mirror=w.body.y-1-depthFromTop-cameraAt.y;
                    if (mirror>=0 && mirror<height) {
                        double fall=1.0-double(depthFromTop)/16.0;
                        fall*=fall;
                        color=palette.tint(canvas.pixels[mirror*width+x-cameraAt.x],w.depth,0.55+0.25*fall);
                    }
                }
            }
            canvas.put(x-cameraAt.x,y-cameraAt.y,color);
        }
        // Foam originates at the declared source and dissipates with shorter life near obstacles.
        if (tick%w.rate==0 && foam.size()<128)
            foam.push_back({{double(w.source.x),double(w.source.y)},18+rng.below(22),i});
        for (auto& particle:foam) if (particle.water==i) {
            int x=std::lround(particle.at.x),y=std::lround(particle.at.y);
            if (legal(x,y) && particle.life>0) {
                int shade=particle.life<6?-1:(particle.life<12?0:1);
                canvas.put(x-cameraAt.x,y-cameraAt.y,palette.shade(w.foam,shade));
            }
            auto flow=velocity(x,y);
            int steps=std::max(1,int(std::ceil(std::hypot(flow.x,flow.y))));
            for (int j=0;j<steps;++j) {
                particle.at.x+=flow.x/steps;
                particle.at.y+=flow.y/steps;
                if (!legal(std::lround(particle.at.x),std::lround(particle.at.y))) {particle.life=0;break;}
            }
            --particle.life;
            if (!legal(std::lround(particle.at.x),std::lround(particle.at.y))) particle.life=0;
        }
    }
    std::erase_if(foam,[](const Foam& particle){return particle.life<=0;});
}
void Stage::openEventDialogue(std::string_view key,int tick,Json& markers) {
    activeDialogue=eventDialogue.at(key);
    activeDialogue["tick"]=tick;
    activeDialogue["until"]=std::min(ticks,tick+activeDialogue["ticks"].get<int>());
    activeDialogue["binding"]=key;
    lastDialogue=-1;
    if(activeDialogue.contains("cue")) mix->trigger(activeDialogue.at("cue").get<std::string>());
    markers.push_back("dialogue:"+std::string(key));
}
Canvas Stage::step(int tick,bool debug,std::string_view action) {
    Json events=Json::array(),markers=Json::array(),cast=Json::object(),warnings=Json::array();
    Canvas canvas(background);
    Json gameplay;
    Mask replayCoverage(replayMaterials.empty()?0:width*height);
    if (replay) {
        replay->step(tick,inputs[tick]);
        canvas=replay->render(tick,true,bool(composition),replayCoverage);
        gameplay=replay->report(tick);
        events=gameplay["events"];
        replayAudio.clear();
        replay->mixer.frame(replayAudio);
    }
    if(workshop) {
        gameplay=workshop->step(tick,action);
        events=gameplay.at("events");
        if(gameplay.contains("dialogue_action")&&!activeDialogue.is_null()&&tick<activeDialogue.at("until").get<int>()) {
            auto input=gameplay.at("dialogue_action").get<std::string>();
            auto text=normalizePortuguese(activeDialogue.at("text").get_ref<const std::string&>());
            int reveal=activeDialogue.value("reveal",0);
            bool visible=skipDialogue||!reveal||1+shown/reveal>=graphemeCount(text);
            if(input=="dialogue_skip") { activeDialogue=Json();lastDialogue=-1; }
            else if(input=="dialogue_next") {
                if(!visible) skipDialogue=true;
                else if(!activeDialogue.contains("choices")) { activeDialogue=Json();lastDialogue=-1; }
            } else if(input.starts_with("choice_")&&visible&&activeDialogue.contains("choices")) {
                auto i=size_t(input.back()-'1');
                if(i<activeDialogue["choices"].size()) {
                    auto choice=activeDialogue["choices"][i];
                    auto key=choice.at("signal").get<std::string>();
                    auto origin=activeDialogue.at("binding");
                    Json event={{"type","dialogue_choice"},{"key",key},{"dialogue",origin},{"index",i+1},
                        {"sample",tick*frameSamples},{"at",gameplay.at("at")}};
                    events.push_back(event);
                    gameplay["events"].push_back(event);
                    activeDialogue=Json(); lastDialogue=-1;
                    if(choice.contains("next")) openEventDialogue(choice.at("next").get<std::string>(),tick,markers);
                }
            }
        }
    }
    auto offset=vector(interpolate(camera,tick,"at",Json::array({0,0})),"/camera/at");
    Point cam{int(std::lround(offset.x)),int(std::lround(offset.y))};
    if(workshop&&workshopFollow) cam=workshop->camera();
    if(workshop) {
        int remapped=workshop->draw(canvas,palette,cam,workshopExact,tick,debug);
        if(remapped && !debug) warnings.push_back({{"code","workshop_palette_remap"},{"severity","info"},{"pixels",remapped}});
    }
    if (composition && replay && camera.empty()) cam=point(gameplay["camera"],"/gameplay/camera");
    if (composition) {
        composition->prepare(cam);
        if (!replayMaterials.empty()) composition->replayActors(replayCoverage,replayMaterials);
    }
    for (const auto& key:camera) if (key["tick"]==tick && key.contains("marker")) markers.push_back(key["marker"]);
    for (const auto& l:layers) if (l.order<0) layer(canvas,l,cam,tick);
    waterLayer(canvas,cam,tick);
    if (composition) {
        composition->transition(canvas,palette);
        if (replayShadow) {
            const auto& player=gameplay["entities"][0];
            if (project->genre!=Genre::platformer || player["grounded"].get<bool>()) {
                auto& aabb=player["aabb"];
                int x=std::lround(aabb[0].get<double>()+aabb[2].get<double>()*.5);
                int y=std::lround(aabb[1].get<double>()+aabb[3].get<double>());
                composition->contact(canvas,{x-cam.x,y-cam.y},palette);
            }
        }
        composition->sampleTerrain(canvas);
    }
    if (board) {
        for (auto& e:board->tick(tick)) {
            if (!reducedMotion && e["type"]=="impact") for (int j=0;j<22;++j)
                sparks.push_back({{236.+rng.below(19)-9.,107.+rng.below(23)-11.},22+rng.below(12)});
            events.push_back(std::move(e));
        }
        board->draw(canvas,boardColor,boardAccent,ink);
    }
    struct Draw {DirectedActor* actor;RigPose pose;double depth;};
    std::vector<Draw> draw;
    auto external=events;
    for (auto& a:actors) {
        Json trace;
        auto clip=interpolate(a.keys,tick,"clip",a.clip).get<std::string>();
        if (a.behavior) {
            Json input=Json::object();
            for (const auto& event:external) {
                auto type=event["type"].get<std::string>();
                if (a.eventInputs.contains(type)) input.update(a.eventInputs[type]);
                if(workshop&&event.contains("key")&&event["key"].is_string()) {
                    auto key=event["key"].get<std::string>();
                    if(key!=type && a.eventInputs.contains(key)) input.update(a.eventInputs[key]);
                }
            }
            for (const auto& key:a.inputs) if (key["tick"]==tick) input.update(key["values"]);
            trace=a.behavior->step(tick,input);
            if (auto selected=a.behavior->clip();!selected.empty()) clip=selected;
        }
        if (a.active!=clip || (a.behavior && a.behavior->entered()==tick && tick!=0)) {
            a.active=clip;
            a.age=0;
            a.previousCursor=-1;
        }
        auto position=vector(interpolate(a.keys,tick,"at",Json::array({a.at.x,a.at.y})),"/actors/at");
        auto pose=a.rig->pose(clip,a.age,position);
        auto& def=a.rig->clip(clip);
        if (a.age!=a.previousCursor) {
            for (auto e:def.value("events",empty)) {
                if (e["tick"].get<int>()!=pose.cursor || (!def.value("loop",false) && a.age>=def["ticks"].get<int>())) continue;
                if (e.value("once",true) && !a.fired.insert(e["id"].get<std::string>()).second) continue;
                e["actor"]=a.id;
                e["sample"]=tick*frameSamples;
                if (e["type"]=="cue") mix->trigger(e.at("data").get<std::string>());
                events.push_back(std::move(e));
            }
        }
        a.previousCursor=a.age;
        if (!interpolate(a.keys,tick,"paused",false).get<bool>()) ++a.age;
        auto report=a.rig->report(pose);
        for (const auto& c:report["contacts"]) if (!c["within_one_pixel"].get<bool>())
            warnings.push_back({{"severity","warning"},{"code","support_slide"},{"asset",a.id},{"contact",c}});
        report["clip"]=clip;
        report["trace"]=trace;
        cast[a.id]=std::move(report);
        if (interpolate(a.keys,tick,"visible",true).get<bool>()) {
            if (a.contactShadow) {
                int x=std::lround(position.x+a.shadowOffset.x)-cam.x,y=std::lround(position.y+a.shadowOffset.y)-cam.y;
                if (composition) composition->contact(canvas,{x,y},palette);
                else {
                    canvas.rect(x-9,y,19,2,palette.shade(fog,-1));
                    canvas.rect(x-6,y-1,13,1,palette.shade(fog,-1));
                }
            }
            draw.push_back({&a,std::move(pose),position.y});
        }
    }
    std::ranges::stable_sort(draw,[](const Draw& a,const Draw& b){return std::tie(a.actor->order,a.depth)<std::tie(b.actor->order,b.depth);});
    auto drawActor=[&](const Draw& item) {
        if (const int material=item.actor->material) {
            Canvas stamp(255);
            item.actor->rig->draw(stamp,palette,item.pose,cam,debug);
            composition->stamp(canvas,stamp,material);
        } else item.actor->rig->draw(canvas,palette,item.pose,cam,debug);
    };
    size_t drawn=0;
    for (const auto& l:layers) if (l.order>=0) {
        while (drawn<draw.size() && draw[drawn].actor->order<=l.order) drawActor(draw[drawn++]);
        layer(canvas,l,cam,tick);
    }
    while (drawn<draw.size()) drawActor(draw[drawn++]);
    for (const auto& effect:effects) if (effect["tick"]==tick) {
        if (effect.contains("cue")) mix->trigger(string(effect["cue"],"/effects/cue"));
        if (effect.contains("marker")) markers.push_back(effect["marker"]);
        Point p=point(effect.value("at",Json::array({0,0})),"/effects/at");
        if (effect.contains("actor")) {
            auto item=std::ranges::find_if(draw,[&](const Draw& a){return effect["actor"]==a.actor->id;});
            if (item==draw.end()) throw Error("VFX anchor actor missing or hidden","/effects/actor",{},tick);
            p=item->actor->rig->anchor(item->pose,string(required(effect,"anchor","/effects"),"/effects/anchor"));
        }
        if (!reducedMotion && (effect.contains("at") || effect.contains("actor")))
            for (int i=0;i<12 && sparks.size()<128;++i)
                sparks.push_back({{double(p.x+rng.below(7)-3),double(p.y+rng.below(5)-2)},13+rng.below(15)});
    }
    for (auto& [pos,life]:sparks) {
        canvas.put(int(std::lround(pos.x))-cam.x,int(std::lround(pos.y))-cam.y,palette.shade(ink,life>12?0:-1));
        pos.x+=.16;pos.y-=.31;--life;
    }
    std::erase_if(sparks,[](const auto& p){return p.second<=0;});
    for (const auto& event:events) {
        auto type=event["type"].get<std::string>();
        auto key=workshop&&event.contains("key")&&event["key"].is_string()?event["key"].get<std::string>():type;
        if(cues.contains(key)) mix->trigger(cues[key].get<std::string>());
        else if(cues.contains(type)) mix->trigger(cues[type].get<std::string>());
        if(workshop && type!="dialogue_choice" && eventDialogue.contains(key)) openEventDialogue(key,tick,markers);
    }
    Json lighting;
    if (composition) lighting=composition->apply(canvas);
    for (const auto& key:dialogue) if (key["tick"]==tick) {
        if (key.contains("cue")) mix->trigger(string(key["cue"],"/dialogue/cue"));
        if (key.contains("marker")) markers.push_back(key["marker"]);
    }
    while (dIndex+1<dialogue.size() && dialogue[dIndex+1]["tick"].get<int>()<=tick) ++dIndex;
    Json dialogueStatus;
    bool triggered=!activeDialogue.is_null()&&tick<activeDialogue.at("until").get<int>();
    if (triggered || (dIndex<dialogue.size() && dialogue[dIndex]["tick"].get<int>()<=tick && tick<dialogue[dIndex]["until"].get<int>())) {
        const auto& key=triggered?activeDialogue:dialogue[dIndex];
        const int dialogueId=triggered?-2:int(dIndex);
        if (lastDialogue!=dialogueId) {
            lastDialogue=dialogueId;
            shown=0;pausedDialogue=false;skipDialogue=false;
        }
        for (const auto& control:key.value("controls",empty)) if (control["tick"]==tick) {
            if (control["action"]=="skip") skipDialogue=true;
            else pausedDialogue=control["action"]=="pause";
        }
        auto message=normalizePortuguese(key["text"].get_ref<const std::string&>());
        int rate=key.value("reveal",0);
        int visibleCount=rate && !skipDialogue?1+shown/rate:graphemeCount(message);
        auto visible=graphemePrefix(message,visibleCount);
        if (dialogueInterface || key.contains("controls")) dialogueStatus={
            {"visible_graphemes",graphemeCount(visible)},{"paused",pausedDialogue},
            {"skipped",skipDialogue},{"speaker",key.value("speaker",std::string{})}};

        if(triggered) {
            if(dialogueStatus.is_null()) dialogueStatus={{"speaker",key.value("speaker",std::string{})},{"visible_graphemes",graphemeCount(visible)}};
            dialogueStatus["binding"]=key.at("binding");
            auto choices=Json::array();
            if(graphemeCount(visible)>=graphemeCount(message))
                for(const auto& c:key.value("choices",empty)) choices.push_back(c.at("label"));
            dialogueStatus["choices"]=std::move(choices);
        }
        if (!pausedDialogue) ++shown;
        if (dialogueInterface) {
            Image overlay(width,height);
            Json tokens{{"story",message},{"speaker",key.value("speaker",std::string{})},
                        {"clock",tick},{"visible",visibleCount},{"reduced_motion",reducedMotion}};
            if(triggered) {
                const auto& choices=dialogueStatus.at("choices");
                for(int i=0;i<4;++i) {
                    auto name="choice"+std::to_string(i+1);
                    tokens[name+"_visible"]=size_t(i)<choices.size();
                    tokens[name]=size_t(i)<choices.size()?choices[i]:Json("");
                }
            }
            dialogueInterface->draw(overlay,dialogueView,tokens);
            for (size_t i=0;i<overlay.pixels.size();++i) if (overlay.pixels[i].a) {
                auto c=palette.colors[canvas.pixels[i]];
                auto rgb=sourceOver(overlay.pixels[i],{c.r,c.g,c.b,255});
                int best=INT32_MAX;
                for (size_t p=0;p<palette.colors.size();++p) {
                    auto tone=palette.colors[p];
                    int r=int(tone.r)-rgb.r,g=int(tone.g)-rgb.g,b=int(tone.b)-rgb.b;
                    if (int d=2*r*r+4*g*g+b*b;d<best) {best=d;canvas.pixels[i]=p;}
                }
            }
        } else {
            canvas.rect(8,height-37,width-16,31,background);
            canvas.rect(8,height-37,width-16,1,ink);
            if (font) {
                if (int missing=font->draw(canvas,{14,height-31},visible,ink,width-28,26))
                    warnings.push_back({{"severity","warning"},{"code","fallback_glyphs"},{"count",missing}});
            } else {
                Canvas text(background);
                drawText(text,{14,height-29},visible,ink);
                for (int y=height-33;y<height-7;++y) for (int x=13;x<width-13;++x)
                    if (text.pixels[y*width+x]!=background) canvas.put(x,y,text.pixels[y*width+x]);
            }
        }
    }
    Point listener{cam.x+width/2,cam.y+height/2};
    if (replay) listener=point(gameplay["entities"][0]["pivot"],"/entities/pivot");
    else if (workshop) listener=workshop->player();
    else if (!draw.empty()) {
        auto pivot=vector(interpolate(draw.front().actor->keys,tick,"at",
                                      Json({draw.front().actor->at.x,draw.front().actor->at.y})),"/actors/at");
        listener={int(std::lround(pivot.x)),int(std::lround(pivot.y))};
    }
    mix->tick(tick,mixTrack,replayAudio,listener);
    state={{"tick",tick},{"camera",{cam.x,cam.y}},{"actors",cast},{"events",events},{"markers",markers},
           {"warnings",warnings},{"seed",seed},{"water_particles",foam.size()}};
    if (composition) state["composition"]=lighting;
    if (!dialogueStatus.is_null()) state["dialogue_ui"]=std::move(dialogueStatus);
    if (auto zones=mix->zoneState();!zones.empty()) state["audio_zones"]=std::move(zones);
    if (board) state["board"]=board->report();
    if (replay||workshop) state["gameplay"]=gameplay;
    return canvas;
}
}

namespace {
std::string base64(std::span<const uint8_t> data) {
    constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out; out.reserve((data.size()+2)/3*4);
    for(size_t i=0;i<data.size();i+=3) {
        bool b=i+1<data.size(),c=i+2<data.size();
        uint32_t value=uint32_t(data[i])<<16 | (b?uint32_t(data[i+1])<<8:0) | (c?data[i+2]:0);
        out+=alphabet[(value>>18)&63];out+=alphabet[(value>>12)&63];
        out+=b?alphabet[(value>>6)&63]:'=';out+=c?alphabet[value&63]:'=';
    }
    return out;
}
}
namespace {
constexpr int checkpointVersion=1;
constexpr std::string_view checkpointRuntime="oficina-stage-replay/1";
constexpr size_t checkpointBytes=256*1024;
Path slotFile(const Path& saves,const Json& val) {
    if(saves.empty()) throw Error("enable checkpoint storage with --saves","/session");
    auto id=string(val,"/session/slot");
    if(id!="auto"&&id!="slot-1"&&id!="slot-2"&&id!="slot-3")
        throw Error("unknown checkpoint slot","/session/slot");
    return saves/("oficina-"+id+".json");
}
struct StageHistory {
    std::unique_ptr<Stage> stage;
    Canvas frame;
    Json runs=Json::array(), records=Json::array();
    int tick{};
    explicit StageHistory(const Path& input):stage(std::make_unique<Stage>(input,-1,true)),frame(stage->background) {}
    void advance(std::string_view move,bool debug,bool record) {
        frame=stage->step(tick,debug,move);
        if(record) records.push_back(stage->state);
        if(runs.empty() || runs.back().at("move")!=move || runs.back().at("debug")!=debug || runs.back().at("ticks")==600)
            runs.push_back({{"move",move},{"ticks",1},{"debug",debug}});
        else runs.back()["ticks"]=runs.back()["ticks"].get<int>()+1;
        ++tick;
    }
    std::string revision() const {return hash(stage->dependencies.dump());}
    Json view() const {
        return {{"ok",true},{"next_tick",tick},{"state",tick?stage->state:Json::object()},
                {"events",Json::array()},{"complete",tick==stage->ticks}};
    }
};
}
void liveScene(const Path& input,const Path& log,const Path& saves) {
    auto run=std::make_unique<StageHistory>(input);
    const auto revision=run->revision();
    Json keys=Json::array();
    for(const auto& rgb:run->stage->palette.colors) keys.push_back({rgb.r,rgb.g,rgb.b});
    if(!log.empty() && std::filesystem::exists(log)) throw Error("live log destination already exists","/out");
    if(!saves.empty() && !std::filesystem::is_directory(saves)) throw Error("save directory must exist","/saves");
    auto reply=[](const Json& msg){std::cout<<msg.dump()<<std::endl;};
    reply({{"ok",true},{"protocol",1},{"size",{width,height}},{"palette",keys},{"tick_hz",fps},
           {"audio_hz",sampleRate},{"max_ticks",run->stage->ticks},{"checkpoint_storage",!saves.empty()},
           {"revision",revision}});
    while(true) {
        std::string line;
        bool oversized=false;
        for(char c;std::cin.get(c)&&c!='\n';) {
            if(line.size()>=2048) oversized=true;
            else line+=c;
        }
        if(line.empty()&&!std::cin) break;
        if(line.empty()) continue;
        try {
            if(oversized) throw Error("live request exceeds 2048 bytes","/session");
            const auto req=Json::parse(line);
            only(req,{"action","ticks","frame","audio","debug","end","inspect","save","load"},"/session");
            if(req.value("end",false) && req.size()==1) {reply({{"ok",true},{"end",true},{"tick",run->tick}});break;}
            if(req.size()==1 && req.value("inspect",false)) {
                auto row=run->view();
                row["indexed_frame"]=base64(run->frame.pixels);
                reply(row);continue;
            }
            if(req.size()==1 && req.contains("save")) {
                auto file=slotFile(saves,req.at("save"));
                Json payload{{"version",checkpointVersion},{"runtime",checkpointRuntime},{"revision",revision},
                             {"tick",run->tick},{"runs",run->runs}};
                payload["checksum"]=hash(payload.dump());
                atomicFile(file,payload.dump()+"\n",true);
                reply({{"ok",true},{"saved",req.at("save")},{"next_tick",run->tick}});
                continue;
            }
            if(req.size()==1 && req.contains("load")) {
                auto file=slotFile(saves,req.at("load"));
                if(!std::filesystem::exists(file)) throw Error("empty checkpoint slot","/session/load");
                const auto bytes=readBytes(file,checkpointBytes);
                auto saved=Json::parse(bytes.begin(),bytes.end());
                only(saved,{"version","runtime","revision","tick","runs","checksum"},"/checkpoint");
                const auto checksum=string(saved.at("checksum"),"/checkpoint/checksum");
                saved.erase("checksum");
                if(checksum!=hash(saved.dump())) throw Error("checkpoint checksum does not match","/checkpoint/checksum");
                integer(saved.at("version"),checkpointVersion,checkpointVersion,"/checkpoint/version");
                if(saved.at("runtime")!=checkpointRuntime || saved.at("revision")!=revision)
                    throw Error("checkpoint belongs to another runtime or scene revision","/checkpoint/revision");
                int expected=integer(saved.at("tick"),0,run->stage->ticks,"/checkpoint/tick");
                const auto& entries=saved.at("runs");
                list(entries,0,expected,"/checkpoint/runs");
                int total=0;
                for(const auto& part:entries) {
                    only(part,{"move","ticks","debug"},"/checkpoint/runs");
                    if(!WorkshopDriver::validAction(string(part.at("move"),"/checkpoint/runs/move")))
                        throw Error("unknown checkpoint action","/checkpoint/runs/move");
                    total+=integer(part.at("ticks"),1,600,"/checkpoint/runs/ticks");
                    if(!part.at("debug").is_boolean() || total>expected)
                        throw Error("invalid checkpoint debug flag or tick count","/checkpoint/runs");
                }
                if(total!=expected) throw Error("checkpoint tick count does not match its replay","/checkpoint/tick");
                auto candidate=std::make_unique<StageHistory>(input);
                if(candidate->revision()!=revision) throw Error("scene files changed during the session","/checkpoint/revision");
                for(const auto& part:entries) {
                    const auto move=part.at("move").get<std::string>();
                    const bool debug=part.at("debug");
                    for(int i=0;i<part.at("ticks").get<int>();++i) candidate->advance(move,debug,!log.empty());
                }
                auto row=candidate->view();
                row["loaded"]=req.at("load");
                row["indexed_frame"]=base64(candidate->frame.pixels);
                run.swap(candidate);
                reply(row);continue;
            }
            only(req,{"action","ticks","frame","audio","debug"},"/session");
            const auto action=string(req.at("action"),"/session/action");
            if(!WorkshopDriver::validAction(action)) throw Error("unknown action","/session/action",action);
            const int count=integer(req.value("ticks",Json(1)),1,120,"/session/ticks");
            if(count>run->stage->ticks-run->tick) throw Error("tick limit exceeded; start a new session","/session/ticks");
            const bool frame=req.value("frame",true),audio=req.value("audio",false),debug=req.value("debug",false);
            Json fired=Json::array();
            Bytes pcm;
            for(int i=0;i<count;++i) {
                run->advance(action,debug,!log.empty());
                for(const auto& event:run->stage->state.at("events")) fired.push_back({{"tick",run->tick-1},{"event",event}});
                if(audio) for(int16_t sample:run->stage->latestAudio()) {
                    pcm.push_back(uint8_t(sample));pcm.push_back(uint8_t(uint16_t(sample)>>8));
                }
            }
            auto row=run->view();
            row["events"]=std::move(fired);
            if(frame) row["indexed_frame"]=base64(run->frame.pixels);
            if(audio) row["pcm_s16le"]=base64(pcm);
            reply(row);
        } catch(const std::exception& e) {
            reply({{"ok",false},{"error",e.what()},{"next_tick",run->tick}});
        }
    }
    if(!log.empty()) bundle(log,[&](const Path& dir){
        Json moves=Json::array();
        for(const auto& part:run->runs) moves.push_back({{"move",part.at("move")},{"ticks",part.at("ticks")}});
        if(!moves.empty()) atomicFile(dir/"replay.json",Json{{"steps",moves}}.dump(2)+"\n");
        std::string rows;
        for(const auto& row:run->records) rows+=row.dump()+"\n";
        atomicFile(dir/"trace.jsonl",rows);
        atomicFile(dir/"session.json",Json{{"protocol",1},{"ticks",run->tick},{"dependencies",run->stage->dependencies},
            {"scene_sha256",hash(readBytes(input))}}.dump(2)+"\n");
    });
}
void writeQaViews(const Path& root, const Palette& palette, const Canvas& canvas, int background) {
    Image silhouette(width, height), luminance(width, height);
    const size_t n = palette.colors.size();
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            int idx = canvas.pixels[size_t(y) * width + x];
            bool foreground = idx != background;
            silhouette.at(x, y) = foreground ? Pixel{255, 255, 255, 255} : Pixel{0, 0, 0, 255};
            Rgb c = n ? palette.colors[size_t(std::min(idx, int(n - 1)))] : Rgb{};
            uint8_t yv = uint8_t(std::lround(0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b));
            luminance.at(x, y) = Pixel{yv, yv, yv, 255};
        }
    }
    rgbaPng(root / "qa-silhouette.png", silhouette);
    rgbaPng(root / "qa-luminance.png", luminance);
}

Json renderScene(const Path& input,const Path& output,int seek,bool debug) {
    Stage stage(input,seek);
    int last=seek<0?stage.ticks-1:seek;
    int first=seek<0?0:seek;
    Json manifest{{"version",1},{"kind",stage.kind()},{"timebase",{1,fps}},
                  {"start",first},{"end",last+1},{"resolution",{width*stage.scale,height*stage.scale}},
                  {"dependencies",stage.dependencies},{"output",output.string()},{"frames",Json::array()}};
    bundle(output,[&](const Path& root){
        std::filesystem::create_directory(root/"frames");
        Gif gif(root/"animation.gif",stage.palette,stage.scale);
        std::ofstream telemetry(root/"trace.jsonl");
        telemetry.exceptions(std::ios::badbit | std::ios::failbit);
        for (int f=0;f<=last;++f) {
            Canvas canvas=stage.step(f,debug);
            if (f>=first) {
                auto name=frameFile(f);
                writePng(root/"frames"/name,stage.palette,canvas,stage.scale);
                manifest["frames"].push_back({{"tick",f},{"file","frames/"+name},{"sha256",hash(readBytes(root/"frames"/name))}});
                if (f>=last-stage.capture+1) gif.add(canvas);
            }
            if (f==last) {
                writePng(root/"screenshot.png",stage.palette,canvas,stage.scale);
                writeQaViews(root, stage.palette, canvas, stage.background);
                if (stage.composition) manifest["composition"]=stage.composition->exportViews(root,stage.palette);
                manifest["qa"] = {{"silhouette","qa-silhouette.png"},{"luminance","qa-luminance.png"},{"tick",f}};
            }
            telemetry<<stage.state.dump()<<'\n';
        }
        telemetry.close();
        manifest["trace_sha256"]=hash(readBytes(root/"trace.jsonl"));
        gif.finish();
        manifest["audio"]=stage.finalize(root);
        manifest["audio"]["sha256"]=hash(readBytes(root/"audio.wav"));
        for (auto bus:busNames) {
            auto file=std::string(bus)+".wav";
            manifest["audio"]["stems"][bus]["sha256"]=hash(readBytes(root/file));
        }
        writeText(root/"scene.json",manifest.dump(2)+"\n");
    });
    return manifest;
}
}
