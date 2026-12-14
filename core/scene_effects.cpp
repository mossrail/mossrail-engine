#include "core/scene_effects.hpp"
#include "audio/audio.hpp"
#include "graphics/graphics.hpp"
#include <algorithm>
#include <array>
#include <cmath>

namespace pixel {
namespace {
int nearest(const Palette& palette,double red,double green,double blue) {
    int index=0;
    double best=1e12;
    for(int i=0;i<int(palette.colors.size());++i) {
        auto c=palette.colors[i];
        double r=c.r-red,g=c.g-green,b=c.b-blue,score=2*r*r+4*g*g+3*b*b;
        if(score<best){best=score;index=i;}
    }
    return index;
}
double seeded(std::uint32_t i) {
    auto x=(i+1u)*0x9e3779b1u;
    x=(x^(x>>16))*0x45d9f3bu;
    return double(x^(x>>16))/4294967296.0;
}
}

void renderSceneEffects2D(const SceneEffects2D& fx,Canvas& canvas,const Palette& palette,
                          Point camera,int tick,bool neutralLighting) {
    if (!fx.active()||palette.colors.empty())return;
    const double x=fx.origin.x-camera.x,y=fx.origin.y-camera.y;
    const double t=double(tick%fx.loopTicks)/fps;
    if(fx.light&&!neutralLighting&&fx.power>0) {
        const int left=std::max(0,int(std::floor(x-fx.radius))),right=std::min(width,int(std::ceil(x+fx.radius)));
        const int top=std::max(0,int(std::floor(y-fx.radius))),bottom=std::min(height,int(std::ceil(y+fx.radius)));
        if (left<right&&top<bottom) {
            // 16 intensity steps, palette-quantized, amortized over the viewport.
            std::array<std::array<uint8_t,64>,17> table{};
            for(int s=0;s<=16;++s)for(int i=0;i<int(palette.colors.size());++i) {
                const auto c=palette.colors[i];
                const auto a=double(s)/16;
                table[s][i]=s==0?i:nearest(palette,c.r+(255-c.r)*fx.color.r*a/255.,
                                                     c.g+(255-c.g)*fx.color.g*a/255.,
                                                     c.b+(255-c.b)*fx.color.b*a/255.);
            }
            for(int py=top;py<bottom;++py)for(int px=left;px<right;++px) {
                const auto distance=std::hypot(px+.5-x,py+.5-y);
                const auto s=std::clamp(int(std::lround(16*fx.power*(1-distance/fx.radius))),0,16);
                auto& index=canvas.pixels[py*width+px];
                index=table[s][index];
            }
        }
    }
    if(fx.particles) {
        constexpr auto life=.8;
        const int last=int(std::floor(t*fx.rate));
        const int color=nearest(palette,fx.color.r,fx.color.g,fx.color.b);
        for(int i=std::max(0,last-int(std::ceil(life*fx.rate)));i<=last;++i) {
            const auto age=t-double(i)/fx.rate;
            if(age<0||age>=life)continue;
            const auto dx=(seeded(3*i)-.5)*72*age,dy=-(16+seeded(3*i+1)*47)*age+18*age*age;
            const int tone=palette.shade(color,age>.5?-2:age>.25?-1:0);
            canvas.rect(int(std::floor(x+dx+.5)),int(std::floor(y+dy+.5)),2,2,tone);
        }
    }
}

void playSceneEffects2D(const SceneEffects2D& fx,int tick,Mixer& mixer) {
    if(!fx.audio||fx.level<=0||tick%std::max(fx.loopTicks,fps/2)!=0)return;
    Sfx note;
    note.from=note.to=440*std::exp2((fx.midi-69)/12.);
    note.gain=fx.level*.25;note.attack=.02;note.decay=.44;note.sustain=.005;note.release=.05;
    mixer.trigger(note);
}
}
