#include "core/pose3d.hpp"
#include "core/skin3d.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <stdexcept>
#include <string_view>
#include <type_traits>
#include <utility>

namespace pixel::pose3d {
namespace {
constexpr std::size_t maxJoints=4096, maxKeys=200000, maxTimes=256, maxPoseJoints=16384;
constexpr std::uintmax_t maxBytes=8u*1024u*1024u;
constexpr auto noParent=std::numeric_limits<std::size_t>::max();
[[noreturn]] void invalid(std::string why) { throw std::invalid_argument(std::move(why)); }
bool validId(std::string_view s) {
    return !s.empty() && s.size()<=128 && std::none_of(s.begin(),s.end(),[](unsigned char c){return c<32||c==127;});
}
void validate(Vec3 v) {
    if (!std::isfinite(v.x)||!std::isfinite(v.y)||!std::isfinite(v.z)) invalid("Vector must be finite");
}
Mat4 finite(Mat4 m) {
    if (!std::all_of(m.value.begin(),m.value.end(),[](double x){return std::isfinite(x);}))
        invalid("3D world matrix overflow");
    return m;
}
Quat negate(Quat q) { return {-q.x,-q.y,-q.z,-q.w}; }
double dot(Quat a, Quat b) { return a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w; }
Vec3 interpolate(Vec3 a, Vec3 b, double t) {
    return {std::lerp(a.x,b.x,t),std::lerp(a.y,b.y,t),std::lerp(a.z,b.z,t)};
}
Quat interpolate(Quat a, Quat b, double t) { return slerp(a,b,t); }
template<class T> void validateChannel(std::optional<Channel<T>>& channel, double duration, std::size_t& total) {
    if (!channel) return;
    auto& c=*channel;
    if (c.interpolation!=Interpolation::step && c.interpolation!=Interpolation::linear)
        invalid("Unsupported interpolation");
    if (c.keys.empty() || c.keys.size()>maxKeys-total) invalid("Invalid channel key count");
    total+=c.keys.size();
    double previous=-1;
    for (auto& key:c.keys) {
        if (!std::isfinite(key.time)||key.time<0||key.time>duration||key.time<=previous)
            invalid("Key times must strictly increase within the clip duration");
        previous=key.time;
        if constexpr(std::is_same_v<T,Quat>) key.value=normalize(key.value);
        else validate(key.value);
    }
}
template<class T> T sampleChannel(const Channel<T>& c, double t) {
    const auto end=std::upper_bound(c.keys.begin(),c.keys.end(),t,[](double s,const Key<T>& k){return s<k.time;});
    if (end==c.keys.begin()) return end->value;
    const auto& a=*(end-1);
    if (end==c.keys.end() || c.interpolation==Interpolation::step || t==a.time) return a.value;
    return interpolate(a.value,end->value,(t-a.time)/(end->time-a.time));
}
void fields(const Json& j, std::initializer_list<std::string_view> allowed, std::string_view name) {
    if (!j.is_object()) invalid(std::string(name)+" must be an object");
    for (auto it=j.begin();it!=j.end();++it)
        if (std::find(allowed.begin(),allowed.end(),it.key())==allowed.end()) invalid("Unknown "+std::string(name)+" field: "+it.key());
}
const Json& required(const Json& j, std::string_view key) {
    const auto it=j.find(key);
    if (it==j.end()) invalid("Missing field: "+std::string(key));
    return *it;
}
void array(const Json& j, std::size_t limit, std::string_view name) {
    if (!j.is_array()||j.size()>limit) invalid(std::string(name)+" must be a bounded array");
}
double number(const Json& j) {
    if (!j.is_number()) invalid("Expected a number");
    const double v=j.get<double>();
    if (!std::isfinite(v)) invalid("Expected a finite number");
    return v;
}
Vec3 vector(const Json& j) {
    if (!j.is_array()||j.size()!=3) invalid("Expected vector [x,y,z]");
    return {number(j[0]),number(j[1]),number(j[2])};
}
Quat quaternion(const Json& j) {
    if (!j.is_array()||j.size()!=4) invalid("Expected quaternion [x,y,z,w]");
    return {number(j[0]),number(j[1]),number(j[2]),number(j[3])};
}
std::string id(const Json& j) {
    if (!j.is_string()||!validId(j.get_ref<const std::string&>())) invalid("Joint ID must contain 1–128 non-control bytes");
    return j.get<std::string>();
}
Transform readTransform(const Json& j) {
    fields(j,{"translation","rotation","scale"},"rest transform");
    Transform r;
    if (j.contains("translation")) r.translation=vector(j["translation"]);
    if (j.contains("rotation")) r.rotation=quaternion(j["rotation"]);
    if (j.contains("scale")) r.scale=vector(j["scale"]);
    return r;
}
template<class T,class F> Channel<T> readChannel(const Json& j,F parseValue,std::size_t& remaining) {
    fields(j,{"interpolation","keys"},"channel");
    Channel<T> c;
    if (j.contains("interpolation")) {
        const auto& m=j["interpolation"];
        if (m=="step") c.interpolation=Interpolation::step;
        else if (m!="linear") invalid("interpolation must be step or linear");
    }
    const auto& keys=required(j,"keys");
    array(keys,remaining,"keys"); remaining-=keys.size();
    c.keys.reserve(keys.size());
    for (const auto& k:keys) {
        if (!k.is_array() || k.size()!=2) invalid("Expected key [time, value]");
        c.keys.push_back({number(k[0]),parseValue(k[1])});
    }
    return c;
}
Json json(Vec3 v) { return {v.x,v.y,v.z}; }
Json json(Quat q) { return {q.x,q.y,q.z,q.w}; }
Json json(const Transform& t) {
    return {{"translation",json(t.translation)},{"rotation",json(t.rotation)},{"scale",json(t.scale)}};
}
}

Quat normalize(Quat q) {
    if (!std::isfinite(q.x)||!std::isfinite(q.y)||!std::isfinite(q.z)||!std::isfinite(q.w))
        invalid("Quaternion must be finite");
    const double m=std::max({std::abs(q.x),std::abs(q.y),std::abs(q.z),std::abs(q.w)});
    if (m==0) invalid("Quaternion must not be zero");
    q={q.x/m,q.y/m,q.z/m,q.w/m};
    const double norm=std::sqrt(dot(q,q));
    return {q.x/norm,q.y/norm,q.z/norm,q.w/norm};
}
Quat slerp(Quat a, Quat b, double f) {
    if (!std::isfinite(f)||f<0||f>1) invalid("SLERP fraction must be in [0,1]");
    a=normalize(a); b=normalize(b);
    double d=dot(a,b);
    if (d<0) { b=negate(b); d=-d; }
    d=std::clamp(d,0.0,1.0);
    if (d>0.9995) {
        return normalize({std::lerp(a.x,b.x,f),std::lerp(a.y,b.y,f),std::lerp(a.z,b.z,f),std::lerp(a.w,b.w,f)});
    }
    const double angle=std::acos(d), inv=1/std::sin(angle);
    const double p=std::sin((1-f)*angle)*inv, q=std::sin(f*angle)*inv;
    return normalize({a.x*p+b.x*q,a.y*p+b.y*q,a.z*p+b.z*q,a.w*p+b.w*q});
}
Mat4 fromLocal(const Transform& t) {
    validate(t.translation); validate(t.scale);
    const auto [x,y,z,w]=normalize(t.rotation);
    const auto [sx,sy,sz]=t.scale;
    const auto [tx,ty,tz]=t.translation;
    return finite(Mat4{{(1-2*(y*y+z*z))*sx,2*(x*y+w*z)*sx,2*(x*z-w*y)*sx,0,
                        2*(x*y-w*z)*sy,(1-2*(x*x+z*z))*sy,2*(y*z+w*x)*sy,0,
                        2*(x*z+w*y)*sz,2*(y*z-w*x)*sz,(1-2*(x*x+y*y))*sz,0,
                        tx,ty,tz,1}});
}
Mat4 compose(const Mat4& p,const Mat4& l) {
    Mat4 out;
    for (std::size_t c=0;c<4;++c)
        for (std::size_t r=0;r<4;++r) {
            double sum=0;
            for (std::size_t k=0;k<4;++k) sum+=p.value[k*4+r]*l.value[c*4+k];
            out.value[c*4+r]=sum;
        }
    return finite(out);
}
Vec3 transformPoint(const Mat4& m,Vec3 p) {
    const Vec3 v{m.value[0]*p.x+m.value[4]*p.y+m.value[8]*p.z+m.value[12],
                 m.value[1]*p.x+m.value[5]*p.y+m.value[9]*p.z+m.value[13],
                 m.value[2]*p.x+m.value[6]*p.y+m.value[10]*p.z+m.value[14]};
    validate(v); return v;
}
Clip::Clip(double duration,bool loop,std::vector<Joint> joints,std::vector<Track> tracks)
    :duration_(duration),loop_(loop),joints_(std::move(joints)),tracks_(std::move(tracks)) {
    if (!std::isfinite(duration_)||duration_<=0) invalid("duration must be finite and positive");
    if (joints_.empty()||joints_.size()>maxJoints||tracks_.size()>joints_.size()) invalid("Invalid joint/track count");
    std::map<std::string_view,std::size_t,std::less<>> names;
    for (std::size_t i=0;i<joints_.size();++i) {
        auto& j=joints_[i];
        if (!validId(j.id)||!names.emplace(j.id,i).second) invalid("Invalid or duplicate joint ID: "+j.id);
        validate(j.rest.translation); validate(j.rest.scale); j.rest.rotation=normalize(j.rest.rotation);
    }
    parents_.resize(joints_.size(),noParent);
    for (std::size_t i=0;i<joints_.size();++i) {
        const auto& j=joints_[i];
        if (!j.parent) continue;
        const auto parent=names.find(*j.parent);
        if (parent==names.end()) invalid("Unknown parent of joint: "+j.id);
        parents_[i]=parent->second;
    }
    std::vector<unsigned char> state(joints_.size());
    std::vector<std::size_t> pending;
    for (std::size_t i=0;i<joints_.size();++i) {
        std::size_t at=i;
        while (at!=noParent&&state[at]==0) {
            state[at]=1; pending.push_back(at); at=parents_[at];
        }
        if (at!=noParent&&state[at]==1) invalid("Cycle in joint hierarchy at "+joints_[at].id);
        while (!pending.empty()) {
            const auto n=pending.back(); pending.pop_back();
            state[n]=2; order_.push_back(n);
        }
    }
    std::size_t total=0;
    std::vector<bool> tracked(joints_.size());
    for (auto& tr:tracks_) {
        const auto i=names.find(tr.joint);
        if (i==names.end()||tracked[i->second]) invalid("Unknown or duplicate track target: "+tr.joint);
        if (!tr.translation&&!tr.rotation&&!tr.scale) invalid("Track must contain at least one channel");
        tracked[i->second]=true; trackJoints_.push_back(i->second);
        validateChannel(tr.translation,duration_,total);
        validateChannel(tr.rotation,duration_,total);
        validateChannel(tr.scale,duration_,total);
    }
}
Pose Clip::sample(double seconds) const {
    if (!std::isfinite(seconds)) invalid("Sample time must be finite");
    Pose out;
    out.time=loop_?std::fmod(seconds,duration_):std::clamp(seconds,0.,duration_);
    if (out.time<0) out.time+=duration_;
    // In floating point a tiny negative time can round to duration after wrapping.
    if (loop_&&out.time>=duration_) out.time=0;
    if (out.time==0) out.time=0; // Canonicalize negative zero.
    out.local.reserve(joints_.size()); out.world.resize(joints_.size());
    for (const auto& j:joints_) out.local.push_back(j.rest);
    for (std::size_t i=0;i<tracks_.size();++i) {
        const auto& tr=tracks_[i];
        auto& dst=out.local[trackJoints_[i]];
        if (tr.translation) dst.translation=sampleChannel(*tr.translation,out.time);
        if (tr.rotation) dst.rotation=sampleChannel(*tr.rotation,out.time);
        if (tr.scale) dst.scale=sampleChannel(*tr.scale,out.time);
    }
    for (const std::size_t i:order_) {
        const Mat4 local=fromLocal(out.local[i]);
        out.world[i]=parents_[i]==noParent?local:compose(out.world[parents_[i]],local);
    }
    return out;
}
Clip parse(const Json& j) {
    fields(j,{"version","duration","loop","joints","tracks"},"clip");
    const auto& version=required(j,"version");
    if (!version.is_number_integer()||version!=1) invalid("Expected a pose3d clip of version 1");
    if (j.contains("loop")&&!j["loop"].is_boolean()) invalid("loop must be a boolean");
    const auto& jj=required(j,"joints");
    array(jj,maxJoints,"joints");
    std::vector<Joint> joints;
    joints.reserve(jj.size());
    for (const auto& n:jj) {
        fields(n,{"id","parent","rest"},"joint");
        Joint q{id(required(n,"id")),std::nullopt,{}};
        if (n.contains("parent")&&!n["parent"].is_null()) q.parent=id(n["parent"]);
        if (n.contains("rest")) q.rest=readTransform(n["rest"]);
        joints.push_back(std::move(q));
    }
    std::vector<Track> tracks;
    if (j.contains("tracks")) {
        const auto& tt=j["tracks"];
        array(tt,joints.size(),"tracks");
        tracks.reserve(tt.size());
        std::size_t remaining=maxKeys;
        for (const auto& n:tt) {
            fields(n,{"joint","translation","rotation","scale"},"track");
            Track track{id(required(n,"joint")),std::nullopt,std::nullopt,std::nullopt};
            if (n.contains("translation")) track.translation=readChannel<Vec3>(n["translation"],vector,remaining);
            if (n.contains("rotation")) track.rotation=readChannel<Quat>(n["rotation"],quaternion,remaining);
            if (n.contains("scale")) track.scale=readChannel<Vec3>(n["scale"],vector,remaining);
            tracks.push_back(std::move(track));
        }
    }
    return Clip(number(required(j,"duration")),j.value("loop",false),std::move(joints),std::move(tracks));
}
Json sampleDocument(const Clip& clip,const std::vector<double>& times) {
    if (times.empty()||times.size()>maxTimes||times.size()>maxPoseJoints/clip.joints().size()) invalid("Sample batch exceeds the output budget");
    Json joints=Json::array(), samples=Json::array();
    for (const auto& j:clip.joints()) joints.push_back({{"id",j.id},{"parent",j.parent?Json(*j.parent):Json(nullptr)}});
    for (double t:times) {
        const auto pose=clip.sample(t);
        Json lp=Json::array(), wp=Json::array();
        for (std::size_t i=0;i<pose.local.size();++i) {
            lp.push_back(json(pose.local[i])); wp.push_back(pose.world[i].value);
        }
        samples.push_back({{"requested_time",t},{"time",pose.time},{"local",std::move(lp)},{"world",std::move(wp)}});
    }
    return {{"version",1},{"matrix","column-major"},{"duration",clip.duration()},{"loop",clip.loop()},
            {"joints",std::move(joints)},{"samples",std::move(samples)}};
}
int main(int argc,char** argv) {
    constexpr std::string_view usage="Usage: engine pose3d sample --in CLIP.json --time SECONDS [--time SECONDS ...] [--json]\n       engine pose3d skin --in SKIN.json --time SECONDS [--time SECONDS ...] [--json]\n";
    if (argc==2||(argc==3&&std::string_view(argv[2])=="--help")) { std::cout<<usage; return 0; }
    try {
        if (argc<3) invalid(std::string(usage));
        const std::string_view command=argv[2];
        if (command!="sample"&&command!="skin") invalid(std::string(usage));
        std::filesystem::path path;
        std::vector<double> times;
        bool jsonFlag=false;
        for (int i=3;i<argc;++i) {
            const std::string_view arg=argv[i];
            if (arg=="--json"&&!jsonFlag) { jsonFlag=true; continue; }
            if (arg=="--in"||arg=="--time") {
                if (++i>=argc||std::string_view(argv[i]).starts_with("--")) invalid("Missing value for "+std::string(arg));
                if (arg=="--in") {
                    if (!path.empty()||!*argv[i]) invalid("--in requires one path");
                    path=argv[i];
                } else {
                    const std::string_view text=argv[i];
                    double v{};
                    const auto end=text.data()+text.size();
                    const auto [p,ec]=std::from_chars(text.data(),end,v);
                    if (ec!=std::errc{}||p!=end||!std::isfinite(v)) invalid("--time needs finite seconds");
                    if (times.size()==maxTimes) invalid("Too many sample times");
                    times.push_back(v);
                }
            } else invalid("Unknown argument: "+std::string(arg));
        }
        if (path.empty()||times.empty()) invalid(std::string(usage));
        if (!std::filesystem::is_regular_file(path)||std::filesystem::file_size(path)>maxBytes)
            invalid("Input must be a regular file no larger than 8 MiB");
        std::ifstream input(path,std::ios::binary);
        if (!input) invalid("Cannot open input");
        const auto document=Json::parse(input);
        const auto result=command=="skin"?Skin::parse(document).sampleDocument(times):sampleDocument(parse(document),times);
        std::cout<<result.dump()<<'\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<"Pose3D: "<<e.what()<<'\n'; return 1;
    }
}
}
