#include "project_codec.hpp"
#include "core/scene.hpp"
#include <memory>

namespace {
constexpr uint8_t snapshot[] = {
#include "portable_project.inc"
};
std::unique_ptr<pixel::Scene> scene;
auto& project() {
    static const auto p=pixel::portable_runtime::decode(snapshot);
    return p;
}
std::vector<int16_t> samples;
std::array<uint8_t,pixel::width*pixel::height*4> rgba;
std::string report;
int frame=0;
}
extern "C" {
void oficina_reset() {
    scene=std::make_unique<pixel::Scene>(project()); frame=0; samples.clear(); report.clear();
}
void oficina_step(unsigned keys) {
    if(!scene || frame>=100000000) return;
    scene->step(frame++, {bool(keys&1),bool(keys&2),bool(keys&4),bool(keys&8),bool(keys&16),bool(keys&32)});
    samples.clear(); scene->mixer.frame(samples);
}
const uint8_t* oficina_rgba() {
    if(!scene) return nullptr;
    const auto canvas=scene->render(frame>0?frame-1:0,true);
    for(size_t i=0;i<canvas.pixels.size();++i) {
        const auto c=project().palette.colors[canvas.pixels[i]];
        rgba[i*4]=c.r; rgba[i*4+1]=c.g; rgba[i*4+2]=c.b; rgba[i*4+3]=255;
    }
    return rgba.data();
}
const int16_t* oficina_audio() { return samples.data(); }
unsigned oficina_audio_samples() { return samples.size(); }
const char* oficina_report() {
    if(!scene) return nullptr;
    report=scene->report(frame>0?frame-1:0).dump();
    return report.c_str();
}
unsigned oficina_report_size() { return report.size(); }
int oficina_frame() { return frame; }
int oficina_width() { return pixel::width; }
int oficina_height() { return pixel::height; }
}
