#include "core/runtime_check.hpp"
#include "core/scene_graph.hpp"
#include "core/timeline.hpp"
#include "physics/query.hpp"
#include <nlohmann/json.hpp>
#include <iostream>
#include <stdexcept>
#include <string_view>
namespace pixel {
int runtimeCheckMain(int argc,char** argv) {
    if(argc==3&&std::string_view(argv[2])=="--help") {
        std::cout<<"engine runtime-check  # deterministic native stack trace in JSON\n";return 0;
    }
    if(argc!=2) throw std::invalid_argument("usage: engine runtime-check");
    std::vector<scene_graph::Node> nodes{
        {"actor",std::string("stage"),{}},
        {"stage",{},{{20,10},90,{1,1}}}};
    auto actorPosition=[&](double x) {
        nodes[0].local.position.x=x;
        const auto poses=scene_graph::resolve(nodes);
        return Vec{poses.at(0).tx,poses.at(0).ty};
    };
    const timeline::Clip clip(1, false, {{"x",{{0,0},{1,8}}}}, {{.5,"footfall","pata"}});
    std::vector<query::AreaPair> previous;
    auto trace = nlohmann::json::array();
    for(int tick=0;tick<=8;++tick) {
        const double t=tick/8.0;
        const double x=clip.sample(t).values.at("x");
        const auto world=actorPosition(x);
        const Box actor{world.x,world.y,1,1};
        const query::World physics({{1,actor,1,2,false},{2,{19,13,4,4},2,1,true}});
        const auto overlaps=physics.overlap(actor,{.mask=2,.bodies=false,.areas=true});
        auto transitions=physics.areaChanges(previous);
        auto markers=nlohmann::json::array();
        for(const auto& m:clip.events(tick==0 ? -1 : (tick-1)/8.0,t)) markers.push_back(m.name);
        trace.push_back({{"world",{world.x,world.y}},{"overlap",!overlaps.empty()},
                         {"enter",!transitions.entered.empty()},{"exit",!transitions.exited.empty()},
                         {"markers",std::move(markers)}});
        previous=std::move(transitions.current);
    }
    std::cout << trace.dump() << '\n';
    return 0;
}
}
