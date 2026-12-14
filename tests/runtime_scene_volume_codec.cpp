#include "tools/portable_runtime/project_codec.hpp"
#include <cstdlib>
namespace { void require(bool value){if(!value)std::abort();} }
int main() {
    pixel::Project in, out;
    in.areaVolumes.emplace_back(pixel::AreaVolume2D{"alpha","Área A",{-42,24.5,3,18}});
    in.sceneEffects={{11.25,-83.1},{71,4,255},91.2,.33,.42,47,51,241,true,false,true};
    auto rev=pixel::portable_runtime::snapshotVersion;
    pixel::portable_runtime::Writer writer;
    writer(rev,in);
    pixel::portable_runtime::Reader reader(writer.bytes);
    uint32_t decoded{};
    reader(decoded,out);
    require(decoded==0x3350464f && reader.remaining()==0);
    require(out.areaVolumes.size()==1 && out.areaVolumes.front().id=="alpha" && out.areaVolumes.front().label=="Área A");
    const auto& b=out.areaVolumes.front().bounds;
    require(b.x==-42&&b.y==24.5&&b.w==3&&b.h==18);
    const auto& e=out.sceneEffects;
    require(e.origin.x==11.25&&e.origin.y==-83.1&&e.color.r==71&&e.color.g==4&&e.color.b==255);
    require(e.radius==91.2&&e.power==.33&&e.level==.42&&e.rate==47&&e.midi==51&&e.loopTicks==241);
    require(e.light&&!e.particles&&e.audio);
}
