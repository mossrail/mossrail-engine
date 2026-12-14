#include "core/scene.hpp"
#include <algorithm>
#include <cmath>
#include <initializer_list>
#include <limits>
#include <stdexcept>

namespace pixel {
namespace {
[[noreturn]] void malformed(std::string_view field) {
    throw std::runtime_error("MR_SAVE_STATE: invalid "+std::string(field));
}
void object(const Json& value,std::initializer_list<const char*> fields,std::string_view label) {
    if(!value.is_object()||value.size()!=fields.size())malformed(label);
    for(const auto* field:fields)if(!value.contains(field))malformed(field);
}
void array(const Json& value,std::size_t count,std::string_view label) {
    if(!value.is_array()||value.size()!=count)malformed(label);
}
std::int64_t integer(const Json& value,std::int64_t lo,std::int64_t hi,std::string_view field) {
    if(!value.is_number_integer())malformed(field);
    if(value.is_number_unsigned()){
        const auto x=value.get<std::uint64_t>();
        if(hi<0||x>static_cast<std::uint64_t>(hi))malformed(field);
    }
    const auto x=value.get<std::int64_t>();
    if(x<lo||x>hi)malformed(field);
    return x;
}
double real(const Json& value,std::string_view field,double lo=-1e5,double hi=1e5) {
    if(!value.is_number())malformed(field);
    const auto number=value.get<double>();
    if(!std::isfinite(number)||number<lo||number>hi)malformed(field);
    return number;
}
bool flag(const Json& value,std::string_view field) {
    if(!value.is_boolean())malformed(field);
    return value.get<bool>();
}
Json xy(Vec v) { return {v.x,v.y}; }
Json aabb(Box b) { return {b.x,b.y,b.w,b.h}; }
Vec readVec(const Json& j,std::string_view name) {
    array(j,2,name);
    return {real(j[0],name),real(j[1],name)};
}
Box readBox(const Json& j,Box expected,std::string_view name) {
    array(j,4,name);
    const Box box{real(j[0],name),real(j[1],name),real(j[2],name),real(j[3],name)};
    if(box.w!=expected.w||box.h!=expected.h)malformed(name);
    return box;
}
}

Json Scene::checkpoint(int nextFrame) const {
    const auto& body=playerBody();
    const auto& ctl=controller();
    const auto& in=ctl.previous;
    const int mask=int(in.left)|int(in.right)<<1|int(in.up)<<2|int(in.down)<<3|int(in.jump)<<4|int(in.interact)<<5;
    Json scene{{"next_frame",nextFrame},{"rng",rng.state},{"camera",xy(camera)},{"goal",goal},
               {"dialogue_age",dialogueAge},{"speaker",speaker?Json(speaker->id):Json(nullptr)},
               {"body",{{"bounds",aabb(body.bounds)},{"velocity",xy(body.velocity)},{"grounded",body.grounded},{"support",body.support}}},
               {"control",{{"facing",ctl.facing},{"coyote",ctl.coyote},{"buffer",ctl.buffer},{"squash",ctl.squash},
                 {"turns",ctl.turns},{"steps",ctl.steps},{"input",mask}}},
               {"platforms",Json::array()},{"pickups",Json::array()},{"particles",Json::array()},{"visibility",Json::array()}};
    for(const auto& entity:platformEntities)scene["platforms"].push_back(aabb(runtime.require<RuntimePlatform2D>(entity).bounds));
    for(const auto& pickup:pickups)scene["pickups"].push_back(pickup.collected);
    for(const auto& part:particles)scene["particles"].push_back({xy(part.at),xy(part.speed),part.life,part.color});
    if(p.genre==Genre::rogue){
        for(const auto& row:visibility){
            std::string cells;
            for(const auto value:row)cells.push_back(static_cast<char>('0'+value));
            scene["visibility"].push_back(std::move(cells));
        }
    }
    return scene;
}

int Scene::restoreCheckpoint(const Json& scene) {
    if(soundEnabled)malformed("gameplay-only checkpoint requires headless mode");
    object(scene,{"next_frame","rng","camera","goal","dialogue_age","speaker","body","control",
                  "platforms","pickups","particles","visibility"},"scene");
    const int tick=integer(scene.at("next_frame"),1,1000000000,"next_frame");
    const auto rngState=static_cast<uint32_t>(integer(scene.at("rng"),1,UINT32_MAX,"rng"));
    const auto savedCamera=readVec(scene.at("camera"),"camera");
    if(savedCamera.x<0||savedCamera.x>std::max(0,int(p.map.front().size())*tile-width)||
       savedCamera.y<0||savedCamera.y>std::max(0,int(p.map.size())*tile-height))malformed("camera");
    const auto savedGoal=flag(scene.at("goal"),"goal");
    const int age=integer(scene.at("dialogue_age"),0,1100000000,"dialogue_age");
    const Actor* actor=nullptr;
    const auto& id=scene.at("speaker");
    if(!id.is_null()){
        if(!id.is_string())malformed("speaker");
        const auto found=std::find_if(p.actors.begin(),p.actors.end(),[&](const Actor& value){return id==value.id;});
        if(found==p.actors.end()||found->dialogue.empty())malformed("speaker");
        actor=&*found;
    }

    const auto& b=scene.at("body");
    object(b,{"bounds","velocity","grounded","support"},"body");
    Body body{readBox(b.at("bounds"),playerHitbox,"bounds"),readVec(b.at("velocity"),"velocity"),
              flag(b.at("grounded"),"grounded"),
              static_cast<int>(integer(b.at("support"),-1,
                 static_cast<int>((p.genre==Genre::platformer?platformEntities.size():npcEntities.size())+activePlayerStatics.size())-1,"support"))};
    const auto& c=scene.at("control");
    object(c,{"facing","coyote","buffer","squash","turns","steps","input"},"control");
    const auto bits=integer(c.at("input"),0,63,"input");
    PlayerController2D ctl{{bool(bits&1),bool(bits&2),bool(bits&4),bool(bits&8),bool(bits&16),bool(bits&32)},
        static_cast<int>(integer(c.at("facing"),-1,1,"facing")),
        static_cast<int>(integer(c.at("coyote"),0,p.rules.coyote+1,"coyote")),
        static_cast<int>(integer(c.at("buffer"),0,p.rules.buffer+1,"buffer")),
        static_cast<int>(integer(c.at("squash"),0,9,"squash")),
        static_cast<int>(integer(c.at("turns"),0,tick,"turns")),
        static_cast<int>(integer(c.at("steps"),0,tick,"steps"))};
    if(!ctl.facing)malformed("facing");

    const auto& boxes=scene.at("platforms");
    array(boxes,platformEntities.size(),"platforms");
    std::vector<Box> restoredBoxes;
    for(std::size_t i=0;i<platformEntities.size();++i)restoredBoxes.push_back(readBox(boxes[i],p.platforms[i].bounds,"platform"));
    const auto& loot=scene.at("pickups");
    array(loot,pickups.size(),"pickups");
    std::vector<bool> collected;
    for(const auto& value:loot)collected.push_back(flag(value,"pickup"));

    const auto& vfx=scene.at("particles");
    if(!vfx.is_array()||vfx.size()>256)malformed("particles");
    std::vector<Particle> restoredParticles;
    for(const auto& item:vfx){
        array(item,4,"particle");
        restoredParticles.push_back({readVec(item.at(0),"particle.at"),readVec(item.at(1),"particle.speed"),
          static_cast<int>(integer(item.at(2),1,29,"particle.life")),
          static_cast<int>(integer(item.at(3),0,static_cast<int>(p.palette.colors.size())-1,"particle.color"))});
    }

    auto restoredVisibility=visibility;
    const auto& fog=scene.at("visibility");
    array(fog,p.genre==Genre::rogue?visibility.size():0,"visibility");
    for(std::size_t y=0;y<fog.size();++y){
        if(!fog[y].is_string())malformed("visibility.row");
        const auto& row=fog[y].get_ref<const std::string&>();
        if(row.size()!=visibility[y].size())malformed("visibility.width");
        for(std::size_t x=0;x<row.size();++x){
            if(row[x]<'0'||row[x]>'2')malformed("visibility.cell");
            restoredVisibility[y][x]=static_cast<uint8_t>(row[x]-'0');
        }
    }

    // No partial restore: all checkpoint data has been validated.
    playerBody()=body;
    updateAreaVolumes(false);
    controller()=ctl;
    for(std::size_t i=0;i<platformEntities.size();++i)runtime.require<RuntimePlatform2D>(platformEntities[i]).bounds=restoredBoxes[i];
    for(std::size_t i=0;i<pickups.size();++i)pickups[i].collected=collected[i];
    visibility=std::move(restoredVisibility);
    particles=std::move(restoredParticles);
    camera=savedCamera;
    cameraPixel={int(std::lround(camera.x)),int(std::lround(camera.y))};
    rng.state=rngState;
    goal=savedGoal;
    speaker=actor;
    dialogueAge=age;
    return tick;
}
}
