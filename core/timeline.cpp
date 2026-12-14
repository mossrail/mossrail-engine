#include "core/timeline.hpp"
#include <nlohmann/json.hpp>

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <set>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace pixel::timeline {
namespace {
using Json=nlohmann::json;
constexpr double bound=1e6;
constexpr double minDuration=1e-6;
constexpr std::uintmax_t maxBytes=8u*1024u*1024u;
[[noreturn]] void invalid(std::string text){ throw std::invalid_argument(std::move(text)); }
bool validTime(double t){return std::isfinite(t)&&std::abs(t)<=bound;}
bool near(double a,double b){
    const double scale=std::max(std::abs(a),std::abs(b));
    return a==b || std::abs(a-b)<=2*std::numeric_limits<double>::epsilon()*scale;
}
bool validName(std::string_view v){
    return !v.empty()&&v.size()<=128&&std::none_of(v.begin(),v.end(),[](unsigned char c){return c<32||c==127;});
}
Curve curveOf(std::string_view text){
    if(text=="step")return Curve::step;
    if(text=="linear")return Curve::linear;
    if(text=="ease")return Curve::ease;
    if(text=="ease-in")return Curve::easeIn;
    if(text=="ease-out")return Curve::easeOut;
    invalid("Unknown curve: "+std::string(text));
}
double eased(double u,Curve curve){
    switch(curve){
    case Curve::step: return 0;
    case Curve::linear: return u;
    case Curve::ease: return u*u*(3-2*u);
    case Curve::easeIn: return u*u*u;
    case Curve::easeOut: {const double r=1-u;return 1-r*r*r;}
    }
    invalid("Invalid curve");
}
double number(std::string_view text){
    double result=0;
    auto [end,err]=std::from_chars(text.data(),text.data()+text.size(),result);
    if(err!=std::errc{}||end!=text.data()+text.size()||!validTime(result))
        invalid("Expected a finite time in [-1000000,1000000] seconds");
    return result;
}
double readNumber(const Json& obj,std::string_view key){
    const auto& val=obj.at(key);
    if(!val.is_number())invalid(std::string(key)+" must be a number");
    return val.get<double>();
}
}

Clip::Clip(double duration,bool loop,std::vector<Track> tracks,std::vector<Marker> markers)
    :duration_(duration),loop_(loop),tracks_(std::move(tracks)),markers_(std::move(markers)){
    if(!validTime(duration_)||duration_<minDuration)invalid("duration must be from 0.000001 to 1000000 seconds");
    if(tracks_.size()>256)invalid("A clip may have at most 256 property tracks");
    if(markers_.size()>4096)invalid("A clip may have at most 4096 markers");
    std::set<std::string> names;
    for(const auto& track:tracks_){
        if(!validName(track.property)||!names.insert(track.property).second)invalid("A track needs a unique property name");
        if(track.keys.empty()||track.keys.size()>4096)invalid("A track may have 1–4096 keys");
        double prev=-1;
        for(const auto& key:track.keys){
            if(!validTime(key.time)||key.time<0||key.time>duration_||key.time<=prev||!std::isfinite(key.value))
                invalid("Keys must have finite values and strictly increasing times within clip duration: "+track.property);
            (void)eased(.5,key.curve);
            prev=key.time;
        }
    }
    for(const auto& m:markers_){
        if(!validName(m.name)||m.payload.size()>4096||!validTime(m.time)||m.time<0||m.time>duration_||(loop_&&m.time==duration_))
            invalid("A marker needs a name and a time within the clip (exclusive end for a loop)");
    }
}

Sample Clip::sample(double time) const {
    if(!validTime(time)||time<0)invalid("Sample time must be from 0 to 1000000 seconds");
    double at=std::min(time,duration_);
    if(loop_){
        const double roundedCycle=std::round(time/duration_);
        at=near(time,duration_*roundedCycle)?0.0:std::fmod(time,duration_);
    }
    Sample result{at,{}};
    for(const auto& track:tracks_){
        const auto end=std::upper_bound(track.keys.begin(),track.keys.end(),at,[](double t,const Key& key){return t<key.time;});
        double value;
        if(end==track.keys.begin())value=end->value;
        else if(end==track.keys.end())value=track.keys.back().value;
        else {
            const Key& a=*(end-1),&b=*end;
            const double u=std::clamp((at-a.time)/(b.time-a.time),0.0,1.0);
            value=std::lerp(a.value,b.value,eased(u,a.curve));
        }
        result.values.emplace(track.property,value);
    }
    return result;
}

std::vector<Event> Clip::events(double from,double to,std::size_t limit) const {
    if(!validTime(from)||!validTime(to)||to<0||from>to)invalid("Expected finite ordered event times and a nonnegative end time");
    std::vector<Event> out;
    const auto add=[&](double at,const Marker& m){
        if((at>from&&!near(at,from))&&(at<to||near(at,to))){
            if(out.size()>=limit)invalid("Too many events in requested interval");
            out.push_back({at,m.name,m.payload});
        }
    };
    for(const auto& m:markers_){
        if(!loop_){add(m.time,m);continue;}
        // Pad the integer estimates by one so representational rounding at a
        // loop boundary cannot drop an event. Actual times are tested by add.
        const auto first=std::max<std::int64_t>(0,static_cast<std::int64_t>(std::floor((from-m.time)/duration_))-1);
        const auto last=static_cast<std::int64_t>(std::floor((to-m.time)/duration_))+1;
        for(auto i=first;i<=last;++i)add(std::fma(static_cast<double>(i),duration_,m.time),m);
    }
    std::stable_sort(out.begin(),out.end(),[](const Event& a,const Event& b){return a.time<b.time;});
    return out;
}

Clip load(const std::filesystem::path& file){
    if(!std::filesystem::is_regular_file(file))invalid("Timeline must be a regular file");
    if(std::filesystem::file_size(file)>maxBytes)invalid("Timeline exceeds the 8 MiB data limit");
    std::ifstream stream(file,std::ios::binary);
    if(!stream)invalid("Cannot open timeline: "+file.string());
    const Json doc=Json::parse(stream);
    if(!doc.is_object()||!doc.contains("version")||!doc["version"].is_number_integer()||doc["version"]!=1)
        invalid("Expected timeline version 1");
    const auto& data=doc.at("tracks");
    if(!data.is_array()||data.size()>256)invalid("tracks must be an array of up to 256 property tracks");
    std::vector<Track> tracks;
    for(const auto& def:data){
        Track track{def.at("property").get<std::string>(),{}};
        const auto& keys=def.at("keys");
        if(!keys.is_array()||keys.empty()||keys.size()>4096)invalid("keys must be a nonempty array of up to 4096 entries");
        for(const auto& k:keys)track.keys.push_back({readNumber(k,"time"),readNumber(k,"value"),curveOf(k.value("curve",std::string("linear")))});
        tracks.push_back(std::move(track));
    }
    std::vector<Marker> markers;
    const auto markersJson=doc.value("markers",Json::array());
    if(!markersJson.is_array()||markersJson.size()>4096)invalid("markers must be an array of up to 4096 entries");
    for(const auto& e:markersJson)markers.push_back({readNumber(e,"time"),e.at("name").get<std::string>(),e.value("payload",std::string{})});
    return Clip(readNumber(doc,"duration"),doc.value("loop",false),std::move(tracks),std::move(markers));
}

int main(int argc,char** argv){
    constexpr std::string_view usage=R"(Usage:
  engine timeline validate TIMELINE.json
  engine timeline sample TIMELINE.json TIME [FROM]
TIME and FROM are seconds. With FROM, includes markers crossed in (FROM,TIME].
)";
    const std::string_view cmd=argc>=3?argv[2]:"--help";
    if(cmd=="--help"&&argc<=3){std::cout<<usage;return 0;}
    if(cmd=="validate"&&argc==4){(void)load(argv[3]);std::cout<<"valid\n";return 0;}
    if(cmd=="sample"&&(argc==5||argc==6)){
        const auto clip=load(argv[3]);
        const double to=number(argv[4]);
        const auto sample=clip.sample(to);
        Json result={{"time",sample.time},{"values",sample.values}};
        if(argc==6){
            Json crossed=Json::array();
            for(const auto& e:clip.events(number(argv[5]),to))
                crossed.push_back({{"time",e.time},{"name",e.name},{"payload",e.payload}});
            result["events"]=std::move(crossed);
        }
        std::cout<<result.dump()<<'\n';
        return 0;
    }
    invalid("Invalid timeline command. See engine timeline --help.");
}
}
