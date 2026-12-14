#include "author/mix.hpp"
#include "author/rig.hpp"
#include <algorithm>
#include <bit>
#include <cmath>

namespace pixel::author {
namespace {
uint32_t le(std::span<const uint8_t> bytes,int count) {
    uint32_t value=0;
    for (int n=0;n<count;++n) value|=uint32_t(bytes[n])<<(8*n);
    return value;
}
size_t bus(std::string_view name) {
    auto found=std::ranges::find(busNames,name);
    if (found==busNames.end()) throw Error("unknown audio bus: "+std::string(name),"/audio");
    return found-busNames.begin();
}
Song loadSong(const Json& spec,const Path& root) {
    Song result;
    if (spec.is_null()) return result;
    only(spec,{"tracks","scale","loop"},"/audio/music");
    auto& tracks=required(spec,"tracks","/audio/music");
    list(tracks,4,4,"/audio/music/tracks");
    for (size_t c=0;c<4;++c)
        if (!tracks[c].is_null()) result[c]=parseMml(readText(dependencyPath(root,string(tracks[c],"/audio/music/tracks"))),
                                                     spec.value("scale",std::string("chromatic")),c);
    return result;
}
}
std::vector<int16_t> readWav(const Path& path) {
    auto bytes=readBytes(path);
    auto data=std::span(bytes);
    auto tag=[&](size_t offset,size_t len){return std::string_view(reinterpret_cast<const char*>(bytes.data()+offset),len);};
    if (bytes.size()<12 || tag(0,4)!="RIFF" || tag(8,4)!="WAVE" || le(data.subspan(4),4)+8ull!=data.size())
        throw Error("invalid RIFF WAV: "+path.string());
    std::span<const uint8_t> pcm;
    int channels=0;
    for (size_t pos=12;pos+8<=data.size();) {
        auto kind=tag(pos,4);
        size_t size=le(data.subspan(pos+4),4);
        if (size+(size&1)>data.size()-pos-8) throw Error("truncated WAV chunk");
        auto body=data.subspan(pos+8,size);
        if (kind=="fmt ") {
            if (size<16 || le(body,2)!=1 || le(body.subspan(4),4)!=sampleRate || le(body.subspan(14),2)!=16)
                throw Error("WAV requires 48 kHz 16-bit PCM");
            channels=le(body.subspan(2),2);
            if ((channels!=1 && channels!=2) || le(body.subspan(12),2)!=uint32_t(channels*2))
                throw Error("WAV requires mono or stereo");
        } else if (kind=="data") pcm=body;
        pos+=8+size+(size&1);
    }
    if (pcm.empty() || !channels || pcm.size()%(channels*2)) throw Error("unaligned or missing PCM WAV data");
    std::vector<int16_t> result(pcm.size()/(channels*2));
    for (size_t i=0;i<result.size();++i) {
        int value=0;
        for (int c=0;c<channels;++c) value+=std::bit_cast<int16_t>(uint16_t(le(pcm.subspan((i*channels+c)*2),2)));
        result[i]=static_cast<int16_t>(value/channels);
    }
    return result;
}
ProductionMix::ProductionMix(const Json& spec,const Path& root,int ticks,uint32_t seed)
    :song(loadSong(spec.value("music",Json()),root)),
     music(song,seed^0xd2a5f6e3u,spec.contains("music") && spec["music"].value("loop",false)),
     random(seed^0x41b8d874u) {
    only(spec,{"music","buses","duck","cues","zones","reduced"},"/audio");
    reduced=spec.value("reduced",false);
    auto sourceHash=[&](const Json& reference) {
        if (!reference.is_null()) {
            auto name=string(reference,"/audio");
            sources.push_back({{"kind","audio"},{"file",name},{"sha256",hash(readBytes(dependencyPath(root,name)))}});
        }
    };
    if (spec.contains("music")) for (const auto& track:spec["music"]["tracks"]) sourceHash(track);
    auto ambiences=spec.value("zones",Json::array());
    list(ambiences,0,16,"/audio/zones");
    for (const auto& z:ambiences) {
        only(z,{"id","at","size","wav","gain","seam_samples","fade_ms"},"/audio/zones");
        auto id=string(z.at("id"),"/audio/zones/id");
        if (id.empty() || std::ranges::any_of(zones,[&](const Zone& zone){return zone.id==id;}))
            throw Error("invalid or duplicate audio zone id","/audio/zones/id");
        Point size=point(z.at("size"),"/audio/zones/size");
        if (size.x<1 || size.y<1) throw Error("positive zone size required","/audio/zones/size");
        auto name=string(z.at("wav"),"/audio/zones/wav");
        const auto& samples=loadSample(root,name);
        sourceHash(name);
        if (samples.size()<4) throw Error("zone loop needs at least four samples","/audio/zones/wav");
        int maxSeam=std::min<size_t>(48000,samples.size()/2);
        auto seam=integer(z.value("seam_samples",Json(std::min(2400,maxSeam))),2,maxSeam,"/audio/zones/seam_samples");
        auto fade=integer(z.value("fade_ms",Json(150)),5,5000,"/audio/zones/fade_ms");
        zones.push_back({id,point(z.at("at"),"/audio/zones/at"),size,&samples,size_t(seam),
                         real(z.value("gain",Json(.6)),0,4,"/audio/zones/gain"),0.,1./(fade*48)});
    }
    master.reserve(ticks*frameSamples);
    for (auto& stem:stems) stem.reserve(ticks*frameSamples);
    auto gains=spec.value("buses",Json::object());
    if (!gains.is_object()) throw Error("expected bus gain map","/audio/buses");
    for (const auto& [name,value]:gains.items()) base[bus(name)]=real(value,0,4,"/audio/buses");
    if (spec.contains("duck")) {
        auto& d=spec["duck"];
        only(d,{"source","target","amount","attack","release"},"/audio/duck");
        duckSource=bus(d.value("source",std::string("sfx")));
        duckTarget=bus(d.value("target",std::string("music")));
        if (duckSource==duckTarget) throw Error("duck source and target must differ","/audio/duck");
        reduction=real(d.value("amount",Json(.6)),0,1,"/audio/duck/amount");
        attack=real(d.value("attack",Json(.005)),0,2,"/audio/duck/attack");
        release=real(d.value("release",Json(.15)),0,4,"/audio/duck/release");
    }
    auto catalog=spec.value("cues",Json::object());
    if (!catalog.is_object() || catalog.size()>64) throw Error("invalid cue map","/audio/cues");
    for (const auto& [name,tracks]:catalog.items()) {
        list(tracks,1,8,"/audio/cues");
        auto& cue=cues[name];
        for (const auto& track:tracks) {
            only(track,{"bus","sfx","wav","gain","filter"},"/audio/cues");
            Layer layer;
            layer.bus=bus(track.value("bus",std::string("sfx")));
            layer.gain=real(track.value("gain",Json(1)),0,4,"/audio/cues/gain");
            if (track.contains("sfx")==track.contains("wav")) throw Error("cue layer needs one of sfx or wav","/audio/cues");
            if (track.contains("sfx")) {
                sourceHash(track["sfx"]);
                layer.sound=loadSfx(dependencyPath(root,string(track["sfx"],"/audio/cues/sfx")));
            } else {
                sourceHash(track["wav"]);
                layer.wav=&loadSample(root,string(track["wav"],"/audio/cues/wav"));
            }
            if (track.contains("filter")) {
                auto& filter=track["filter"];
                only(filter,{"type","hz"},"/audio/cues/filter");
                auto type=string(required(filter,"type","/audio/cues/filter"),"/audio/cues/filter/type");
                if (type!="lowpass" && type!="highpass") throw Error("unknown filter","/audio/cues/filter/type");
                layer.highpass=type=="highpass";
                double hz=real(required(filter,"hz","/audio/cues/filter"),20,16000,"/audio/cues/filter/hz");
                layer.alpha=-std::expm1(-6.283185307179586*hz/sampleRate);
            }
            cue.push_back(layer);
        }
    }
}
const std::vector<int16_t>& ProductionMix::loadSample(const Path& root,const std::string& source) {
    auto file=dependencyPath(root,source);
    if (!files.contains(file)) {
        auto pcm=readWav(file);
        size_t total=pcm.size();
        for (const auto& [path,samples]:files) total+=samples.size();
        if (total>48000*180) throw Error("WAV dependencies exceed 180 seconds","/audio/wav");
        files.emplace(file,std::move(pcm));
    }
    return files.at(file);
}
Json ProductionMix::zoneState() const {
    Json state=Json::array();
    for (const auto& z:zones) state.push_back({{"id",z.id},{"envelope",z.current},{"loop_period",z.wav->size()-z.seam}});
    return state;
}
void ProductionMix::trigger(std::string_view name) {
    auto cue=cues.find(std::string(name));
    if (cue==cues.end()) throw Error("unknown audio cue: "+std::string(name),"/audio/cues");
    for (auto layer:cue->second) {
        if (active.size()==64) {++dropped;continue;}
        active.push_back({layer,layer.wav?std::nullopt:std::optional<Voice>(std::in_place,layer.sound,random.next())});
    }
}
void ProductionMix::tick(int tick,const Json& track,std::span<const int16_t> replay,Point listener) {
    std::array<double,frameSamples> accumulated{};
    music.rawFrame(accumulated);
    auto gain=base, next=base;
    for (size_t i=0;i<busNames.size();++i) {
        gain[i]=real(interpolate(track,tick,busNames[i],base[i]),0,4,"/mix");
        next[i]=real(interpolate(track,tick+1,busNames[i],base[i]),0,4,"/mix");
        for (const auto& key:track) {
            if (key["tick"].get<int>()>tick) break;
            if (key.contains(busNames[i]) && key.value("curve",std::string("linear"))=="step") next[i]=gain[i];
            else if (key.contains(busNames[i])) next[i]=real(interpolate(track,tick+1,busNames[i],base[i]),0,4,"/mix");
        }
    }
    const double a=attack? -std::expm1(-1/(attack*sampleRate)):1;
    const double r=release? -std::expm1(-1/(release*sampleRate)):1;
    auto pcm=[](double sample,Peak& p) {
        p.peak=std::max(p.peak,std::abs(sample));
        p.clips+=std::abs(sample)>1;
        return int16_t(std::lround(std::clamp(sample,-1.,1.)*32767));
    };
    for (int i=0;i<frameSamples;++i) {
        std::array<double,4> values{accumulated[i]+(replay.empty()?0:replay[i]/32767.),0,0,0};
        for (auto& z:zones) {
            bool inside=listener.x>=z.at.x && listener.y>=z.at.y &&
                listener.x<z.at.x+z.size.x && listener.y<z.at.y+z.size.y;
            z.current=std::clamp(z.current+(inside?z.ramp:-z.ramp),0.,1.);
            const auto& pcm=*z.wav;
            size_t at=z.age+z.seam;
            double sample=pcm[at];
            if (at>=pcm.size()-z.seam) {
                size_t cross=at-(pcm.size()-z.seam);
                sample=std::lerp(sample,double(pcm[cross]),double(cross)/(z.seam-1));
            }
            if (++z.age==pcm.size()-z.seam) z.age=0;
            values[1]+=sample/32768.*z.gain*z.current;
        }
        for (auto& item:active) {
            double s=0;
            if (item.voice && item.voice->age<item.voice->duration) s=item.voice->next();
            if (item.layer.wav && item.age<item.layer.wav->size()) s=(*item.layer.wav)[item.age]/32768.;
            ++item.age;
            item.filter+=(s-item.filter)*item.layer.alpha;
            values[item.layer.bus]+=(item.layer.highpass?s-item.filter:item.filter)*item.layer.gain;
        }
        for (size_t b=0;b<values.size();++b) values[b]*=std::lerp(gain[b],next[b],double(i)/frameSamples);
        if (reduced) {
            values[0]*=.35;
            values[1]*=.20;
            values[2]*=.65;
        }
        double goal=std::min(1.,std::abs(values[duckSource])*3)*reduction;
        duck+=(goal-duck)*(goal>duck?a:r);
        values[duckTarget]*=1-duck;
        double sum=0;
        for (size_t b=0;b<values.size();++b) {
            sum+=values[b];
            stems[b].push_back(pcm(values[b],peaks[b]));
        }
        master.push_back(pcm(sum,total));
    }
    std::erase_if(active,[](const Active& item){
        size_t duration=item.voice?size_t(item.voice->duration):item.layer.wav->size();
        return item.age>duration+800 || (item.age>=duration && std::abs(item.filter)<.0001);
    });
}
Json ProductionMix::write(const Path& output) const {
    auto stats=[](const Peak& p){return Json{{"peak_before_clamp",p.peak},{"clipped_samples",p.clips}};};
    writeWav(output/"audio.wav",master);
    Json report{{"version",1},{"samples",master.size()},{"rate",sampleRate},{"master",stats(total)},
                {"dropped_layers",dropped},{"stems",Json::object()}};
    if (!zones.empty()) report["zones"]=zoneState();
    if (reduced) report["reduced"]=true;
    for (size_t b=0;b<stems.size();++b) {
        auto name=std::string(busNames[b]);
        auto file=name+".wav";
        writeWav(output/file,stems[b]);
        report["stems"][name]=stats(peaks[b]);
        report["stems"][name]["file"]=file;
    }
    writeText(output/"mix.json",report.dump(2)+"\n");
    return report;
}
}
