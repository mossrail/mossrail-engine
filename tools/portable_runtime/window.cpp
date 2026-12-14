#include <SDL.h>
#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string_view>

extern "C" {
void oficina_reset();
void oficina_step(unsigned);
const uint8_t* oficina_rgba();
const int16_t* oficina_audio();
unsigned oficina_audio_samples();
const char* oficina_report();
int oficina_frame();
int oficina_width();
int oficina_height();
}

namespace {
struct SDLHost {
    SDL_Window* window{};
    SDL_Renderer* renderer{};
    SDL_Texture* texture{};
    SDL_AudioDeviceID audio{};
    ~SDLHost(){
        if(audio) SDL_CloseAudioDevice(audio);
        if(texture) SDL_DestroyTexture(texture);
        if(renderer) SDL_DestroyRenderer(renderer);
        if(window) SDL_DestroyWindow(window);
        SDL_Quit();
    }
};
void command(bool ok) { if(!ok) throw std::runtime_error(SDL_GetError()); }
unsigned keys(const std::array<bool, SDL_NUM_SCANCODES>& pressed) {
    return (pressed[SDL_SCANCODE_LEFT]||pressed[SDL_SCANCODE_A]?1:0) |
           (pressed[SDL_SCANCODE_RIGHT]||pressed[SDL_SCANCODE_D]?2:0) |
           (pressed[SDL_SCANCODE_UP]||pressed[SDL_SCANCODE_W]?4:0) |
           (pressed[SDL_SCANCODE_DOWN]||pressed[SDL_SCANCODE_S]?8:0) |
           (pressed[SDL_SCANCODE_SPACE]?16:0) |
           (pressed[SDL_SCANCODE_E]?32:0);
}
}
int main(int argc,char** argv) {
    int smoke=0;
    if(argc!=1) {
        if(argc!=3 || std::string_view(argv[1])!="--smoke") return 2;
        auto arg=std::string_view(argv[2]);
        const auto [end,e]=std::from_chars(arg.data(),arg.data()+arg.size(),smoke);
        if(e!=std::errc{} || end!=arg.data()+arg.size() || smoke<2 || smoke>240) return 2;
    }
    try {
        SDLHost h;
        command(SDL_Init(SDL_INIT_VIDEO|SDL_INIT_EVENTS|SDL_INIT_TIMER)==0);
        SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY,"0");
        const int width=oficina_width(),height=oficina_height();
        h.window=SDL_CreateWindow("Oficina | Estação 06",SDL_WINDOWPOS_CENTERED,SDL_WINDOWPOS_CENTERED,
                                  width*3,height*3,SDL_WINDOW_RESIZABLE|SDL_WINDOW_ALLOW_HIGHDPI);
        command(h.window!=nullptr);
        h.renderer=SDL_CreateRenderer(h.window,-1,0); command(h.renderer!=nullptr);
        command(SDL_RenderSetLogicalSize(h.renderer,width,height)==0);
        h.texture=SDL_CreateTexture(h.renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STREAMING,width,height);
        command(h.texture!=nullptr);
        if(SDL_InitSubSystem(SDL_INIT_AUDIO)==0){
            SDL_AudioSpec spec{}; spec.freq=48000; spec.format=AUDIO_S16SYS; spec.channels=1; spec.samples=1024;
            h.audio=SDL_OpenAudioDevice(nullptr,0,&spec,nullptr,0);
            if(h.audio) SDL_PauseAudioDevice(h.audio,0);
        }
        const auto hz=SDL_GetPerformanceFrequency();
        uint64_t last=SDL_GetPerformanceCounter();
        std::array<bool, SDL_NUM_SCANCODES> pressed{};
        bool run=true;
        double accumulated=0;
        int frames=0,renders=0;
        oficina_reset();
        while(run) {
            // Test uses the same SDL event queue as the interactive player rather than calling engine input directly.
            if(smoke && frames==0) {
                SDL_Event event{};
                event.type=SDL_KEYDOWN; event.key.keysym.scancode=SDL_SCANCODE_RIGHT;
                command(SDL_PushEvent(&event)==1);
            }
            SDL_Event event{};
            while(SDL_PollEvent(&event)){
                if(event.type==SDL_QUIT) run=false;
                if(event.type==SDL_WINDOWEVENT && event.window.event==SDL_WINDOWEVENT_FOCUS_LOST) {
                    pressed.fill(false); if(h.audio) SDL_ClearQueuedAudio(h.audio);
                }
                if(event.type==SDL_KEYDOWN || event.type==SDL_KEYUP) {
                    const auto key=event.key.keysym.scancode;
                    if(key>=0 && key<SDL_NUM_SCANCODES) pressed[key]=event.type==SDL_KEYDOWN;
                    if(event.type==SDL_KEYDOWN && !event.key.repeat){
                        if(key==SDL_SCANCODE_ESCAPE) run=false;
                        if(key==SDL_SCANCODE_R){oficina_reset(); if(h.audio) SDL_ClearQueuedAudio(h.audio);}
                    }
                }
            }
            auto now=SDL_GetPerformanceCounter();
            accumulated+=smoke?1.00001:std::min(.10,double(now-last)/hz)*60.;
            last=now;
            for(int i=0; accumulated>=1. && i<6; ++i,accumulated-=1.) {
                oficina_step(keys(pressed)); ++frames;
                if(h.audio && SDL_GetQueuedAudioSize(h.audio)<48000/3) {
                    const auto* sample=oficina_audio();
                    SDL_QueueAudio(h.audio,sample,oficina_audio_samples()*sizeof(*sample));
                }
            }
            command(SDL_UpdateTexture(h.texture,nullptr,oficina_rgba(),width*4)==0);
            command(SDL_RenderClear(h.renderer)==0);
            command(SDL_RenderCopy(h.renderer,h.texture,nullptr,nullptr)==0);
            SDL_RenderPresent(h.renderer); ++renders;
            if(smoke && frames>=smoke) {
                std::cout<<"{\"renders\":"<<renders<<",\"state\":"<<oficina_report()<<"}\n";
                return oficina_frame()!=smoke;
            }
            if(!smoke) SDL_Delay(5);
        }
    } catch(const std::exception& e) { std::cerr<<"oficina-player: "<<e.what()<<'\n'; return 1; }
    return 0;
}
