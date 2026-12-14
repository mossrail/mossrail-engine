#include "core/project.hpp"
#include "core/profile.hpp"
#include "core/run_graph.hpp"
#include "game/visual_graph.hpp"
#include "cli/author.hpp"
#include "navigation/grid.hpp"
#include "physics/query.hpp"
#include "physics/rigid2d.hpp"
#include "physics/rigid_shape2d.hpp"
#include "author/gltf_import.hpp"
#include "core/timeline.hpp"
#include "core/pose3d.hpp"
#include "core/ecs.hpp"
#include "core/scene_graph.hpp"
#include "author/scene_visual.hpp"
#include "core/runtime_check.hpp"
#include "core/kernel_session.hpp"
#include <charconv>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>

namespace pixel { int localizationMain(int argc,char** argv); int gameMain(int argc,char** argv); namespace game::framework { int frameworkMain(int argc,char** argv); } namespace author { namespace animation2d { int animationMain(int argc,char** argv); } int workshopMain(int argc,char** argv); } }
namespace {
using Args = std::map<std::string, std::string>;
constexpr std::string_view usage = R"(pixel-engine 1.0.3
Usage:
  engine --new DIR --template platformer|topdown-rpg|roguelike
  engine --validate PROJECT [--input INPUT] [--visual-graph GRAPH.json]
  engine --project PROJECT [--frames 120] [--input INPUT] [--out renders]
      [--scale 3] [--capture 60] [--screenshots EVERY_N_FRAMES] [--ecs 0|1] [--ecs-frame FRAME] [--visual-frame FRAME] [--headless 0|1] [--neutral-lighting 0|1] [--profile 0|1]
      [--save-root DIR --save-slot NAME [--resume 0|1] [--autosave EVERY_N_FRAMES]] (Linux, headless only)
      [--visual-graph GRAPH.json] (observer; not combined with checkpoints)
      [--reload-sprites PROJECT --reload-at LOCAL_FRAME] (visual assets only)
  engine --sfx EFFECT.json --out EFFECT.wav [--seed 1]
  engine asset --help | scene --help | trailer --help | review --help | schema
  engine workshop --help
  engine navigation path GRID.json
  engine physics-query SCENE.json
  engine rigid-2d SCENE.json
  engine rigid-shape-2d SCENE.json
  engine mesh import --in MODEL --out MAQUETTE.json
  engine timeline --help
  engine pose3d sample --in CLIP.json --time SECONDS
  engine pose3d skin --help
  engine scene-graph resolve SCENE.json
  engine ecs apply INPUT.json [--summary] | import-scene SCENE.json
  engine scene-visual render SCENE.json --out NEW_DIR [--time-ms 0]
  engine localization --help
  engine gameplay-framework --help
  engine animation-2d --help
  engine runtime-check
  engine kernel replay PROJECT SCHEDULE.json INPUT.json
  engine --help | --version

PROJECT is a directory, mossrail.toml, project.json, or project.toml.
)";
[[noreturn]] void fail(std::string message) { throw std::runtime_error(std::move(message)); }
Args arguments(int argc, char** argv) {
    Args args;
    for (int i = 1; i < argc; ++i) {
        std::string key = argv[i];
        if (!key.starts_with("--")) fail("expected an option, got " + key);
        if (i + 1 == argc || std::string_view(argv[i + 1]).starts_with("--")) fail("missing value for " + key);
        if (!args.emplace(key, argv[++i]).second) fail("duplicate option " + key);
    }
    return args;
}
void allow(const Args& args, std::initializer_list<std::string_view> options) {
    for (const auto& [name,value] : args)
        if (std::find(options.begin(), options.end(), name) == options.end()) fail("unexpected option " + name);
}
std::string get(const Args& args, std::string option, std::string fallback = {}) {
    auto entry = args.find(option);
    return entry == args.end() ? fallback : entry->second;
}
std::string required(const Args& args, std::string option) {
    auto result = get(args,option);
    if (result.empty()) fail(option + " is required");
    return result;
}
template<typename T> T integer(const Args& args, std::string option, T fallback, T low, T high) {
    if (!args.contains(option)) return fallback;
    auto value = get(args,option);
    T result{};
    auto [end,err] = std::from_chars(value.data(),value.data() + value.size(),result);
    if (err != std::errc{} || end != value.data() + value.size() || result < low || result > high)
        fail(option + " expects an integer from " + std::to_string(low) + " to " + std::to_string(high));
    return result;
}
std::vector<pixel::Input> input(const Args& args, int frames) {
    auto path = get(args,"--input");
    try { return pixel::loadInput(path,frames); }
    catch (const std::exception& e) { fail(path + ": " + e.what()); }
}
}

int main(int argc, char** argv) {
    try {
        std::string_view command = argc > 1 ? argv[1] : "--help";
        if (command=="game") return pixel::gameMain(argc,argv);
        if (command=="gameplay-framework") return pixel::game::framework::frameworkMain(argc,argv);
        if (command=="animation-2d") return pixel::author::animation2d::animationMain(argc,argv);
        if (command=="navigation") return pixel::navigation::main(argc,argv);
        if (command=="physics-query") return pixel::query::main(argc,argv);
        if (command=="rigid-2d") return pixel::rigid2d::main(argc,argv);
        if (command=="rigid-shape-2d") return pixel::rigid_shape2d::main(argc,argv);
        if (command=="mesh") {
            if (argc==2 || (argc==3 && std::string_view(argv[2])=="--help")) { std::cout << "engine mesh import --in MODEL --out MAQUETTE.json\n"; return 0; }
            const bool json=argc>3 && std::string_view(argv[argc-1])=="--json";
            if (json) --argc;
            try {
                if (std::string_view(argv[2])!="import") fail("expected mesh import");
                auto opts=arguments(argc-2,argv+2);
                allow(opts,{"--in","--out"});
                std::cout<<pixel::author::importGltf(required(opts,"--in"),required(opts,"--out")).dump()<<'\n';
                return 0;
            } catch(const std::exception& e) {
                if(!json) throw;
                std::cout<<pixel::Json{{"ok",false},{"code","mesh_import"},{"message",e.what()}}.dump()<<'\n';
                return 1;
            }
        }
        if (command=="localization") return pixel::localizationMain(argc,argv);
        if (command=="timeline") return pixel::timeline::main(argc,argv);
        if (command=="pose3d") return pixel::pose3d::main(argc,argv);
        if (command=="scene-graph") return pixel::scene_graph::main(argc,argv);
        if (command=="ecs") return pixel::ecs::main(argc,argv);
        if (command=="scene-visual") return pixel::author::sceneVisualMain(argc,argv);
        if (command=="kernel") return pixel::kernel::main(argc,argv);
        if (command=="runtime-check") return pixel::runtimeCheckMain(argc,argv);
        if (command=="workshop") return pixel::author::workshopMain(argc,argv);
        if (isAuthorCommand(command)) return authorMain(argc,argv);
        if (argc <= 2 && command == "--help") { std::cout << usage; return 0; }
        if (argc == 2 && command == "--version") { std::cout << "pixel-engine 1.0.3\n"; return 0; }
        auto args = arguments(argc,argv);
        if (args.contains("--new")) {
            allow(args,{"--new","--template"});
            auto path = required(args,"--new");
            pixel::scaffold(path,required(args,"--template"));
            std::cout << "created " << path << '\n';
        } else if (args.contains("--validate")) {
            allow(args,{"--validate","--input","--visual-graph"});
            pixel::loadProject(required(args,"--validate"));
            if (args.contains("--input")) input(args,0);
            if (args.contains("--visual-graph")) {
                const pixel::game::visual::Session validated(pixel::game::visual::load(required(args,"--visual-graph")));
                (void)validated;
            }
            std::cout << "valid\n";
        } else if (args.contains("--project")) {
            allow(args,{"--project","--frames","--input","--out","--scale","--capture","--screenshots","--ecs","--ecs-frame","--visual-frame","--headless","--save-root","--save-slot","--resume","--autosave","--visual-graph","--neutral-lighting","--profile","--reload-sprites","--reload-at"});
            pixel::Options opts;
            opts.frames = integer(args,"--frames",opts.frames,1,3600);
            opts.scale = integer(args,"--scale",opts.scale,1,4);
            opts.capture = integer(args,"--capture",opts.capture,1,600);
            opts.screenshots = integer(args,"--screenshots",opts.screenshots,0,3600);
            opts.exportEcs = integer(args,"--ecs",0,0,1)==1;
            opts.ecsFrame = integer(args,"--ecs-frame",-1,0,opts.frames-1);
            if(opts.ecsFrame>=0&&!opts.exportEcs)fail("--ecs-frame requires --ecs 1");
            opts.visualFrame = integer(args,"--visual-frame",-1,0,opts.frames-1);
            opts.headless = integer(args,"--headless",0,0,1)==1;
            if(opts.headless&&(args.contains("--capture")||args.contains("--scale")||args.contains("--screenshots")||opts.visualFrame>=0))
                fail("--headless is incompatible with --capture, --scale, --screenshots and --visual-frame");
            const bool neutralLighting=integer(args,"--neutral-lighting",0,0,1)==1;
            if(opts.headless&&neutralLighting)fail("--neutral-lighting requires the offscreen renderer");
            if(args.contains("--save-root")||args.contains("--save-slot")||args.contains("--resume")||args.contains("--autosave")){
                if(!opts.headless)fail("MR_SAVE_OPTIONS: checkpoint storage requires --headless 1");
                opts.saveRoot=required(args,"--save-root");
                opts.saveSlot=required(args,"--save-slot");
                opts.resumeSave=integer(args,"--resume",0,0,1)==1;
                opts.autosave=integer(args,"--autosave",0,1,3600);
            }
            if(args.contains("--reload-sprites")||args.contains("--reload-at")){
                opts.reloadSprites=required(args,"--reload-sprites");
                if(!args.contains("--reload-at"))fail("--reload-at is required for sprite reload");
                opts.reloadAt=integer(args,"--reload-at",-1,0,opts.frames-1);
            }
            opts.output = get(args,"--out",opts.output.string());
            if (opts.output.empty()) fail("--out must be a directory path");
            const bool profilerEnabled=integer(args,"--profile",0,0,1)==1;
            if(profilerEnabled){
                std::error_code ec;
                const auto status=std::filesystem::symlink_status(opts.output/"profile.json",ec);
                if(status.type()!=std::filesystem::file_type::not_found)
                    fail("MR_PROFILE_OUTPUT: profile.json already exists or is inaccessible");
            }
            pixel::profile::Capture profiling(profilerEnabled);
            auto project = [&] { pixel::profile::Span span("load_project");
                return pixel::loadProject(required(args,"--project")); }();
            auto script = [&] { pixel::profile::Span span("load_input");
                return input(args,opts.frames); }();
            if (args.contains("--visual-graph"))
                pixel::runWithGraph(project,opts,script,required(args,"--visual-graph"),neutralLighting);
            else pixel::runWithGraph(project,opts,script,{},neutralLighting);
            if(profilerEnabled) profiling.write(opts.output/"profile.json");
            std::cout << (opts.headless?"simulated ":"rendered ") << opts.frames << " frames to " << opts.output.string() << '\n';
        } else if (args.contains("--sfx")) {
            allow(args,{"--sfx","--out","--seed"});
            auto seed = integer<uint32_t>(args,"--seed",1,0,UINT32_MAX);
            auto output = required(args,"--out");
            pixel::Voice voice(pixel::loadSfx(required(args,"--sfx")),seed);
            std::vector<int16_t> data;
            data.reserve(voice.duration);
            while (voice.age < voice.duration)
                data.push_back(static_cast<int16_t>(std::lround(std::clamp(voice.next(),-1.,1.) * 32767)));
            pixel::writeWav(output,data);
            std::cout << "rendered " << output << '\n';
        } else fail("select a command with --help");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << '\n';
        return 1;
    }
}
