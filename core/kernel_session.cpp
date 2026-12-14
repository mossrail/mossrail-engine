#include "core/kernel_session.hpp"
#include "core/kernel_clock.hpp"
#include "core/kernel_jobs.hpp"
#include "core/kernel_memory.hpp"
#include "core/kernel_modules.hpp"
#include "core/kernel_platform.hpp"
#include "core/kernel_registry.hpp"
#include "core/kernel_resources.hpp"
#include "core/project.hpp"
#include "core/scene.hpp"
#include "parsers/data.hpp"

#include <array>
#include <filesystem>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string_view>

namespace pixel::kernel {
namespace {
constexpr auto Schedule = "mossrail.kernel-schedule/v1";
constexpr auto Report = "mossrail.native-kernel/v1";
constexpr std::uint64_t Simulation = 1;
constexpr std::uint64_t Presentation = 2;
constexpr std::uint64_t FixedNs = 16666667;
constexpr std::uint64_t MaxFrameNs = 100000000;
constexpr std::uint64_t MaxTicks = 3600;

void require(bool valid,const char* note) {
    if(!valid) throw std::invalid_argument(std::string("MR_KERNEL_PLAN: ")+note);
}
std::uint64_t bounded(const Json& v,std::uint64_t lo,std::uint64_t hi) {
    require(v.is_number_integer(),"integer expected");
    if(!v.is_number_unsigned()) require(v.get<std::int64_t>()>=0,"negative number");
    auto x=v.get<std::uint64_t>();
    require(lo<=x&&x<=hi,"integer outside the authorized schedule budget");
    return x;
}
struct FrameRequest {
    std::uint64_t ns, mask;
    std::string reload;
};
struct RuntimePlan {
    std::uint64_t num=1,den=1,maxSteps=4;
    std::vector<FrameRequest> frames;
    Json modules;
};
RuntimePlan plan(const Json& j) {
    require(j.is_object()&&(j.size()==4||j.size()==5)&&j.value("schema","")==Schedule&&j.contains("scale")&&j.contains("max_steps")&&j.contains("frames"),"invalid schedule fields");
    auto& scale=j.at("scale");auto& frames=j.at("frames");
    require(scale.is_array()&&scale.size()==2&&frames.is_array()&&frames.size()>=1&&frames.size()<=600,"invalid scale or frame count");
    require(j.size()==4||j.contains("modules"),"unknown schedule field");
    RuntimePlan out;
    out.modules=moduleOrder(j.value("modules",Json::array({"clock","jobs","registry","resources","simulation","presentation","data-extension"})));
    require(out.modules.size()==7,"kernel replay requires its installed simulation, presentation and data-extension modules");

    out.num=bounded(scale[0],0,8);out.den=bounded(scale[1],1,8);
    out.maxSteps=bounded(j.at("max_steps"),1,8);
    for(const auto& row:frames) {
        require(row.is_object()&&row.size()>=2&&row.size()<=3&&row.contains("elapsed_ns")&&row.contains("paused"),"invalid frame fields");
        auto dt=bounded(row.at("elapsed_ns"),0,1000000000);
        auto pause=bounded(row.at("paused"),0,3);
        std::string reload;
        if(row.size()==3) {
            require(row.contains("reload")&&row.at("reload").is_string(),"invalid immutable resource payload");
            reload=row.at("reload").get<std::string>();
            require(!reload.empty()&&reload.size()<=128,"resource payload exceeds tick budget");
        }
        out.frames.push_back({dt,pause,std::move(reload)});
    }
    return out;
}
const char* arch(Architecture a) {
    switch(a) {
        case Architecture::x86_64:return "x86_64";
        case Architecture::arm64:return "arm64";
        case Architecture::wasm32:return "wasm32";
        default:return "unknown";
    }
}
Json describe(const ClockStep& x) {
    return {{"steps",x.steps},{"step_ns",x.step_ns},{"alpha",{x.alpha_num,x.alpha_den}},
            {"dropped_ns",x.dropped_ns},{"input_clamped_ns",x.input_clamped_ns},
            {"active_mask",x.active_mask},{"total_steps",x.total_steps}};
}
Json runKernelSession(const Project& project,const std::vector<Input>& inputs,const RuntimePlan& request) {
    Scene scene(project,false);
    ClockConfig fixed{ClockMode::Fixed,FixedNs,MaxFrameNs,
                      static_cast<std::uint32_t>(request.maxSteps),
                      static_cast<std::uint32_t>(request.num),static_cast<std::uint32_t>(request.den)};
    ClockConfig variable=fixed;variable.mode=ClockMode::Variable;
    Clock ticks(fixed,Simulation),presentation(variable,Presentation);
    const auto cfg=parse_config("workers=2\nlevel=info\nheadless=true");
    require(cfg.error==ConfigError::none,"internal kernel configuration invalid");
    Json states=Json::array(),events=Json::array(),logs=Json::array();
    Logger logger{[](void* p,std::string_view line){
        static_cast<Json*>(p)->push_back(Json::parse(line));return true;
    }, &logs, cfg.data.level};
    require(logger.write(Level::info,0,"KERNEL_START","Fixed simulation and variable presentation ready")==LogResult::written,
            "kernel logger did not capture start");
    struct TickEvent { std::size_t request; int from, to; std::uint64_t elapsed; };
    struct RecordCommand {int simulation_tick;};
    using Batch=StagedBatch<TickEvent,RecordCommand,2>;
    OrderedJobs<Batch> jobs(cfg.data.workers,16);
    int delivered=-1;
    std::size_t outstanding=0;
    auto consume=[&](){
        auto next=jobs.next();
        require(next.has_value()&&!next->cancelled&&!next->error&&bool(next->value),"job did not complete");
        const auto& messages=next->value->messages();
        require(messages.size()==2&&messages[0].index()==0&&messages[1].index()==1,"missing event or ordered command");
        const auto& value=std::get<0>(messages[0]);
        delivered=std::get<1>(messages[1]).simulation_tick;
        require(delivered==value.to,"command mismatched staged event");
        events.push_back({{"ticket",next->ticket},{"plan_frame",value.request},
                          {"simulation_from",value.from},{"simulation_to",value.to},
                          {"presentation_elapsed_ns",value.elapsed},{"recorded_tick",delivered}});
        --outstanding;
    };
    Registry registry;
    registry.addType("kernel.player.v1","Player2D",{{"x","number"},{"y","number"},{"grounded","boolean"}});
    registry.addType("kernel.presentation.v1","Presentation2D",{{"logical_ns","integer"}});
    registry.addComponent("component.player","RuntimePlayer","kernel.player.v1");
    registry.addComponent("component.presentation","RuntimePresentation","kernel.presentation.v1");
    registry.addSystem("system.simulation","Simulation",{"component.player"},{"component.player"});
    registry.addSystem("system.presentation","Presentation",{"component.player","component.presentation"},{"component.presentation"});
    const auto schema=registry.snapshot();
    Registry restoredRegistry;
    restoredRegistry.recover(schema);
    require(restoredRegistry.snapshot()==schema,"reflected registry recovery differs");
    auto invalid=schema;
    invalid["systems"].back()["writes"]=Json::array({"component.invalid"});
    bool registryRejected=false;
    try {restoredRegistry.recover(invalid);} catch(const std::runtime_error&) {registryRejected=true;}
    require(registryRejected&&restoredRegistry.snapshot()==schema,"invalid registry changed active types");
    ResourceStore resources;
    require(resources.replace(0,ResourceAssets{{"scene/policy",{1}}}).status==ResourceStatus::Applied,
            "initial resource publication failed");
    const auto original=resources.snapshot();
    Json publications=Json::array();
    int frame=0;
    std::uint64_t presentationNs=0;
    auto previous=scene.inspectPlayer().body.bounds;
    auto current=previous;
    for(std::size_t i=0;i<request.frames.size();++i) {
        if(outstanding==16) consume();
        const auto& row=request.frames[i];
        const auto tick=ticks.advance(row.ns,row.mask);
        const auto display=presentation.advance(row.ns,row.mask);
        const int from=frame;
        if(tick.active_mask&Simulation) {
            for(std::uint32_t j=0;j<tick.steps;++j){
                require(static_cast<std::size_t>(frame)<inputs.size(),"simulation exceeds tick budget");
                previous=current;
                scene.step(frame,inputs[static_cast<std::size_t>(frame)]);
                current=scene.inspectPlayer().body.bounds;
                ++frame;
            }
        }
        const auto pdelta=(display.active_mask&Presentation)?display.step_ns:0;
        presentationNs+=pdelta;
        const auto alpha=static_cast<double>(tick.alpha_num)/static_cast<double>(tick.alpha_den);
        const auto position=(tick.active_mask&Simulation)
            ? Json{previous.x+(current.x-previous.x)*alpha,previous.y+(current.y-previous.y)*alpha}
            : Json{current.x,current.y};
        if(!row.reload.empty()){
            const auto revision=resources.snapshot()->revision;
            const auto message=row.reload;
            require(resources.loadAsync(revision,[message](){
                ResourceBytes bytes(message.begin(),message.end());
                return ResourceAssets{{"scene/policy",std::move(bytes)}};
            }).status==ResourceStatus::Started,"async resource loader not admitted");
            const auto committed=resources.finish(true);
            require(committed.status==ResourceStatus::Applied||committed.status==ResourceStatus::Unchanged,
                    "async resource publication failed");
            publications.push_back({{"timeline",i},{"before",revision},{"after",committed.revision}});
        }
        const TickEvent e{i,from,frame,pdelta};
        const auto ticket=jobs.submit([e]{Batch out;out.emit(e);out.command({e.to});return out;});
        (void)ticket;
        ++outstanding;
        const auto visibleResource=resources.snapshot();
        const auto* policy=visibleResource->find("scene/policy");
        require(policy!=nullptr,"active presentation resource absent");
        states.push_back({{"frame",i},{"simulation_steps",frame-from},{"simulation_tick",frame},
                          {"fixed",describe(tick)},{"variable",describe(display)},{"presentation_ns",presentationNs},
                          {"interpolated_bounds_origin",position},{"resource_revision",visibleResource->revision},{"live_resource_bytes",policy->size()}});
    }
    jobs.close();
    while(outstanding) consume();
    require(delivered==frame,"ordered command stream lost final tick");
    const auto retained=resources.snapshot();
    require(resources.replace(0,ResourceAssets{{"scene/policy",{255}}}).status==ResourceStatus::Stale,
            "stale resource revision was accepted");
    require(resources.loadAsync(retained->revision,[]{throw std::runtime_error("fixed resource failure");return ResourceAssets{};}).status==ResourceStatus::Started,
            "bounded failure probe not admitted");
    require(resources.finish(true).status==ResourceStatus::LoadFailed&&resources.snapshot()==retained,
            "failed resource reload changed active snapshot");
    require(original->revision==1&&original->find("scene/policy")&&original->find("scene/policy")->at(0)==1,
            "old immutable resource handle changed");

    Arena<4096> arena;
    using Record=std::array<std::int16_t,16>;
    require(arena.allocate(sizeof(Record),alignof(Record))!=nullptr,"arena reservation failed");
    Pool<Record,4> pool;
    auto old=pool.create();require(old.has_value(),"pool construction failed");
    require(pool.release(*old),"pool release failed");
    auto again=pool.create();
    require(again.has_value()&&old->index==again->index&&old->generation!=again->generation&&pool.get(*old)==nullptr,
            "pool did not revoke stale handle");
    require(pool.release(*again)&&pool.stats().live==0,"pool leak detected");
    Record a{},b{},vector{},simple{};
    for(std::size_t i=0;i<a.size();++i){a[i]=static_cast<std::int16_t>(i%2?32000:-32000);b[i]=static_cast<std::int16_t>(i%2?1200:-1200);}
    const auto simd=saturating_add(a,b,vector);
    (void)saturating_add(a,b,simple,true);
    require(vector==simple&&vector[0]==-32768&&vector[1]==32767,"SIMD saturation differs from reference");

    auto checkpoint=scene.checkpoint(frame);
    Scene recovered(project,false);
    require(recovered.restoreCheckpoint(checkpoint)==frame&&recovered.checkpoint(frame)==checkpoint,
            "native scene checkpoint differs after recovery");
    require(logger.write(Level::info,frame,"KERNEL_STOP","Native scene and registry snapshots verified")==LogResult::written,
            "kernel logger did not capture stop");
    constexpr auto host=platform();
    constexpr auto devices=capabilities();
    return {{"schema",Report},{"lifecycle",{"ready","running","draining","stopped"}},
            {"scene_ticks",frame},{"scene_state",scene.report(std::max(0,frame-1))},{"scene_checkpoint_roundtrip",true},
            {"trace",states},{"events",events},{"logs",logs},{"modules",request.modules},{"registry",schema},{"invalid_registry_preserved",registryRejected},
            {"resources",{{"publications",publications},{"last_revision",retained->revision},
                        {"stale_rejected",true},{"failure_preserved",true},{"original_snapshot_preserved",true}}},
            {"memory",{{"arena_used",arena.stats().used},{"pool_reused",true},{"pool_live",pool.stats().live},
                       {"simd_backend",std::string(simd.backend)},{"vector_elements",simd.vector_elements},{"scalar_reference_equal",true}}},
            {"platform",{{"architecture",arch(host.architecture)},{"pointer_bits",host.pointer_bits},
                         {"monotonic_clock",devices.monotonic_clock},{"window_opened",devices.window_opened},
                         {"audio_device_opened",devices.audio_device_opened},{"gpu_context_opened",devices.gpu_context_opened}}}};
}

}

int main(int argc,char** argv) {
    if(argc==2||(argc==3&&std::string_view(argv[2])=="--help")) {
        std::cout<<"engine kernel replay PROJECT SCHEDULE.json INPUT.json\n";
        return 0;
    }
    try {
        require(argc==6&&std::string_view(argv[2])=="replay","usage: engine kernel replay PROJECT SCHEDULE.json INPUT.json");
        const std::filesystem::path schedule=argv[4];
        require(std::filesystem::is_regular_file(schedule)&&std::filesystem::file_size(schedule)<=256*1024,"schedule must be a local bounded file");
        const auto request=plan(readData(schedule));
        auto project=loadProject(argv[3]);
        const std::filesystem::path replay=argv[5];
        require(std::filesystem::is_regular_file(replay)&&std::filesystem::file_size(replay)<=256*1024,"input must be a local bounded file");
        const auto inputs=loadInput(replay,MaxTicks);
        const auto result=runKernelSession(project,inputs,request);
        std::cout<<result.dump()<<'\n';
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<Json{{"ok",false},{"diagnostics",Json::array({{{"code","MR_KERNEL_REPLAY"},{"severity","error"},{"message",e.what()}}})}}.dump()<<'\n';
        return 2;
    }
}
}
