#include "physics/rigid2d.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <nlohmann/json.hpp>
#include <optional>
#include <stdexcept>
#include <tuple>

namespace pixel::rigid2d {
namespace {
constexpr double eps=1e-8, stableOverlap=.012, stableSpeed=.10;
using Json=nlohmann::json;
bool bounded(double x,double max) { return std::isfinite(x)&&std::abs(x)<=max; }
bool bounded(Vec v,double max) { return bounded(v.x,max)&&bounded(v.y,max); }
Vec plus(Vec a,Vec b) {return {a.x+b.x,a.y+b.y};}
Vec minus(Vec a,Vec b) {return {a.x-b.x,a.y-b.y};}
Vec scale(Vec a,double t) {return {a.x*t,a.y*t};}
double dot(Vec a,Vec b) {return a.x*b.x+a.y*b.y;}
double inv(const Body& b) {return b.mass ? 1/b.mass : 0;}
Vec limitSpeed(Vec value,double limit) {
    const auto s=std::hypot(value.x,value.y);
    return s>limit?scale(value,limit/s):value;
}
bool pair(const Body& a,const Body& b) {
    return (a.mass||b.mass)&&(a.mask&b.layer)&&(b.mask&a.layer);
}
std::optional<std::pair<Vec,double>> penetration(const Box& a,const Box& b) {
    const double left=a.x+a.w-b.x, right=b.x+b.w-a.x;
    const double up=a.y+a.h-b.y, down=b.y+b.h-a.y;
    const double dx=std::min(left,right),dy=std::min(up,down);
    if(dx<=eps||dy<=eps)return std::nullopt;
    return dx<=dy ? std::pair{Vec{left<=right?1.0:-1.0,0},dx}
                  : std::pair{Vec{0,up<=down?1.0:-1.0},dy};
}
struct Impact { double at; Vec normal; };
std::optional<Impact> sweep(const Body& a,const Body& b,double duration) {
    const Vec v=minus(a.velocity,b.velocity);
    if(const auto tiny=penetration(a.box,b.box);tiny&&tiny->second<=stableOverlap)
        return dot(v,tiny->first)>stableSpeed ? std::optional<Impact>{{0,tiny->first}} : std::nullopt;
    double enter=-std::numeric_limits<double>::infinity(), leave=duration;
    Vec normal{};
    const auto axis=[&](double aL,double aH,double bL,double bH,double speed,Vec n) {
        if(std::abs(speed)<=eps) return aL<bH-eps && bL<aH-eps;
        double first=(bL-aH)/speed,last=(bH-aL)/speed;
        if(speed<0){std::swap(first,last);n=scale(n,-1);}
        if(first>enter){enter=first;normal=n;} // X first for corner ties.
        leave=std::min(leave,last);
        return enter<=leave+eps;
    };
    if(!axis(a.box.x,a.box.x+a.box.w,b.box.x,b.box.x+b.box.w,v.x,{1,0}) ||
       !axis(a.box.y,a.box.y+a.box.h,b.box.y,b.box.y+b.box.h,v.y,{0,1}) ||
       enter < -eps || leave < -eps || enter>duration+eps || dot(v,normal)<=eps)
        return std::nullopt;
    // In a resting stack, repeatedly splitting tiny remaining normal speeds
    // can consume the whole frame at time zero. Allow limited residual creep
    // (at worst 0.0034 px at the slowest step); position solver removes it.
    if(enter<=eps&&dot(v,normal)<=stableSpeed)return std::nullopt;
    return Impact{std::clamp(enter,0.0,duration),normal};
}
double resolve(Body& a,Body& b,Vec n,double bounceThreshold,bool elastic) {
    const auto ia=inv(a), ib=inv(b);
    const double close=dot(minus(a.velocity,b.velocity),n);
    if(close<=eps)return 0;
    const double bounce=elastic&&close>=bounceThreshold ? std::min(a.restitution,b.restitution) : 0;
    const double j=(1+bounce)*close/(ia+ib);
    a.velocity=minus(a.velocity,scale(n,j*ia));
    b.velocity=plus(b.velocity,scale(n,j*ib));
    const Vec t={-n.y,n.x};
    const double maxFriction=j*std::sqrt(a.friction*b.friction);
    const double jt=std::clamp(dot(minus(a.velocity,b.velocity),t)/(ia+ib),-maxFriction,maxFriction);
    a.velocity=minus(a.velocity,scale(t,jt*ia));
    b.velocity=plus(b.velocity,scale(t,jt*ib));
    return j;
}
void record(std::vector<Contact>& contacts,Id a,Id b,Vec n,double impulse) {
    for(auto& c:contacts) if(c.a==a&&c.b==b&&c.normal.x==n.x&&c.normal.y==n.y) {
        c.normalImpulse+=impulse;
        return;
    }
    contacts.push_back({a,b,n,impulse});
}
void translate(Body& b,Vec by) { b.box.x+=by.x;b.box.y+=by.y; }

struct Envelope { double left,right,top,bottom; std::size_t i; };
using Indices=std::pair<std::size_t,std::size_t>;
bool candidates(const std::vector<Body>& bodies,double remaining,std::vector<Envelope>& sweepBoxes,
                std::vector<Indices>& ordered,PairStats& stats){
    sweepBoxes.clear();ordered.clear();
    for(std::size_t i=0;i<bodies.size();++i){
        const auto& b=bodies[i];
        if(!b.layer||!b.mask)continue;
        const double dx=b.velocity.x*remaining,dy=b.velocity.y*remaining;
        // Include end-point and contact tolerances of the narrow phase,
        // even if a segment is clamped up to eps seconds before true impact.
        const double padX=stableOverlap+std::abs(b.velocity.x)*eps;
        const double padY=stableOverlap+std::abs(b.velocity.y)*eps;
        sweepBoxes.push_back({b.box.x+std::min(0.0,dx)-padX,b.box.x+b.box.w+std::max(0.0,dx)+padX,
                              b.box.y+std::min(0.0,dy)-padY,b.box.y+b.box.h+std::max(0.0,dy)+padY,i});
    }
    std::ranges::sort(sweepBoxes,[](const Envelope& a,const Envelope& b){
        return std::tie(a.left,a.i)<std::tie(b.left,b.i);
    });
    const auto total=bodies.size()*(bodies.size()-std::min<std::size_t>(1,bodies.size()))/2;
    const auto dense=std::max<std::size_t>(12,3*total/4);
    for(std::size_t i=0;i<sweepBoxes.size();++i){
        const auto& a=sweepBoxes[i];
        for(std::size_t j=i+1;j<sweepBoxes.size();++j){
            const auto& b=sweepBoxes[j];
            if(b.left>a.right)break;
            ++stats.xSlabPairs;
            if(b.top>a.bottom||a.top>b.bottom||!pair(bodies[a.i],bodies[b.i]))continue;
            ordered.emplace_back(std::minmax(a.i,b.i));
            if(ordered.size()>dense)return false; // Save sorting/traversal work on dense contact islands.
        }
    }
    // Preserve the existing solver's pair visitation and equal-time
    // tolerance. Merely tie-breaking at the end can alter chained ties.
    std::ranges::sort(ordered);
    return true;
}

std::uint32_t uint(const Json& j) {
    if(!j.is_number_integer() || (!j.is_number_unsigned()&&j.get<std::int64_t>()<0) ||
       j.get<std::uint64_t>()>std::numeric_limits<std::uint32_t>::max())
        throw std::invalid_argument("expected unsigned 32-bit integer");
    return j.get<std::uint32_t>();
}
std::uint32_t optionalUInt(const Json& j,const char* name,std::uint32_t fallback) {
    return j.contains(name)?uint(j.at(name)):fallback;
}
double real(const Json& j) {
    if(!j.is_number()) throw std::invalid_argument("expected a finite number");
    return j.get<double>();
}
double optionalReal(const Json& j,const char* name,double fallback) {
    return j.contains(name)?real(j.at(name)):fallback;
}
Vec vec(const Json& j) {
    if(!j.is_array()||j.size()!=2) throw std::invalid_argument("vector requires [x,y]");
    return {real(j.at(0)),real(j.at(1))};
}
Box box(const Json& j) {
    if(!j.is_array()||j.size()!=4) throw std::invalid_argument("box requires [x,y,width,height]");
    return {real(j.at(0)),real(j.at(1)),real(j.at(2)),real(j.at(3))};
}
Json ary(Vec v){return Json::array({v.x,v.y});}
Json ary(Box b){return Json::array({b.x,b.y,b.w,b.h});}
} // namespace

World::World(Config config,std::vector<Body> bodies):config_(config),bodies_(std::move(bodies)),forces_(bodies_.size()){
    if(config.hz<30||config.hz>240||config.substeps==0||config.substeps>8||
       config.positionIterations==0||config.positionIterations>24||config.maxImpacts==0||config.maxImpacts>256||
       !bounded(config.gravity,100000)||!bounded(config.speedLimit,100000)||config.speedLimit<1||
       !bounded(config.bounceThreshold,100000)||config.bounceThreshold<0||bodies_.size()>256)
        throw std::invalid_argument("invalid rigid world configuration or body count");
    std::ranges::sort(bodies_,{},&Body::id);
    Id previous=0;
    for(auto& b:bodies_){
        if(!b.id||b.id==previous||!bounded(b.box.x,1e7)||!bounded(b.box.y,1e7)||
           !bounded(b.box.w,1e6)||!bounded(b.box.h,1e6)||b.box.w<.001||b.box.h<.001||
           !bounded(b.mass,1e6)||(b.mass!=0&&b.mass<.001)||!bounded(b.velocity,100000)||
           !bounded(b.restitution,1)||b.restitution<0||!bounded(b.friction,1)||b.friction<0)
            throw std::invalid_argument("invalid rigid body");
        previous=b.id;
        b.velocity=b.mass?limitSpeed(b.velocity,config_.speedLimit):Vec{};
    }
}
bool World::applyImpulse(Id id,Vec impulse){
    if(!bounded(impulse,1e9))throw std::invalid_argument("invalid impulse");
    const auto it=std::ranges::lower_bound(bodies_,id,{},&Body::id);
    if(it==bodies_.end()||it->id!=id||!it->mass)return false;
    it->velocity=limitSpeed(plus(it->velocity,scale(impulse,inv(*it))),config_.speedLimit);
    return true;
}
bool World::addForce(Id id,Vec force){
    if(!bounded(force,1e9))throw std::invalid_argument("invalid force");
    const auto it=std::ranges::lower_bound(bodies_,id,{},&Body::id);
    if(it==bodies_.end()||it->id!=id||!it->mass)return false;
    const auto n=static_cast<std::size_t>(it-bodies_.begin());
    const auto next=plus(forces_[n],force);
    if(!bounded(next,1e9))throw std::invalid_argument("accumulated force exceeds bound");
    forces_[n]=next;
    return true;
}
void World::step(){
    ++tick_;contacts_.clear();saturated_=false;pairStats_={};
    std::vector<Envelope> sweepBoxes;
    std::vector<Indices> orderedPairs;
    if(config_.broadphase){sweepBoxes.reserve(bodies_.size());orderedPairs.reserve(bodies_.size()*4);}
    const double dt=1.0/(config_.hz*config_.substeps);
    const auto n=bodies_.size();
    auto advance=[&](double seconds){for(auto& b:bodies_) if(b.mass) translate(b,scale(b.velocity,seconds));};
    for(unsigned sub=0;sub<config_.substeps;++sub){
        for(std::size_t i=0;i<n;++i){
            auto& b=bodies_[i];
            if(b.mass)b.velocity=limitSpeed(plus(b.velocity,scale(plus(config_.gravity,scale(forces_[i],inv(b))),dt)),config_.speedLimit);
        }
        bool changed=false;
        for(unsigned iteration=0;iteration<config_.positionIterations;++iteration){
            changed=false;
            for(std::size_t i=0;i<n;++i)for(std::size_t j=i+1;j<n;++j){
                auto& a=bodies_[i];auto& b=bodies_[j];
                if(!pair(a,b))continue;
                ++pairStats_.positionChecks;
                const auto overlap=penetration(a.box,b.box);
                if(!overlap)continue;
                const auto [normal,depth]=*overlap;
                const auto ia=inv(a),ib=inv(b);
                translate(a,scale(normal,-ia*depth/(ia+ib)));
                translate(b,scale(normal,ib*depth/(ia+ib)));
                record(contacts_,a.id,b.id,normal,resolve(a,b,normal,config_.bounceThreshold,false));
                changed=true;
            }
            if(!changed)break;
        }
        if(changed){
            bool unresolved=false;
            for(std::size_t i=0;i<n;++i)for(std::size_t j=i+1;j<n;++j)
                if(pair(bodies_[i],bodies_[j])){
                    ++pairStats_.positionChecks;
                    const auto rest=penetration(bodies_[i].box,bodies_[j].box);
                    if(rest&&rest->second>stableOverlap)unresolved=true;
                }
            if(unresolved){saturated_=true;continue;} // No advancing through unresolved spawn overlaps.
        }
        double remaining=dt;
        unsigned impacts=0;
        // Run the last zero-length pass too: two different walls may be
        // reached simultaneously at the exact end of a substep.
        for(;;){
            std::optional<Impact> earliest;
            std::size_t ei=0,ej=0;double mostClosing=0;
            ++pairStats_.sweepPasses;
            pairStats_.possiblePairs+=n*(n-std::min<std::size_t>(1,n))/2;
            const auto testPair=[&](std::size_t i,std::size_t j){
                ++pairStats_.narrowChecks;
                const auto candidate=sweep(bodies_[i],bodies_[j],remaining);
                if(!candidate)return;
                const double closing=dot(minus(bodies_[i].velocity,bodies_[j].velocity),candidate->normal);
                // Resolve equal-time constraints in descending inward speed to
                // avoid starving upper contacts in a pile. IDs break exact ties.
                if(!earliest||candidate->at<earliest->at-eps||
                   (std::abs(candidate->at-earliest->at)<=eps&&closing>mostClosing+eps)){
                    earliest=candidate;ei=i;ej=j;mostClosing=closing;
                }
            };
            if(config_.broadphase&&candidates(bodies_,remaining,sweepBoxes,orderedPairs,pairStats_)){
                for(const auto& [i,j]:orderedPairs)testPair(i,j);
            }else{
                if(config_.broadphase)++pairStats_.denseFallbacks;
                for(std::size_t i=0;i<n;++i)for(std::size_t j=i+1;j<n;++j)
                    if(pair(bodies_[i],bodies_[j]))testPair(i,j);
            }
            if(!earliest){advance(remaining);break;}
            if(impacts++>=config_.maxImpacts){saturated_=true;break;}
            double at=earliest->at;
            if(at>0)advance(at);
            remaining-=at;
            auto& a=bodies_[ei];auto& b=bodies_[ej];
            const auto impulse=resolve(a,b,earliest->normal,config_.bounceThreshold,true);
            record(contacts_,a.id,b.id,earliest->normal,impulse);
        }
    }
    std::fill(forces_.begin(),forces_.end(),Vec{});
    std::ranges::sort(contacts_,[](const Contact& a,const Contact& b){
        return std::tie(a.a,a.b,a.normal.x,a.normal.y)<std::tie(b.a,b.b,b.normal.x,b.normal.y);
    });
}

int main(int argc,char** argv){
    try{
        if(argc!=3)throw std::invalid_argument("usage: engine rigid-2d SCENE.json");
        std::ifstream f(argv[2],std::ios::binary);
        if(!f)throw std::runtime_error("unable to read rigid scene");
        constexpr std::size_t maxSize=2*1024*1024;
        std::string raw(maxSize+1,'\0');
        f.read(raw.data(),static_cast<std::streamsize>(raw.size()));
        if(f.bad()||static_cast<std::size_t>(f.gcount())>maxSize)throw std::invalid_argument("rigid scene too large");
        raw.resize(static_cast<std::size_t>(f.gcount()));
        const auto scene=Json::parse(raw),spec=scene.value("config",Json::object());
        Config cfg;
        if(spec.contains("gravity")) cfg.gravity=vec(spec.at("gravity"));
        cfg.hz=optionalUInt(spec,"hz",cfg.hz);cfg.substeps=optionalUInt(spec,"substeps",cfg.substeps);
        cfg.positionIterations=optionalUInt(spec,"position_iterations",cfg.positionIterations);
        cfg.maxImpacts=optionalUInt(spec,"max_impacts",cfg.maxImpacts);
        cfg.speedLimit=optionalReal(spec,"speed_limit",cfg.speedLimit);
        cfg.bounceThreshold=optionalReal(spec,"bounce_threshold",cfg.bounceThreshold);
        cfg.broadphase=spec.value("broadphase",true);
        const bool measure=scene.value("measure_pairs",false);
        const auto& items=scene.at("bodies");
        const auto ticks=optionalUInt(scene,"ticks",1),sampleEvery=optionalUInt(scene,"sample_every",ticks);
        if(!items.is_array()||items.size()>128||ticks==0||ticks>3600||sampleEvery==0||
           std::uint64_t(items.size())*items.size()*ticks*cfg.substeps*
             (std::uint64_t(cfg.maxImpacts)+cfg.positionIterations+1)>100'000'000)
            throw std::invalid_argument("invalid bodies/ticks or CLI simulation work limit exceeded");
        std::vector<Body> bodies;
        for(const auto& j:items){
            Body b;
            b.id=uint(j.at("id"));b.box=box(j.at("box"));
            if(j.contains("velocity"))b.velocity=vec(j.at("velocity"));
            b.mass=optionalReal(j,"mass",b.mass);b.restitution=optionalReal(j,"restitution",b.restitution);
            b.friction=optionalReal(j,"friction",b.friction);
            b.layer=optionalUInt(j,"layer",b.layer);b.mask=optionalUInt(j,"mask",b.mask);
            bodies.push_back(b);
        }
        World world(cfg,std::move(bodies));
        struct Action{unsigned tick;Id id;Vec amount;bool impulse;};
        std::vector<Action> actions;
        if(scene.contains("actions")){
            const auto& exact=scene.at("actions");
            if(!exact.is_array()||exact.size()>4096)throw std::invalid_argument("invalid rigid input actions");
            for(const auto& j:exact){
                const auto tick=uint(j.at("tick"));
                if(tick==0||tick>ticks||j.contains("force")==j.contains("impulse"))throw std::invalid_argument("expected exactly one force or impulse at valid tick");
                const bool impulse=j.contains("impulse");
                actions.push_back({tick,uint(j.at("id")),vec(j.at(impulse?"impulse":"force")),impulse});
            }
            std::ranges::stable_sort(actions,{},&Action::tick);
        }
        Json samples=Json::array();
        PairStats totals{};
        std::size_t next=0;
        for(unsigned tick=1;tick<=ticks;++tick){
            for(;next<actions.size()&&actions[next].tick==tick;++next){
                const auto& a=actions[next];
                if(!(a.impulse?world.applyImpulse(a.id,a.amount):world.addForce(a.id,a.amount)))
                    throw std::invalid_argument("action targets unknown or static rigid body");
            }
            world.step();
            if(measure){
                const auto& c=world.pairStats();
                totals.sweepPasses+=c.sweepPasses;totals.possiblePairs+=c.possiblePairs;
                totals.xSlabPairs+=c.xSlabPairs;totals.narrowChecks+=c.narrowChecks;
                totals.denseFallbacks+=c.denseFallbacks;totals.positionChecks+=c.positionChecks;
            }
            if(tick==ticks||tick%sampleEvery==0){
                auto snapshots=Json::array(),contacts=Json::array();
                for(const auto& b:world.bodies())snapshots.push_back({{"id",b.id},{"box",ary(b.box)},{"velocity",ary(b.velocity)}});
                for(const auto& c:world.contacts())contacts.push_back({{"a",c.a},{"b",c.b},{"normal",ary(c.normal)},{"normal_impulse",c.normalImpulse}});
                samples.push_back({{"tick",world.tick()},{"bodies",std::move(snapshots)},{"contacts",std::move(contacts)},{"saturated",world.saturated()}});
            }
        }
        Json report={{"hz",cfg.hz},{"samples",std::move(samples)}};
        if(measure)report["pair_stats"]={{"algorithm",cfg.broadphase?"sweep-and-prune":"brute-force"},
            {"sweep_passes",totals.sweepPasses},{"possible_pairs",totals.possiblePairs},
            {"x_slab_pairs",totals.xSlabPairs},{"narrow_checks",totals.narrowChecks},
            {"dense_fallbacks",totals.denseFallbacks},{"position_checks",totals.positionChecks}};
        std::cout<<report.dump()<<'\n';
        return 0;
    }catch(const std::exception& e){
        std::cerr<<"rigid-2d: "<<e.what()<<'\n';
        return 2;
    }
}
} // namespace pixel::rigid2d
