#include "cli/author.hpp"
#include "author/asset.hpp"
#include "author/production.hpp"
#include "author/ui.hpp"
#include "author/quality.hpp"
#include "author/atelier.hpp"
#include "author/studio.hpp"
#include <charconv>
#include <algorithm>
#include <iostream>
#include <map>
#include <set>
#include <cstdlib>
#include <unistd.h>

namespace pixel::author { Json compileGrid(const Path&,const Path&); }
namespace {
using namespace pixel;
using namespace pixel::author;
using Args=std::map<std::string,std::string>;
constexpr std::string_view help=R"(Authoring commands (schema v1):
  engine schema [--json]
  engine workshop --help
  engine capabilities [--json]
  engine grid compile --in BOARD.json --out TABLE.json
  engine atelier plan --in PIPELINE [--json]
  engine atelier run --in PIPELINE --out BUNDLE [--cache VERIFIED_BUNDLE] [--json]
  engine art check --in DIRECTION [--json]
  engine ui inspect --in INTERFACE --view ID --size "[320,180]" [--tokens JSON] [--json]
  engine ui preview --in INTERFACE --view ID --size "[320,180]" --out PNG [--tokens JSON] [--input ACTION] [--at "[X,Y]"]
  engine ui brand --in BRAND --out DIRECTORY
  engine review choices --in CHOICES --out DIRECTORY
  engine review character --in CHARACTER --out DIRECTORY
  engine build explain --in GRAPH [--cache FILE] [--json]
  engine asset inspect --in ASSET [--json]
  engine asset import --in PNG --spec IMPORT --out ASSET [--preview | --faithful] [--json]
  engine asset composite --in ASSET --background PNG --out DIRECTORY [--at "[0,0]"] [--frame ID] [--json]
  engine asset patch --in ASSET --patch PATCH [--out VARIANT | --dry-run] [--json]
  engine asset render --in ASSET --out DIRECTORY [--reduced-motion] [--json]
  engine asset diff --before ASSET --after VARIANT [--out DIRECTORY] [--json]
  engine scene paint --in PAINT_SCENE --out DIRECTORY [--tick N] [--json]
  engine scene session --in SCENE [--out LOG_DIRECTORY] [--saves SAVE_DIRECTORY]
  engine scene render --in SCENE --out DIRECTORY [--tick N] [--debug] [--json]
  engine trailer render --in EDL --out DIRECTORY [--mp4] [--json]
  engine review verify --in LEGACY_RENDER_BUNDLE [--json]
  engine review style --in STYLE --out DIRECTORY [--json]
  engine review report --in ASSET --out DIRECTORY [--json]
)";
Args options(int argc,char** argv,int start) {
    Args result;
    for (int i=start;i<argc;++i) {
        std::string name=argv[i];
        if (!name.starts_with("--") || result.contains(name)) throw Error("invalid or repeated option: "+name);
        if (name=="--json" || name=="--dry-run" || name=="--preview" || name=="--faithful" || name=="--debug" || name=="--mp4" || name=="--reduced-motion") result[name]="";
        else {
            if (i+1==argc || std::string_view(argv[i+1]).starts_with("--")) throw Error("missing value for "+name);
            result[name]=argv[++i];
        }
    }
    return result;
}
void allowed(const Args& opts,std::initializer_list<std::string_view> keys) {
    for (auto& [name,value]:opts)
        if (name!="--json" && std::ranges::find(keys,name)==keys.end()) throw Error("unexpected option "+name);
}
std::string need(const Args& args,const std::string& key) {
    if (auto it=args.find(key);it!=args.end() && !it->second.empty()) return it->second;
    throw Error("missing required option "+key);
}
Path optional(const Args& args,const std::string& key) {
    return args.contains(key)?Path(need(args,key)):Path{};
}
Json spec() {
    return {{"version",1},{"engine","1.0.3"},{"commands",help},{"schemas",{"asset","asset-v2","import","patch","rig","scene","edl","style","font","studio","interface","direction","atelier","workshop-world","workshop-replay","maquette","space3d"}},
            {"exit_codes",{{"0","success"},{"1","validation, revision, file or rendering failure"},{"2","workshop acceptance assertion failed; proof retained"}}},
            {"example",{{"asset","demos/studio/art/jaguar.json"},{"scene","demos/studio/ponte.scene.json"}}}};
}
}
bool isAuthorCommand(std::string_view arg) { return arg=="grid" || arg=="atelier" || arg=="art" || arg=="ui" || arg=="capabilities" || arg=="build" || arg=="asset" || arg=="review" || arg=="schema" || arg=="scene" || arg=="trailer"; }
int authorMain(int argc,char** argv) {
    bool machine=false;
    for (int i=2;i<argc;++i) machine|=std::string_view(argv[i])=="--json";
    Path file;
    try {
        std::string_view group=argv[1], action=argc>2?argv[2]:"--help";
        if (group!="schema" && group!="capabilities" && action=="--help") {std::cout<<help;return 0;}
        auto opts=options(argc,argv,group=="schema" || group=="capabilities"?2:3);
        Json report;
        auto input=[&](){file=need(opts,"--in");return loadAsset(file);};
        if (group=="schema") {allowed(opts,{});report=spec();}
        else if (group=="capabilities") {
            allowed(opts,{});
            auto available=[](std::string_view name) {
                const char* env=std::getenv("PATH");
                if (!env) return false;
                std::string_view path(env);
                for (;;) {
                    auto colon=path.find(':');
                    auto dir=path.substr(0,colon);
                    if (!dir.empty() && access((Path(dir)/name).c_str(),X_OK)==0) return true;
                    if (colon==std::string_view::npos) return false;
                    path.remove_prefix(colon+1);
                }
            };
            report={{"engine","1.0.3"},{"edition","oficina-preview.5"},{"production_status","candidate"},{"headless",true},{"asset_versions",{1,2}},
                    {"production",{{"stage_composition",true},{"blind_review",true},{"character_contact_review",true},
                                   {"native_ui_interaction",true},{"brand_kit",true},{"audio_zones",true},
                                   {"atelier_artifact_cache",true},{"gameplay_trailer_gate",true},{"workshop_world_replay",true},{"workshop_pixel_tools",true},{"workshop_rig_driving",true},{"workshop_gameplay_capture",true},{"workshop_maquette",true},{"workshop_atlas_tiles",true},{"workshop_stage",true},{"workshop_polygon_geometry",true},{"workshop_material_steps",true},{"workshop_route_replay",true},{"workshop_dialogue_choices",true},{"workshop_live_stage",true},{"workshop_scene_checkpoints",true},{"migration_trace_gate",true},{"workshop_loopback_player",true},{"workshop_animated_tiles",true},{"workshop_nd_wireframe",true},{"workshop_space3d_session",true},{"workshop_space3d_billboards",true}}},
                    {"png",{{"samples","RGBA8 / supported indexed and grayscale depths"},{"source_archive",true},
                     {"color_management","no implicit profile conversion"}}},
                    {"media",{{"ffmpeg_in_path",available("ffmpeg")},{"ffprobe_in_path",available("ffprobe")}}},
                    {"campaign",{{"landscape",{320,180}},{"portrait",{240,320}},{"web_adapter","optional"},{"save_versions",{1,2}}}}};
        } else if (group=="grid" && action=="compile") {
            allowed(opts,{"--in","--out"});file=need(opts,"--in");
            report=compileGrid(file,need(opts,"--out"));
        } else if (group=="build" && action=="explain") {
            allowed(opts,{"--in","--cache"});
            file=need(opts,"--in");
            report=explainBuild(file,optional(opts,"--cache"));
        }
        else if (group=="atelier" && (action=="plan"||action=="run")) {
            if (action=="run") allowed(opts,{"--in","--out","--cache"});
            else allowed(opts,{"--in"});
            file=need(opts,"--in");
            report=atelier(file,action=="run"?Path(need(opts,"--out")):Path{},action=="run",optional(opts,"--cache"));
        }
        else if (group=="art" && action=="check") {
            allowed(opts,{"--in"});
            file=need(opts,"--in");
            report=checkDirection(file);
            if (report["status"]=="failed") {
                Error failure("art direction checks failed","/scenes");
                failure.details=report;
                throw failure;
            }
        } else if (group=="ui" && action=="brand") {
            allowed(opts,{"--in","--out"});
            file=need(opts,"--in");
            report=exportBrand(file,need(opts,"--out"));
        } else if (group=="review" && (action=="choices" || action=="character")) {
            allowed(opts,{"--in","--out"});
            file=need(opts,"--in");
            report=(action=="choices"?reviewChoices:reviewCharacter)(file,need(opts,"--out"));
            if (report["status"]=="failed") {
                Error failure("review gate failed","/review");
                failure.details=report;
                throw failure;
            }
        } else if (group=="ui" && (action=="inspect" || action=="preview")) {
            allowed(opts,{"--in","--view","--size","--tokens","--out","--input","--at"});
            file=need(opts,"--in");
            auto size=point(Json::parse(need(opts,"--size")),"/size");
            if (size.x<1 || size.y<1 || size.x>1920 || size.y>1920) throw Error("invalid viewport","/size");
            auto tokens=opts.contains("--tokens")?Json::parse(need(opts,"--tokens")):Json::object();
            if (!tokens.is_object()) throw Error("expected an object","/tokens");
            auto view=need(opts,"--view");
            Interface interface(file);
            auto event=opts.contains("--input")?need(opts,"--input"):std::string("none");
            auto at=opts.contains("--at")?point(Json::parse(need(opts,"--at")),"/at"):Point{-1,-1};
            report=interface.interact(view,size,tokens,event,at);
            report["view"]=view;
            report["viewport"]={size.x,size.y};
            report["safe"]=interface.safe(report["nodes"],size);
            if (action=="preview") {
                Image canvas(size.x,size.y);
                interface.draw(canvas,view,report["tokens"]);
                rgbaPng(need(opts,"--out"),canvas);
            }
        }
        else if (group=="asset" && action=="inspect") {allowed(opts,{"--in"});report=inspect(input());}
        else if (group=="asset" && action=="import") {
            allowed(opts,{"--in","--spec","--out","--preview","--faithful"});
            file=need(opts,"--in");
            if (opts.contains("--faithful") && opts.contains("--preview")) throw Error("choose one import mode");
            report=opts.contains("--faithful") ? importFaithful(file,need(opts,"--spec"),need(opts,"--out"))
                : importAsset(file,need(opts,"--spec"),need(opts,"--out"),opts.contains("--preview"));
        } else if (group=="asset" && action=="composite") {
            allowed(opts,{"--in","--background","--out","--at","--frame"});
            auto at=opts.contains("--at")?point(Json::parse(need(opts,"--at")),"/at"):Point{};
            auto asset=input();
            report=compositeAsset(asset,need(opts,"--background"),need(opts,"--out"),at,
                                  opts.contains("--frame")?need(opts,"--frame"):std::string{});
        } else if (group=="asset" && action=="patch") {
            allowed(opts,{"--in","--patch","--out","--dry-run"});
            auto asset=input();
            file=need(opts,"--patch");
            report=patchAsset(asset,readJson(file),optional(opts,"--out"),opts.contains("--dry-run"));
        } else if (group=="asset" && action=="render") {
            allowed(opts,{"--in","--out","--reduced-motion"});
            report=renderAsset(input(),need(opts,"--out"),opts.contains("--reduced-motion"));
        } else if (group=="asset" && action=="diff") {
            allowed(opts,{"--before","--after","--out"});
            file=need(opts,"--before");
            auto before=loadAsset(file);
            file=need(opts,"--after");
            report=diffAsset(before,loadAsset(file),optional(opts,"--out"));
        } else if (group=="scene" && action=="paint") {
            allowed(opts,{"--in","--out","--tick"});
            file=need(opts,"--in");
            int tick=0;
            if (opts.contains("--tick")) {
                auto value=need(opts,"--tick");
                auto [end,err]=std::from_chars(value.data(),value.data()+value.size(),tick);
                if (err!=std::errc{} || end!=value.data()+value.size() || tick<0 || tick>3599)
                    throw Error("invalid paint tick","/tick");
            }
            report=renderStudio(file,need(opts,"--out"),tick);
        } else if (group=="scene" && action=="session") {
            allowed(opts,{"--in","--out","--saves"});
            liveScene(need(opts,"--in"),optional(opts,"--out"),optional(opts,"--saves"));
            return 0;
        } else if (group=="scene" && action=="render") {
            allowed(opts,{"--in","--out","--tick","--debug"});
            file=need(opts,"--in");
            int tick=-1;
            if (opts.contains("--tick")) {
                auto value=need(opts,"--tick");
                auto [end,err]=std::from_chars(value.data(),value.data()+value.size(),tick);
                if (err!=std::errc{} || end!=value.data()+value.size() || tick<0 || tick>3599) throw Error("invalid seek tick","/tick");
            }
            report=renderScene(file,need(opts,"--out"),tick,opts.contains("--debug"));
        } else if (group=="trailer" && action=="render") {
            allowed(opts,{"--in","--out","--mp4"});
            file=need(opts,"--in");
            report=renderTrailer(file,need(opts,"--out"),opts.contains("--mp4"));
        } else if (group=="review" && action=="verify") {
            allowed(opts,{"--in"});
            file=need(opts,"--in");
            report=verifyLegacy(file);
        } else if (group=="review" && action=="style") {
            allowed(opts,{"--in","--out"});
            file=need(opts,"--in");
            report=reviewStyle(file,need(opts,"--out"));
        } else if (group=="review" && action=="report") {
            allowed(opts,{"--in","--out"});report=reviewAsset(input(),need(opts,"--out"));
        } else throw Error("unknown command; use engine schema");
        std::cout<<report.dump(machine?-1:2)<<'\n';
        return 0;
    } catch (const std::exception& err) {
        if (machine) {
            Json diagnostic{{"severity","error"},{"code","operation_failed"},{"message",err.what()},{"file",file.empty()?Json(nullptr):Json(file.string())}};
            if (auto authored=dynamic_cast<const Error*>(&err)) {
                diagnostic["pointer"]=authored->pointer;
                if (!authored->asset.empty()) diagnostic["asset"]=authored->asset;
                if (authored->tick>=0) diagnostic["tick"]=authored->tick;
                if (!authored->details.empty()) diagnostic["details"]=authored->details;
            }
            std::cerr<<Json{{"ok",false},{"diagnostics",Json::array({diagnostic})}}.dump()<<'\n';
        } else std::cerr<<"error: "<<err.what()<<'\n';
        return 1;
    }
}
