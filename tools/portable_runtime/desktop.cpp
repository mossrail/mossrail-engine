// Native replay harness for the same compiled scene used by Web/Android.
#include "parsers/data.hpp"
#include <iostream>

extern "C" {
void oficina_reset();
void oficina_step(unsigned);
const uint8_t* oficina_rgba();
const int16_t* oficina_audio();
unsigned oficina_audio_samples();
const char* oficina_report();
int oficina_width();
int oficina_height();
}
namespace {
template<class T> uint32_t hash(const T* p,size_t n) {
    uint32_t h=2166136261u;
    for(size_t i=0;i<n;++i) {
        uint32_t val=static_cast<uint32_t>(p[i]);
        for(size_t b=0;b<sizeof(T);++b) h=(h^((val>>(8*b))&255))*16777619u;
    }
    return h;
}
}
int main() {
    oficina_reset();
    unsigned mask=0;
    while(std::cin>>mask) {
        if(mask>63) return 2;
        oficina_step(mask);
        auto pixels=oficina_rgba();
        const auto* audio=oficina_audio();
        auto state=pixel::Json::parse(oficina_report());
        std::cout<<pixel::Json{{"frame",hash(pixels,oficina_width()*oficina_height()*4)},
                                {"audio",hash(audio,oficina_audio_samples())},
                                {"state",state}}.dump()<<'\n';
    }
    return !std::cin.eof();
}
