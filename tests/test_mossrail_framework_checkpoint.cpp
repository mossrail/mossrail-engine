#include "core/scene.hpp"
#include "game/framework_checkpoint.hpp"
#include <stdexcept>

int main(int argc,char** argv) {
    if(argc!=2)return 2;
    const auto project=pixel::loadProject(argv[1]);
    pixel::Scene scene(project,false);
    pixel::game::framework::Checkpoints checkpoints(scene);
    const auto spawn=scene.checkpoint(1);
    pixel::Input input{};
    input.right=true;
    for(int tick=0;tick<18;++tick)scene.step(tick,input);
    if(scene.checkpoint(1)==spawn)return 3;
    checkpoints.restore(scene);
    if(scene.checkpoint(1)!=spawn||checkpoints.inspect()!=pixel::Json{{"captures",0},{"restores",1},{"next_frame",1}})
        return 4;

    for(int tick=18;tick<36;++tick)scene.step(tick,input);
    checkpoints.capture(scene,35);
    const auto marker=scene.checkpoint(36);
    for(int tick=36;tick<54;++tick)scene.step(tick,input);
    if(scene.checkpoint(36)==marker||marker==spawn)return 5;
    checkpoints.restore(scene);
    if(scene.checkpoint(36)!=marker||checkpoints.inspect()!=pixel::Json{{"captures",1},{"restores",2},{"next_frame",36}})
        return 6;
    scene.step(54,input);
    if(scene.report(54).at("frame")!=54||checkpoints.inspect().at("next_frame")!=36)return 7;
    pixel::Scene another(project,false);
    try {checkpoints.restore(another);}
    catch(const std::runtime_error&){return 0;}
    return 8;
}
