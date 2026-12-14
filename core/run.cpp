#include "core/scene.hpp"
#include "core/profile.hpp"
#include "core/ecs.hpp"
#include "core/checkpoint.hpp"
#include "core/run_graph.hpp"
#include "game/visual_graph.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <optional>
#include <sstream>
#include <stdexcept>

namespace pixel {
namespace {
// Reflect live typed components into the portable inspection format only on request.
Json captureEcs(const Scene& scene, const Project& project, int tick) {
    const auto live=scene.inspectPlayer();
    using ecs::Field;
    ecs::World world;
    world.define("RuntimeEntity",{{"id",Field::string},{"kind",Field::string}});
    world.define("Aabb2D",{{"x",Field::number},{"y",Field::number},{"w",Field::number},{"h",Field::number}});
    world.define("Velocity2D",{{"x",Field::number},{"y",Field::number}});
    world.define("GroundContact",{{"grounded",Field::boolean}});
    world.define("Transform2D",{{"x",Field::number},{"y",Field::number},{"rotation_degrees",Field::number},{"sx",Field::number},{"sy",Field::number}});
    world.define("PlayerController2D",{{"facing",Field::integer},{"coyote",Field::integer},
        {"jump_buffer",Field::integer},{"squash",Field::integer},{"turns",Field::integer},
        {"walking_ticks",Field::integer},{"previous_input_mask",Field::integer}});
    world.define("EcsCapture",{{"frame",Field::integer},{"runtime_slot",Field::integer},
        {"runtime_generation",Field::integer},{"support_index",Field::integer}});

    world.define("RuntimeHandle2D",{{"slot",Field::integer},{"generation",Field::integer}});
    const auto insert=[&](const std::string& id,const char* kind,ecs::Entity source,const Box& box,Vec pivot){
        auto e=world.spawn();
        world.set(e,"RuntimeEntity",{{"id",id},{"kind",kind}});
        world.set(e,"RuntimeHandle2D",{{"slot",source.slot},{"generation",source.generation}});
        world.set(e,"Aabb2D",{{"x",box.x},{"y",box.y},{"w",box.w},{"h",box.h}});
        world.set(e,"Transform2D",{{"x",pivot.x},{"y",pivot.y},{"rotation_degrees",0},{"sx",1},{"sy",1}});
        return e;
    };
    const auto& body=live.body;
    const auto& hitbox=project.sprites.at(project.player.sprite).hitbox;
    const auto player=insert(project.player.id,"player",live.entity,body.bounds,
        {double(std::lround(body.bounds.x-hitbox.x)),double(std::lround(body.bounds.y-hitbox.y))});
    const auto& c=live.controller;
    const auto& in=c.previous;
    const int mask=int(in.left)|int(in.right)<<1|int(in.up)<<2|int(in.down)<<3|int(in.jump)<<4|int(in.interact)<<5;
    world.set(player,"Velocity2D",{{"x",body.velocity.x},{"y",body.velocity.y}});
    world.set(player,"GroundContact",{{"grounded",body.grounded}});
    world.set(player,"PlayerController2D",{{"facing",c.facing},{"coyote",c.coyote},{"jump_buffer",c.buffer},
        {"squash",c.squash},{"turns",c.turns},{"walking_ticks",c.steps},{"previous_input_mask",mask}});
    world.set(player,"EcsCapture",{{"frame",tick},{"runtime_slot",live.entity.slot},
        {"runtime_generation",live.entity.generation},{"support_index",body.support}});

    for(std::size_t i=0;i<project.actors.size();++i){
        const auto& npc=scene.inspectNpc(i);
        insert(project.actors[i].id,"actor",scene.npcHandle(i),npc.bounds,
               {double(npc.pivot.x),double(npc.pivot.y)});
    }
    for(std::size_t i=0;i<project.platforms.size();++i){
        const auto& box=scene.inspectPlatform(i).bounds;
        insert(project.platforms[i].id,"platform",scene.platformHandle(i),box,{box.x,box.y});
    }
    if (!project.staticColliders.empty()) {
        world.define("StaticCollider2D",{{"layer",Field::integer},{"mask",Field::integer}});
        for (std::size_t i=0;i<project.staticColliders.size();++i) {
            const auto& s=scene.inspectStaticCollider(i);
            const auto id=insert(project.staticColliders[i].id,"static_collider",scene.staticColliderHandle(i),
                                 s.bounds,{s.bounds.x,s.bounds.y});
            world.set(id,"StaticCollider2D",{{"layer",s.layer},{"mask",s.mask}});
        }
    }
    world.resolveTransforms2D();
    return world.snapshot();
}
}

void run(const Project& project, const Options& options, const std::vector<Input>& input) {
    runWithGraph(project, options, input, {});
}

void runWithGraph(const Project& sourceProject, const Options& options, const std::vector<Input>& input,
                  const std::filesystem::path& graphPath, bool neutralLighting) {
    std::optional<Project> live;
    if(!options.reloadSprites.empty()) live.emplace(sourceProject);
    const Project& project=live ? *live : sourceProject;
    const bool saveWork = !options.saveRoot.empty() || !options.saveSlot.empty() || options.resumeSave || options.autosave!=0;
    if(saveWork&&(!options.headless||options.saveRoot.empty()||options.saveSlot.empty()||options.autosave<0))
        throw std::runtime_error("MR_SAVE_OPTIONS: checkpoint storage needs headless mode, save root and slot");
    std::optional<game::visual::Session> visualGraph;
    if (!graphPath.empty()) {
        if (saveWork) throw std::runtime_error("GRAPH_SAVE: native graphs do not yet restore checkpoint state");
        { profile::Span timing("compile_visual_graph"); visualGraph.emplace(game::visual::load(graphPath)); }
        std::error_code err;
        const auto status = std::filesystem::symlink_status(options.output / "visual-graph.json", err);
        if (status.type() != std::filesystem::file_type::not_found)
            throw std::runtime_error("GRAPH_OUTPUT: visual-graph.json already exists or is inaccessible");
    }
    std::optional<checkpoint::Slot> slot;
    auto scene=[&]{ profile::Span timing("scene_init"); return Scene(project,!options.headless); }();
    int startFrame=0;
    bool recovered=false;
    if(saveWork){
        slot.emplace(options.saveRoot,options.saveSlot,project);
        if(options.resumeSave){
            auto saved=slot->load();
            startFrame=scene.restoreCheckpoint(saved.state);
            recovered=saved.backup;
        } else slot->requireVacant();
        if(startFrame>1000000000-options.frames)
            throw std::runtime_error("MR_SAVE_LIMIT: final checkpoint tick exceeds supported limit");
    }
    const auto& root = options.output;
    std::filesystem::create_directories(root);
    std::ofstream telemetry(root / "telemetry.json", std::ios::binary);
    if (!telemetry) throw std::runtime_error("cannot open telemetry.json");
    telemetry.exceptions(std::ios::badbit | std::ios::failbit);
    int capture = std::min(options.frames, options.capture);
    Json meta{{"version",1},{"fps",fps},{"resolution",{width,height}},{"seed",project.seed},
              {"scale",options.scale},{"frame_count",options.frames},{"gif_first_frame",options.frames - capture}};
    if(options.headless){
        meta.erase("scale");
        meta.erase("gif_first_frame");
        meta["visual_diagnostics"]=false;
    }
    if(saveWork){
        meta["start_frame"]=startFrame;
        meta["restored_from"]=options.resumeSave ? (recovered ? "backup" : "primary") : "new";
    }
    std::string prefix = meta.dump();
    prefix.pop_back();
    telemetry << prefix << ",\"frames\":[\n";
    std::optional<Gif> gif;
    std::vector<int16_t> samples;
    if(!options.headless){
        gif.emplace(root / "animation.gif", project.palette, options.scale);
        samples.reserve(options.frames * frameSamples);
    }
    for (int local = 0; local < options.frames; ++local) {
        const int f = startFrame + local;
        if(live && local==options.reloadAt){
            const auto candidate=loadProject(options.reloadSprites);
            if(checkpoint::projectSignature(candidate)!=checkpoint::projectSignature(project)||
               candidate.palette.colors!=project.palette.colors||candidate.sprites.size()!=project.sprites.size())
                throw std::runtime_error("MR_ART_RELOAD: incompatible gameplay or palette");
            for(const auto& [id,current]:project.sprites){
                const auto found=candidate.sprites.find(id);
                if(found==candidate.sprites.end()) throw std::runtime_error("MR_ART_RELOAD: sprite ID missing");
                const auto& patch=found->second;
                const auto& a=current.hitbox;const auto& b=patch.hitbox;
                if(a.x!=b.x||a.y!=b.y||a.w!=b.w||a.h!=b.h||
                   current.pivot.x!=patch.pivot.x||current.pivot.y!=patch.pivot.y)
                    throw std::runtime_error("MR_ART_RELOAD: pivot or collider mismatch");
            }
            // All records prevalidated. The Scene, ECS, RNG and audio are still live.
            live->sprites=candidate.sprites;
        }
        profile::setTick(f);
        profile::Span frameTiming("frame");
        { profile::Span timing("step"); scene.step(f,input.at(local)); }
        const bool last = local + 1 == options.frames;
        if (gif) {
            { profile::Span timing("audio_mix"); scene.mixer.frame(samples); }
            const bool inGif = f >= options.frames - capture;
            const bool screenshot = options.screenshots > 0 && f % options.screenshots == 0;
            const bool inspectVisual = f==options.visualFrame;
            std::vector<std::uint8_t> owners;
            if(inspectVisual)owners.resize(width*height);
            Canvas canvas = [&]{ profile::Span timing("render"); return scene.render(f,last || inGif || screenshot || inspectVisual,neutralLighting,owners); }();
            profile::Span encoding("encode_visual");
            if(inspectVisual){
                std::ofstream file(root / "visual.json",std::ios::binary);
                file.exceptions(std::ios::badbit | std::ios::failbit);
                file << scene.visualReport(f,owners).dump() << '\n';
            }
            if (inGif) gif->add(canvas);
            if (last) writePng(root / "screenshot.png", project.palette, canvas, options.scale);
            if (screenshot) {
                std::ostringstream name;
                name << "frame_" << std::setfill('0') << std::setw(5) << f << ".png";
                writePng(root / name.str(),project.palette,canvas,options.scale);
            }
        }
        if (local != 0) telemetry << ",\n";
        const auto tick=[&]{ profile::Span timing("events"); return scene.report(f); }();
        if (visualGraph) { profile::Span timing("visual_script"); visualGraph->observeFrame(tick); }
        { profile::Span timing("telemetry"); telemetry << tick.dump(); }
        if(options.exportEcs&&local==(options.ecsFrame<0?options.frames-1:options.ecsFrame)){
            profile::Span timing("ecs_snapshot");
            const auto snapshot=captureEcs(scene,project,f).dump();
            // The file is directly embeddable as the world value in an ECS batch.
            if(snapshot.size()>8*1024*1024-128)throw std::runtime_error("runtime ECS snapshot exceeds import limit");
            std::ofstream output(root / "world.ecs.json",std::ios::binary);
            output.exceptions(std::ios::badbit|std::ios::failbit);
            output << snapshot << '\n';
        }
        if(slot && (last || (options.autosave>0 && (f+1)%options.autosave==0)))
            { profile::Span timing("checkpoint"); slot->save(scene.checkpoint(f+1)); }
    }
    profile::setTick(-1);
    if (gif) {
        profile::Span timing("finish_media");
        gif->finish();
        writeWav(root / "audio.wav",samples);
    }
    telemetry << "\n]}\n";
    telemetry.close();
    if (visualGraph) {
        std::ofstream file(root / "visual-graph.json", std::ios::binary);
        file.exceptions(std::ios::badbit | std::ios::failbit);
        file << visualGraph->inspect().dump() << '\n';
    }
}
}
