#pragma once
#include "audio/audio.hpp"
#include "author/io.hpp"
#include <map>
#include <algorithm>

namespace pixel::author {
inline constexpr std::array<std::string_view,4> busNames{"music","ambience","sfx","voice_ui"};
std::vector<int16_t> readWav(const Path& file);
class ProductionMix {
public:
    ProductionMix(const Json& spec,const Path& root,int ticks,uint32_t seed);
    void trigger(std::string_view cue);
    void tick(int tick,const Json& track,std::span<const int16_t> replay = {},Point listener = {});
    const Json& dependencies() const {return sources;}
    Json zoneState() const;
    Json write(const Path& output) const;
    std::span<const int16_t> latest() const {return std::span<const int16_t>(master).last(std::min(master.size(),size_t(frameSamples)));}
private:
    struct Layer {
        size_t bus{};
        Sfx sound;
        const std::vector<int16_t>* wav{};
        double gain{1},alpha{1};
        bool highpass{};
    };
    struct Active {
        Layer layer;
        std::optional<Voice> voice;
        size_t age{};
        double filter{};
    };
    struct Zone {
        std::string id;
        Point at,size;
        const std::vector<int16_t>* wav;
        size_t seam;
        double gain,current{},ramp;
        size_t age{};
    };
    std::vector<Zone> zones;
    Json sources=Json::array();
    bool reduced{};
    const std::vector<int16_t>& loadSample(const Path& root,const std::string& source);
    struct Peak {double peak{};uint64_t clips{};};
    Song song;
    Mixer music;
    Random random;
    std::map<std::string,std::vector<Layer>> cues;
    std::map<Path,std::vector<int16_t>> files;
    std::vector<Active> active;
    std::array<std::vector<int16_t>,4> stems;
    std::vector<int16_t> master;
    std::array<double,4> base{1,1,1,1};
    std::array<Peak,4> peaks;
    Peak total;
    int duckSource=2,duckTarget=0,dropped{};
    double reduction=0,attack=.005,release=.15,duck=0;
};
}
