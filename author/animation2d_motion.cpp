#include "author/animation2d_motion.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <initializer_list>
#include <stdexcept>
#include <utility>

namespace pixel::author::animation2d {
namespace {
constexpr int maxFrames=3000;
constexpr std::size_t maxStates=64, maxTransitions=128, maxParameters=128, maxPoints=16;

void need(bool ok,const char* message) {
    if(!ok) throw std::runtime_error(std::string("ANIMATION2D_MOTION: ")+message);
}
bool keys(const Json& raw,std::initializer_list<const char*> names) {
    return raw.is_object()&&raw.size()==names.size()&&
        std::all_of(names.begin(),names.end(),[&](auto name){return raw.contains(name);});
}
bool letter(unsigned char c) {return (c>='a'&&c<='z')||(c>='A'&&c<='Z');}
bool identifier(const std::string& s) {
    return !s.empty()&&s.size()<=64&&(letter(s.front())||s.front()=='_')&&
        std::all_of(s.begin(),s.end(),[](unsigned char c){
            return letter(c)||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.';
        });
}
std::string name(const Json& value) {
    need(value.is_string()&&identifier(value.get_ref<const std::string&>()),"Expected a bounded motion identifier.");
    return value.get<std::string>();
}
std::string clipName(const Json& value) {
    need(value.is_string(),"Expected a native rig clip name.");
    const auto& s=value.get_ref<const std::string&>();
    need(!s.empty()&&s.size()<=128&&std::none_of(s.begin(),s.end(),[](unsigned char c){return c<32||c==127;}),
         "Invalid native rig clip name.");
    return s;
}
bool finite(const Json& raw) {return raw.is_number()&&std::isfinite(raw.get<double>());}
int tickValue(const Json& value,int min,int max) {
    need(value.is_number_integer(),"Expected integer crossfade ticks.");
    if (value.is_number_unsigned()) {
        const auto n=value.get<std::uint64_t>();
        need(n>=static_cast<std::uint64_t>(min)&&n<=static_cast<std::uint64_t>(max),
             "Crossfade tick value outside its bounds.");
        return static_cast<int>(n);
    }
    const auto n=value.get<std::int64_t>();
    need(n>=min&&n<=max,"Crossfade tick value outside its bounds.");
    return static_cast<int>(n);
}
bool condition(const Json& input,const std::string& op,const Json& value) {
    if(value.is_boolean()) return op=="eq"?input==value:input!=value;
    const auto a=input.get<double>(), b=value.get<double>();
    if(op=="lt") return a<b;
    if(op=="le") return a<=b;
    if(op=="ge") return a>=b;
    if(op=="gt") return a>b;
    if(op=="eq") return a==b;
    return a!=b;
}
}

void MotionPlan::parameter(const std::string& id,bool numeric) {
    auto [it,inserted]=parameters_.emplace(id,numeric);
    need((inserted||it->second==numeric)&&parameters_.size()<=maxParameters,
         "A motion parameter must have one consistent type.");
}

MotionPlan::MotionPlan(const Json& config) {
    need(keys(config,{"version","initial","states","transitions"})&&
         config["version"].is_number_integer()&&config["version"]==1,
         "Expected exact motion plan version 1 fields.");
    const auto& states=config["states"];
    need(states.is_object()&&!states.empty()&&states.size()<=maxStates,"Expected one to 64 motion states.");
    for (auto it=states.begin();it!=states.end();++it) {
        need(identifier(it.key()),"Invalid authored motion state identifier.");
        const auto& raw=it.value();
        State state;
        if(keys(raw,{"clip"})) {
            auto clip=clipName(raw["clip"]);
            clips_.insert(clip);
            state.points.push_back({0,std::move(clip)});
        } else {
            need(keys(raw,{"blend"})&&keys(raw["blend"],{"parameter","points"}),
                 "Each state needs a clip or one bounded 1D blend.");
            const auto& blend=raw["blend"];
            state.parameter=name(blend["parameter"]);
            parameter(state.parameter,true);
            const auto& points=blend["points"];
            need(points.is_array()&&points.size()>=2&&points.size()<=maxPoints,"A 1D blend needs 2–16 points.");
            for(const auto& point:points) {
                need(keys(point,{"at","clip"})&&finite(point["at"]),"Expected finite thresholds and named clips.");
                const auto at=point["at"].get<double>();
                need(state.points.empty()||at>state.points.back().at,"Blend thresholds must be strictly increasing.");
                auto clip=clipName(point["clip"]);
                clips_.insert(clip);
                state.points.push_back({at,std::move(clip)});
            }
        }
        states_.emplace(it.key(),std::move(state));
    }
    current_=name(config["initial"]);
    need(states_.contains(current_),"Initial motion state does not exist.");
    const auto& transitions=config["transitions"];
    need(transitions.is_array()&&transitions.size()<=maxTransitions,"Motion transition table exceeds its bounds.");
    for (const auto& raw:transitions) {
        need(keys(raw,{"from","to","when","ticks"})&&keys(raw["when"],{"parameter","op","value"}),
             "Expected one typed guard and integer crossfade ticks.");
        auto from=name(raw["from"]),to=name(raw["to"]);
        need(from!=to&&states_.contains(from)&&states_.contains(to),"Transition must link two distinct authored states.");
        const auto& guard=raw["when"];
        auto input=name(guard["parameter"]),op=name(guard["op"]);
        const auto& value=guard["value"];
        need(op=="lt"||op=="le"||op=="eq"||op=="ne"||op=="ge"||op=="gt","Unknown motion comparison operation.");
        need(finite(value)||(value.is_boolean()&&(op=="eq"||op=="ne")),
             "Motion guards compare finite numbers or equal/unequal Booleans.");
        parameter(input,!value.is_boolean());
        transitions_.push_back({std::move(from),std::move(to),std::move(input),std::move(op),
                                value,tickValue(raw["ticks"],0,600)});
    }
}

void MotionPlan::append(std::vector<MotionSample>& out,const State& state,int tick,double amount,
                        const Json& p) const {
    if(amount<=0) return;
    const auto add=[&](const Point& point,double weight) {
        if(weight<=0) return;
        auto same=std::find_if(out.begin(),out.end(),[&](const auto& s){return s.clip==point.clip&&s.tick==tick;});
        if(same==out.end()) out.push_back({point.clip,tick,weight});
        else same->weight+=weight;
    };
    if(state.parameter.empty()) {
        add(state.points.front(),amount);
        return;
    }
    const auto value=p[state.parameter].get<double>();
    const auto right=std::lower_bound(state.points.begin(),state.points.end(),value,
                                      [](const Point& point,double x){return point.at<x;});
    if(right==state.points.begin()) {add(*right,amount);return;}
    if(right==state.points.end()) {add(state.points.back(),amount);return;}
    if(value==right->at) {add(*right,amount);return;}
    const auto& left=*(right-1);
    double span=right->at-left.at;
    double part;
    if(std::isfinite(span)) part=(value-left.at)/span;
    else {
        // Opposite signed extreme thresholds must not overflow interpolation.
        const double scale=std::max(std::abs(left.at),std::abs(right->at));
        part=(value/scale-left.at/scale)/(right->at/scale-left.at/scale);
    }
    part=std::clamp(part,0.,1.);
    add(left,amount*(1.-part));
    add(*right,amount*part);
}

std::vector<MotionSample> MotionPlan::step(int frame,const Json& parameters) {
    need(frame>=0&&frame<maxFrames&&frame==frame_+1,"Expected consecutive bounded native motion ticks.");
    need(parameters.is_object()&&parameters.size()<=maxParameters,"Expected a bounded motion parameter object.");
    for(auto it=parameters.begin();it!=parameters.end();++it)
        need(identifier(it.key())&&(finite(it.value())||it.value().is_boolean()),"Invalid motion parameter value.");
    for(const auto& [id,numeric]:parameters_)
        need(parameters.contains(id)&&(numeric?finite(parameters[id]):parameters[id].is_boolean()),
             "Missing or incorrectly typed motion parameter.");

    lastFade_=nullptr;
    if(fade_.ticks==0) {
        const auto next=std::find_if(transitions_.begin(),transitions_.end(),[&](const auto& t) {
            return t.from==current_&&condition(parameters[t.parameter],t.op,t.value);
        });
        if(next!=transitions_.end()) {
            const auto old=current_;
            if(next->ticks>0) fade_={old,entered_,frame,next->ticks};
            else lastFade_={{"from",old},{"to",next->to},{"ticks",0},{"tick",0},{"weight",1.}};
            current_=next->to;
            entered_=frame;
        }
    }
    frame_=frame;
    std::vector<MotionSample> samples;
    if(fade_.ticks>0) {
        const auto local=frame-fade_.start+1;
        const auto destination=std::min(1.,static_cast<double>(local)/fade_.ticks);
        append(samples,states_.at(fade_.from),frame-fade_.entered,1.-destination,parameters);
        append(samples,states_.at(current_),frame-entered_,destination,parameters);
        lastFade_={{"from",fade_.from},{"to",current_},{"ticks",fade_.ticks},{"tick",local},{"weight",destination}};
        if(local>=fade_.ticks) fade_=Fade{};
    } else append(samples,states_.at(current_),frame-entered_,1.,parameters);
    lastSamples_=Json::array();
    for(const auto& sample:samples)
        lastSamples_.push_back({{"clip",sample.clip},{"tick",sample.tick},{"weight",sample.weight}});
    return samples;
}

Json MotionPlan::inspect() const {
    return {{"frame",frame_},{"state",current_},{"entered_at",entered_},{"transition",lastFade_},{"samples",lastSamples_}};
}

std::set<std::string> MotionPlan::clips() const {return clips_;}
}
