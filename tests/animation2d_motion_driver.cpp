// Test exact state-local samples in the installed 2D animation motion planner.
#include "author/animation2d_motion.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

using pixel::Json;
using pixel::author::animation2d::MotionPlan;

int main() {
    auto plan=Json::parse(R"({
      "version":1,"initial":"idle",
      "states":{
        "idle":{"clip":"Stand"},
        "locomotion":{"blend":{"parameter":"speed","points":[{"at":0,"clip":"Walk"},{"at":1,"clip":"Run"}]}}
      },
      "transitions":[
        {"from":"idle","to":"locomotion","when":{"parameter":"speed","op":"ge","value":0.25},"ticks":4},
        {"from":"locomotion","to":"idle","when":{"parameter":"stop","op":"eq","value":true},"ticks":0}
      ]
    })");
    MotionPlan motion(plan);
    assert(motion.clips()==(std::set<std::string>{"Stand","Walk","Run"}));
    auto tick=motion.step(0,{{"speed",0},{"stop",false}});
    assert(tick.size()==1 && tick[0].clip=="Stand" && tick[0].tick==0 && tick[0].weight==1.);
    tick=motion.step(1,{{"speed",.5},{"stop",false}});
    assert(tick.size()==3 && tick[0].clip=="Stand" && tick[0].tick==1 && tick[0].weight==.75);
    assert(tick[1].clip=="Walk" && tick[1].tick==0 && tick[1].weight==.125);
    assert(tick[2].clip=="Run" && tick[2].tick==0 && tick[2].weight==.125);
    // Stop becomes true during the uninterrupted crossfade.
    tick=motion.step(2,{{"speed",.25},{"stop",true}});
    assert(motion.inspect()["state"]=="locomotion" && tick[0].weight==.5);
    assert(tick[1].weight==.375 && tick[2].weight==.125);
    (void)motion.step(3,{{"speed",.5},{"stop",true}});
    tick=motion.step(4,{{"speed",1.55},{"stop",true}});
    assert(tick.size()==1 && tick[0].clip=="Run" && tick[0].tick==3 && tick[0].weight==1.);
    assert(motion.inspect()["transition"]["weight"]==1.);
    tick=motion.step(5,{{"speed",.5},{"stop",true}});
    assert(tick.size()==1 && tick[0].clip=="Stand" && tick[0].tick==0 && tick[0].weight==1.);
    assert(motion.inspect()["transition"]["ticks"]==0);
    try { (void)motion.step(6,{{"speed",std::numeric_limits<double>::infinity()},{"stop",false}}); assert(false); }
    catch(const std::runtime_error&) {}
    assert(motion.inspect()["frame"]==5);
    (void)motion.step(6,{{"speed",.1},{"stop",false}});

    auto extreme=plan;
    extreme["initial"]="locomotion";
    extreme["states"]["locomotion"]["blend"]["points"][0]["at"]=-1e308;
    extreme["states"]["locomotion"]["blend"]["points"][1]["at"]=1e308;
    MotionPlan scaled(extreme);
    tick=scaled.step(0,{{"speed",0},{"stop",false}});
    assert(tick.size()==2 && tick[0].weight==.5 && tick[1].weight==.5);
    auto invalid=plan;
    invalid["states"]["locomotion"]["blend"]["points"][1]["at"]=0.;
    try { MotionPlan malformed(invalid); assert(false); }
    catch(const std::runtime_error&) {}
    invalid=plan;
    invalid["transitions"][0]["ticks"]=std::uint64_t(-1);
    try { MotionPlan malformed(invalid); assert(false); }
    catch(const std::runtime_error&) {}
    std::cout<<"Animation motion: native clips, parameter interpolation, deterministic crossfade and strict limits.\n";
}
