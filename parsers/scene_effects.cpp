#include "core/scene_effects.hpp"
#include <cmath>
#include <stdexcept>

namespace pixel {
namespace {
[[noreturn]] void invalid(const char* field) {
    throw std::runtime_error(std::string("invalid authored scene effects: ") + field);
}
double number(const Json& object, const char* field, double low, double high) {
    if (!object.contains(field) || !object[field].is_number()) invalid(field);
    const auto v=object[field].get<double>();
    if (!std::isfinite(v) || v<low || v>high) invalid(field);
    return v;
}
int integer(const Json& object,const char* field,int low,int high) {
    const auto v=number(object,field,low,high);
    if (std::floor(v)!=v) invalid(field);
    return int(v);
}
bool flag(const Json& object,const char* field) {
    if (!object.contains(field)||!object[field].is_boolean()) invalid(field);
    return object[field].get<bool>();
}
int channel(char h) {
    if(h>='0'&&h<='9')return h-'0';
    if(h>='A'&&h<='F')return h-'A'+10;
    if(h>='a'&&h<='f')return h-'a'+10;
    invalid("color");
}
}

SceneEffects2D parseSceneEffects2D(const Json& scene) {
    SceneEffects2D out{};
    if (!scene.contains("editor_effects")) return out;
    const auto& fx=scene.at("editor_effects");
    if(!fx.is_object()||fx.size()!=11||integer(fx,"version",1,1)!=1)invalid("version/fields");
    if(!fx.contains("anchor")||!fx["anchor"].is_array()||fx["anchor"].size()!=2)invalid("anchor");
    for(auto& v:fx["anchor"])if(!v.is_number()||std::abs(v.get<double>())>1e6||!std::isfinite(v.get<double>()))invalid("anchor");
    out.origin={fx["anchor"][0].get<double>(),fx["anchor"][1].get<double>()};
    out.light=flag(fx,"light");out.particles=flag(fx,"particles");out.audio=flag(fx,"audio");
    out.radius=number(fx,"radius",4,512);out.power=number(fx,"power",0,1);
    out.level=number(fx,"level",0,.5);out.midi=integer(fx,"midi",24,96);out.rate=integer(fx,"rate",1,48);
    if (!fx.contains("color")||!fx["color"].is_string())invalid("color");
    const auto& color=fx["color"].get_ref<const std::string&>();
    if(color.size()!=7||color[0]!='#')invalid("color");
    out.color={uint8_t(channel(color[1])*16+channel(color[2])),
               uint8_t(channel(color[3])*16+channel(color[4])),
               uint8_t(channel(color[5])*16+channel(color[6]))};
    out.loopTicks=2*fps;
    if(scene.contains("visual")&&scene["visual"].is_object()&&scene["visual"].contains("motion")) {
        const auto& motion=scene["visual"]["motion"];
        if(!motion.is_object())invalid("visual.motion");
        out.loopTicks=int(std::lround(number(motion,"duration",.05,120)*fps));
    }
    return out;
}

}
