#include "physics/rigid_shape2d.hpp"
#include "physics/rigid_shape2d_extended.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <numbers>
#include <optional>
#include <nlohmann/json.hpp>
#include <stdexcept>
#include <string_view>
#include <tuple>

namespace pixel::rigid_shape2d {
namespace {
constexpr double eps=1e-8;
constexpr double tau=2*std::numbers::pi;
using Json=nlohmann::json;
Vec add(Vec a,Vec b) {return {a.x+b.x,a.y+b.y};}
Vec sub(Vec a,Vec b) {return {a.x-b.x,a.y-b.y};}
Vec mul(Vec a,double f) {return {a.x*f,a.y*f};}
double dot(Vec a,Vec b) {return a.x*b.x+a.y*b.y;}
double cross(Vec a,Vec b) {return a.x*b.y-a.y*b.x;}
Vec turn(Vec a) {return {-a.y,a.x};}
double len(Vec a) {return std::hypot(a.x,a.y);}
Vec rotate(Vec p,double a) {return {std::cos(a)*p.x-std::sin(a)*p.y,std::sin(a)*p.x+std::cos(a)*p.y};}
Vec velocityAt(const Body& b,Vec r) {return add(b.velocity,mul(turn(r),b.angularVelocity));}
bool bound(double v,double max){return std::isfinite(v)&&std::abs(v)<=max;}
bool bound(Vec v,double max){return bound(v.x,max)&&bound(v.y,max);}
double square(double n){return n*n;}
std::array<Vec,2> axes(const Body& b) {
    const Vec x={std::cos(b.angle),std::sin(b.angle)};
    return {x,turn(x)};
}
Vec vectorLimit(Vec v,double max){
    const auto length=len(v);
    return length>max?mul(v,max/length):v;
}

struct Geometry {
    Vec normal{};
    double depth{};
    std::array<Vec,2> points{};
    unsigned count{1};
};
std::optional<Geometry> circleCircle(const Body& a,const Body& b) {
    auto between=sub(b.center,a.center);
    const double distance=len(between), depth=a.shape.radius+b.shape.radius-distance;
    if(depth<=eps)return std::nullopt;
    auto normal=distance>eps?mul(between,1/distance):Vec{1,0};
    return Geometry{normal,depth,{add(a.center,mul(normal,a.shape.radius-depth/2)),{}}};
}
std::optional<Geometry> boxCircle(const Body& a,const Body& b) {
    const auto uv=axes(a);
    auto delta=sub(b.center,a.center);
    Vec p={dot(delta,uv[0]),dot(delta,uv[1])};
    const double hx=a.shape.half.x,hy=a.shape.half.y;
    Vec near={std::clamp(p.x,-hx,hx),std::clamp(p.y,-hy,hy)};
    auto between=sub(p,near);
    const double distance=len(between);
    double depth=b.shape.radius-distance;
    if(depth<=eps)return std::nullopt;
    Vec n{};
    if(distance>eps) n=mul(between,1/distance);
    else {
        const double x=hx-std::abs(p.x), y=hy-std::abs(p.y);
        if(x<=y){n={p.x<0?-1.0:1.0,0};near.x=n.x*hx;depth+=x;}
        else{n={0,p.y<0?-1.0:1.0};near.y=n.y*hy;depth+=y;}
    }
    const auto normal=add(mul(uv[0],n.x),mul(uv[1],n.y));
    auto surface=add(a.center,add(mul(uv[0],near.x),mul(uv[1],near.y)));
    return Geometry{normal,depth,{sub(surface,mul(normal,depth/2)),{}}};
}
std::array<Vec,4> corners(const Body& a,const std::array<Vec,2>& uv){
    const Vec x=mul(uv[0],a.shape.half.x),y=mul(uv[1],a.shape.half.y);
    return {sub(sub(a.center,x),y),sub(add(a.center,x),y),add(add(a.center,x),y),add(sub(a.center,x),y)};
}
double projection(const Body& a,const std::array<Vec,2>& uv,Vec n) {
    return std::abs(dot(uv[0],n))*a.shape.half.x+std::abs(dot(uv[1],n))*a.shape.half.y;
}
std::optional<Geometry> boxBox(const Body& a,const Body& b) {
    const auto u=axes(a),v=axes(b);const auto d=sub(b.center,a.center);
    Geometry g;
    g.depth=std::numeric_limits<double>::infinity();
    for(const auto& n:std::array<Vec,4>{u[0],u[1],v[0],v[1]}){
        const double side=dot(d,n), depth=projection(a,u,n)+projection(b,v,n)-std::abs(side);
        if(depth<=eps)return std::nullopt;
        if(depth<g.depth-eps){g.depth=depth;g.normal=mul(n,side<0?-1:1);}
    }
    // Intersect the two convex rectangles, then span the contact patch along
    // the tangent of the minimum-penetration axis. One/two point manifold.
    std::array<Vec,16> polygon{},clipped{};
    std::ranges::copy(corners(a,u),polygon.begin());
    unsigned count=4;
    for(unsigned k=0;k<4&&count;++k){
        const auto n=mul(v[k/2],k%2?-1:1);
        const double offset=k/2?b.shape.half.y:b.shape.half.x;
        auto distance=[&](Vec p){return dot(sub(p,b.center),n)-offset;};
        unsigned next=0;
        for(unsigned i=0;i<count;++i){
            const Vec a0=polygon[i],b0=polygon[(i+1)%count];
            const double za=distance(a0)-eps,zb=distance(b0)-eps;
            if(za<=0)clipped[next++]=a0;
            if((za<=0)!=(zb<=0))clipped[next++]=add(a0,mul(sub(b0,a0),za/(za-zb)));
        }
        count=next;polygon=clipped;
    }
    if(!count){g.points[0]=mul(add(a.center,b.center),.5);return g;}
    const auto tangent=turn(g.normal);
    double lo=dot(polygon[0],tangent),hi=lo;
    for(unsigned i=1;i<count;++i){
        const double p=dot(polygon[i],tangent);lo=std::min(lo,p);hi=std::max(hi,p);
    }
    const double p=(dot(a.center,g.normal)+projection(a,u,g.normal)+dot(b.center,g.normal)-projection(b,v,g.normal))/2;
    g.points[0]=add(mul(g.normal,p),mul(tangent,lo));
    if(hi-lo>1e-5){g.count=2;g.points[1]=add(mul(g.normal,p),mul(tangent,hi));}
    return g;
}
bool extended(Kind kind){return kind==Kind::polygon||kind==Kind::compound;}
std::optional<Geometry> collision(const Body& a,const Body& b) {
    if(extended(a.shape.kind)||extended(b.shape.kind)){
        const auto g=extendedCollision(a,b);
        if(!g)return std::nullopt;
        return Geometry{g->normal,g->depth,{g->point,{}}};
    }
    if(a.shape.kind==Kind::circle){
        if(b.shape.kind==Kind::circle) return circleCircle(a,b);
        auto g=boxCircle(b,a);if(g)g->normal=mul(g->normal,-1);return g;
    }
    if(b.shape.kind==Kind::circle)return boxCircle(a,b);
    return boxBox(a,b);
}
double radius(const Body& b){
    if(extended(b.shape.kind))return extendedRadius(b.shape);
    return b.shape.kind==Kind::circle?b.shape.radius:len(b.shape.half);
}
bool pair(const Body& a,const Body& b,double reach){
    if(!(a.mass||b.mass||a.sensor||b.sensor)||!(a.mask&b.layer)||!(b.mask&a.layer))return false;
    return len(sub(a.center,b.center))<=reach;
}

std::uint32_t uint(const Json& j){
    if(!j.is_number_integer()||(!j.is_number_unsigned()&&j.get<int64_t>()<0)||j.get<uint64_t>()>UINT32_MAX)
        throw std::invalid_argument("expected uint32");
    return j.get<std::uint32_t>();
}
std::uint32_t optionalUInt(const Json& j,const char* k,std::uint32_t v){return j.contains(k)?uint(j.at(k)):v;}
double real(const Json& j){
    if(!j.is_number())throw std::invalid_argument("expected finite number");
    return j.get<double>();
}
double optionalReal(const Json& j,const char* k,double v){return j.contains(k)?real(j.at(k)):v;}
Vec vec(const Json& j){
    if(!j.is_array()||j.size()!=2)throw std::invalid_argument("vector requires [x,y]");
    return {real(j.at(0)),real(j.at(1))};
}
Vec optionalVec(const Json& j,const char* k,Vec v){return j.contains(k)?vec(j.at(k)):v;}
Json ary(Vec v){return Json::array({v.x,v.y});}
std::vector<Vec> vertices(const Json& rows){
    if(!rows.is_array()||rows.size()<3||rows.size()>16)
        throw std::invalid_argument("polygon requires 3..16 convex vertices");
    std::vector<Vec> out;
    for(const auto& row:rows)out.push_back(vec(row));
    return out;
}
Shape parseShape(const Json& raw){
    const auto kind=raw.at("type").get<std::string>();
    Shape out;
    if(kind=="circle"){out.kind=Kind::circle;out.radius=real(raw.at("radius"));}
    else if(kind=="box"){out.kind=Kind::box;out.half=vec(raw.at("half"));}
    else if(kind=="polygon"){
        if(raw.size()!=2)throw std::invalid_argument("invalid polygon shape fields");
        out.kind=Kind::polygon;out.vertices=vertices(raw.at("vertices"));
    } else if(kind=="compound"){
        const auto& parts=raw.at("parts");
        if(raw.size()!=2||!parts.is_array()||parts.empty()||parts.size()>8)
            throw std::invalid_argument("compound requires 1..8 flat shapes");
        out.kind=Kind::compound;
        for(const auto& entry:parts){
            const auto type=entry.at("type").get<std::string>();
            ShapePart part;
            part.offset=vec(entry.at("offset"));part.angle=optionalReal(entry,"angle",0);
            if(entry.size()!=(entry.contains("angle")?4U:3U))
                throw std::invalid_argument("invalid compound part fields");
            if(type=="circle"){part.kind=Kind::circle;part.radius=real(entry.at("radius"));}
            else if(type=="box"){part.kind=Kind::box;part.half=vec(entry.at("half"));}
            else if(type=="polygon"){part.kind=Kind::polygon;part.vertices=vertices(entry.at("vertices"));}
            else throw std::invalid_argument("unknown or nested compound collision shape");
            out.parts.push_back(std::move(part));
        }
    } else throw std::invalid_argument("unknown collision shape");
    return out;
}
std::uint64_t complexity(const Shape& shape){
    if(shape.kind==Kind::polygon)return shape.vertices.size();
    if(shape.kind!=Kind::compound)return 1;
    std::uint64_t sum=0;
    for(const auto& part:shape.parts)sum+=part.kind==Kind::polygon?part.vertices.size():part.kind==Kind::box?4:1;
    return sum;
}
// The bottom support in world Y is used only by top-facing one-way boxes.
double localBottom(Kind kind,double radius,Vec half,const std::vector<Vec>& verts,double angle){
    if(kind==Kind::circle)return radius;
    if(kind==Kind::box)return std::abs(std::sin(angle))*half.x+std::abs(std::cos(angle))*half.y;
    double edge=-std::numeric_limits<double>::infinity();
    for(const auto v:verts)edge=std::max(edge,rotate(v,angle).y);
    return edge;
}
double bottom(const Body& body,Vec center,double angle){
    const auto& s=body.shape;
    if(s.kind!=Kind::compound)return center.y+localBottom(s.kind,s.radius,s.half,s.vertices,angle);
    double edge=-std::numeric_limits<double>::infinity();
    for(const auto& part:s.parts)
        edge=std::max(edge,rotate(part.offset,angle).y+
                          localBottom(part.kind,part.radius,part.half,part.vertices,angle+part.angle));
    return center.y+edge;
}
} // namespace

World::World(Config config,std::vector<Body> bodies,std::vector<DistanceJoint> joints)
    : config_(config),bodies_(std::move(bodies)){
    if(config.hz<30||config.hz>240||config.substeps<1||config.substeps>16||
       config.iterations<1||config.iterations>32||!bound(config.gravity,100000)||
       !bound(config.speedLimit,100000)||config.speedLimit<1||
       !bound(config.angularSpeedLimit,1000)||config.angularSpeedLimit<1||
       !bound(config.bounceThreshold,100000)||config.bounceThreshold<0||
       bodies_.size()>128||joints.size()>256)throw std::invalid_argument("invalid shaped rigid world");
    std::ranges::sort(bodies_,{},&Body::id);
    Id previous=0;
    for(auto& b:bodies_){
        if(!b.id||b.id==previous||!bound(b.center,1e7)||!bound(b.velocity,100000)||
           !bound(b.angle,1e6)||!bound(b.angularVelocity,1000)||!bound(b.mass,1e6)||(b.mass!=0&&b.mass<.001)||
           !bound(b.friction,1)||b.friction<0||!bound(b.restitution,1)||b.restitution<0||
           (b.shape.kind!=Kind::circle&&b.shape.kind!=Kind::box&&!extended(b.shape.kind))||
           (b.kinematic&&b.mass!=0)||
           (b.oneWay&&(b.sensor||b.mass!=0||b.shape.kind!=Kind::box||b.angle!=0||b.angularVelocity!=0))||
           (b.shape.kind==Kind::circle&&(!bound(b.shape.radius,1e5)||b.shape.radius<.02))||
           (b.shape.kind==Kind::box&&(!bound(b.shape.half,1e5)||b.shape.half.x<.02||b.shape.half.y<.02)))
            throw std::invalid_argument("invalid shaped body");
        previous=b.id;
        if(extended(b.shape.kind))validateExtended(b.shape);
        const double inertia=b.shape.kind==Kind::circle?.5*square(b.shape.radius)
             :b.shape.kind==Kind::box?(square(b.shape.half.x)+square(b.shape.half.y))/3
             :extendedInertia(b.shape,1);
        if(!std::isfinite(inertia)||inertia<=0)throw std::invalid_argument("invalid shaped body inertia");
        radii_.push_back(radius(b));
        inverseMass_.push_back(b.mass?1/b.mass:0);
        inverseInertia_.push_back(b.mass?1/(b.mass*inertia):0);
        b.angle=std::remainder(b.angle,tau);
        b.velocity=(b.mass||b.kinematic)?vectorLimit(b.velocity,config_.speedLimit):Vec{};
        b.angularVelocity=(b.mass||b.kinematic)?std::clamp(b.angularVelocity,-config_.angularSpeedLimit,config_.angularSpeedLimit):0;
    }
    forces_.resize(bodies_.size());
    for(auto joint:joints){
        if(joint.a==joint.b||!bound(joint.anchorA,1e5)||!bound(joint.anchorB,1e5)||
           !bound(joint.length,1e5)||joint.length<.02||!bound(joint.stiffness,1)||joint.stiffness<0||
           !bound(joint.maxForce,1e12)||joint.maxForce<0||!bound(joint.damping,1)||joint.damping<0||
           (joint.mode!=JointMode::distance&&joint.mode!=JointMode::spring&&joint.mode!=JointMode::rope))
            throw std::invalid_argument("invalid shaped joint");
        if(joint.a>joint.b){std::swap(joint.a,joint.b);std::swap(joint.anchorA,joint.anchorB);}
        const auto find=[&](Id id){
            const auto it=std::ranges::lower_bound(bodies_,id,{},&Body::id);
            if(it==bodies_.end()||it->id!=id)throw std::invalid_argument("joint references missing body");
            return static_cast<std::size_t>(it-bodies_.begin());
        };
        const auto a=find(joint.a),b=find(joint.b);
        if(!bodies_[a].mass&&!bodies_[b].mass)throw std::invalid_argument("joint needs a dynamic body");
        links_.push_back({joint,a,b});
    }
    std::ranges::stable_sort(links_,[](const Link& a,const Link& b){
        return std::tie(a.a,a.b,a.joint.anchorA.x,a.joint.anchorA.y,a.joint.anchorB.x,a.joint.anchorB.y,
                        a.joint.length,a.joint.stiffness,a.joint.maxForce,a.joint.collideConnected,a.joint.mode,a.joint.damping)
             < std::tie(b.a,b.b,b.joint.anchorA.x,b.joint.anchorA.y,b.joint.anchorB.x,b.joint.anchorB.y,
                        b.joint.length,b.joint.stiffness,b.joint.maxForce,b.joint.collideConnected,b.joint.mode,b.joint.damping);
    });
}
bool World::applyImpulse(Id id,Vec impulse,std::optional<Vec> point){
    if(!bound(impulse,1e9)||(point&&!bound(*point,1e8)))throw std::invalid_argument("invalid shaped impulse");
    const auto it=std::ranges::lower_bound(bodies_,id,{},&Body::id);
    if(it==bodies_.end()||it->id!=id||!it->mass)return false;
    const auto i=static_cast<std::size_t>(it-bodies_.begin());
    it->velocity=vectorLimit(add(it->velocity,mul(impulse,inverseMass_[i])),config_.speedLimit);
    if(point)it->angularVelocity=std::clamp(it->angularVelocity+cross(sub(*point,it->center),impulse)*inverseInertia_[i],
                                           -config_.angularSpeedLimit,config_.angularSpeedLimit);
    return true;
}
bool World::applyAngularImpulse(Id id,double impulse){
    if(!bound(impulse,1e12))throw std::invalid_argument("invalid angular impulse");
    const auto it=std::ranges::lower_bound(bodies_,id,{},&Body::id);
    if(it==bodies_.end()||it->id!=id||!it->mass)return false;
    const auto i=static_cast<std::size_t>(it-bodies_.begin());
    it->angularVelocity=std::clamp(it->angularVelocity+impulse*inverseInertia_[i],
                                  -config_.angularSpeedLimit,config_.angularSpeedLimit);
    return true;
}
bool World::applyForce(Id id,Vec force){
    if(!bound(force,1e9))throw std::invalid_argument("invalid shaped force");
    const auto it=std::ranges::lower_bound(bodies_,id,{},&Body::id);
    if(it==bodies_.end()||it->id!=id||!it->mass)return false;
    auto& total=forces_[static_cast<std::size_t>(it-bodies_.begin())];
    const auto next=add(total,force);
    if(!bound(next,1e9))throw std::invalid_argument("accumulated shaped force limit");
    total=next;
    return true;
}
void World::step(){
    ++tick_;
    stepStats_={};
    const double dt=1.0/(config_.hz*config_.substeps);
    const auto n=bodies_.size();
    struct Constraint {std::size_t a,b;Vec point,rA,rB,normal;double target{},friction{},normalSum{},tangentSum{};};
    struct Correction {std::size_t a,b;Vec normal;double depth;};
    const auto effective=[&](std::size_t a,std::size_t b,Vec ra,Vec rb,Vec n0){
        return inverseMass_[a]+inverseMass_[b]+inverseInertia_[a]*square(cross(ra,n0))+inverseInertia_[b]*square(cross(rb,n0));
    };
    const auto accelerate=[&](std::size_t index,Vec displacement,Vec impulse){
        auto& b=bodies_[index];
        b.velocity=add(b.velocity,mul(impulse,inverseMass_[index]));
        b.angularVelocity+=cross(displacement,impulse)*inverseInertia_[index];
    };
    const auto velocities=[&](std::size_t a,std::size_t b,Vec ra,Vec rb){
        return sub(velocityAt(bodies_[b],rb),velocityAt(bodies_[a],ra));
    };
    std::vector<unsigned char> ignore(n*n,0);
    for(const auto& l:links_)if(!l.joint.collideConnected)ignore[l.a*n+l.b]=1;
    const bool hasOneWay=std::ranges::any_of(bodies_,[](const Body& b){return b.oneWay;});
    std::vector<unsigned char> held, heldNext;
    std::vector<Vec> oldCenters;
    std::vector<double> oldAngles;
    if(hasOneWay){
        held.resize(n*n);heldNext.resize(n*n);oldCenters.resize(n);oldAngles.resize(n);
        for(const auto& c:contacts_){
            const auto a=std::ranges::lower_bound(bodies_,c.a,{},&Body::id)-bodies_.begin();
            const auto b=std::ranges::lower_bound(bodies_,c.b,{},&Body::id)-bodies_.begin();
            if(bodies_[a].oneWay||bodies_[b].oneWay)held[a*n+b]=1;
        }
    }
    contacts_.clear();
    sensorEvents_.clear();
    std::vector<std::pair<Id,Id>> seenSensors;
    std::vector<Constraint> constraints;
    std::vector<Correction> push;
    std::vector<double> jointSums(links_.size());
    struct Sweep { double lo,hi,minY,maxY; std::size_t index; };
    std::vector<Sweep> sweep;
    std::vector<std::vector<std::size_t>> candidateRows(n);
    sweep.reserve(n);
    for(unsigned substep=0;substep<config_.substeps;++substep){
        constraints.clear();push.clear();
        std::fill(jointSums.begin(),jointSums.end(),0.0);
        seenSensors.clear();
        if(hasOneWay)std::fill(heldNext.begin(),heldNext.end(),0);
        for(std::size_t i=0;i<n;++i){
            auto& b=bodies_[i];
            if(hasOneWay){oldCenters[i]=b.center;oldAngles[i]=b.angle;}
            if(!b.mass&&!b.kinematic)continue;
            if(b.mass){
                auto acceleration=config_.gravity;
                if(forces_[i].x!=0||forces_[i].y!=0)
                    acceleration=add(acceleration,mul(forces_[i],inverseMass_[i]));
                b.velocity=vectorLimit(add(b.velocity,mul(acceleration,dt)),config_.speedLimit);
            }
            b.angularVelocity=std::clamp(b.angularVelocity,-config_.angularSpeedLimit,config_.angularSpeedLimit);
            b.center=add(b.center,mul(b.velocity,dt));
            b.angle=std::remainder(b.angle+b.angularVelocity*dt,tau);
        }
        const auto testPair=[&](std::size_t i,std::size_t j){
            ++stepStats_.testedPairs;
            auto& a=bodies_[i];auto& b=bodies_[j];
            if(ignore[i*n+j]||!pair(a,b,radii_[i]+radii_[j]))return;
            ++stepStats_.shapeTests;
            auto g=collision(a,b);
            if(!g)return;
            if(a.sensor||b.sensor){seenSensors.emplace_back(a.id,b.id);return;}
            if(a.oneWay||b.oneWay){
                const auto p=a.oneWay?i:j,k=a.oneWay?j:i;
                const auto& platform=bodies_[p];const auto& pawn=bodies_[k];
                const double oldTop=oldCenters[p].y-platform.shape.half.y;
                const double oldBottom=bottom(pawn,oldCenters[k],oldAngles[k]);
                if(pawn.velocity.y<platform.velocity.y-eps||(!held[i*n+j]&&oldBottom>oldTop+.02))return;
                const double top=platform.center.y-platform.shape.half.y;
                const double depth=bottom(pawn,pawn.center,pawn.angle)-top;
                if(depth<=eps)return;
                heldNext[i*n+j]=1;
                const auto face=Vec{std::clamp(pawn.center.x,platform.center.x-platform.shape.half.x,
                                              platform.center.x+platform.shape.half.x),top};
                g=Geometry{{0,a.oneWay?-1.0:1.0},depth,{face,{}}};
            }
            push.push_back({i,j,g->normal,g->depth});
            const double friction=std::sqrt(a.friction*b.friction);
            for(unsigned k=0;k<g->count;++k){
                const auto p=g->points[k], ra=sub(p,a.center),rb=sub(p,b.center);
                const double vn=dot(velocities(i,j,ra,rb),g->normal);
                const double target=vn<=-config_.bounceThreshold?-vn*std::min(a.restitution,b.restitution):0;
                constraints.push_back({i,j,p,ra,rb,g->normal,target,friction});
            }
        };
        if(config_.sweepBroadphase){
            sweep.clear();
            for(auto& row:candidateRows)row.clear();
            for(std::size_t i=0;i<n;++i){
                const auto& p=bodies_[i].center;
                // Bound the same circumscribed disks as the original test.
                // Round intervals outward so touching candidates aren't lost.
                const auto r=radii_[i];
                const auto inf=std::numeric_limits<double>::infinity();
                sweep.push_back({std::nextafter(p.x-r,-inf),std::nextafter(p.x+r,inf),
                                 std::nextafter(p.y-r,-inf),std::nextafter(p.y+r,inf),i});
            }
            std::ranges::sort(sweep,[](const Sweep& a,const Sweep& b){
                return std::tie(a.lo,a.index)<std::tie(b.lo,b.index);
            });
            for(std::size_t a=0;a<n;++a)for(std::size_t b=a+1;b<n&&sweep[b].lo<=sweep[a].hi;++b){
                const auto& x=sweep[a];const auto& y=sweep[b];
                if(x.maxY<y.minY||y.maxY<x.minY)continue;
                const auto [i,j]=std::minmax(x.index,y.index);
                candidateRows[i].push_back(j);
            }
            // The iterative solver depends on contact order. Keep the legacy ID order.
            for(std::size_t i=0;i<n;++i){
                auto& row=candidateRows[i];
                std::ranges::sort(row);
                for(const auto j:row)testPair(i,j);
            }
        } else {
            for(std::size_t i=0;i<n;++i)for(std::size_t j=i+1;j<n;++j)testPair(i,j);
        }
        // Sensor changes are reported at actual observed substep boundaries,
        // before any positional correction. Solver never applies an impulse.
        if(!seenSensors.empty()||!previousSensors_.empty()){
            std::size_t a=0,b=0;
            while(a<previousSensors_.size()||b<seenSensors.size()){
                if(b==seenSensors.size()||(a<previousSensors_.size()&&previousSensors_[a]<seenSensors[b])){
                    const auto [x,y]=previousSensors_[a++];sensorEvents_.push_back({x,y,false});
                }else if(a==previousSensors_.size()||seenSensors[b]<previousSensors_[a]){
                    const auto [x,y]=seenSensors[b++];sensorEvents_.push_back({x,y,true});
                }else{++a;++b;}
            }
            previousSensors_.swap(seenSensors);
        }
        if(hasOneWay)held.swap(heldNext);
        for(unsigned it=0;it<config_.iterations;++it){
            for(auto& c:constraints){
                auto rel=velocities(c.a,c.b,c.rA,c.rB);
                const auto n0=c.normal,t=turn(n0);
                double change=(c.target-dot(rel,n0))/effective(c.a,c.b,c.rA,c.rB,n0);
                const double j=std::max(0.0,c.normalSum+change);
                auto force=mul(n0,j-c.normalSum);
                c.normalSum=j;
                accelerate(c.a,c.rA,mul(force,-1));accelerate(c.b,c.rB,force);
                rel=velocities(c.a,c.b,c.rA,c.rB);
                const double allowed=j*c.friction;
                change=-dot(rel,t)/effective(c.a,c.b,c.rA,c.rB,t);
                const double f=std::clamp(c.tangentSum+change,-allowed,allowed);
                force=mul(t,f-c.tangentSum);
                c.tangentSum=f;
                accelerate(c.a,c.rA,mul(force,-1));accelerate(c.b,c.rB,force);
            }
            for(std::size_t index=0;index<links_.size();++index){
                const auto& l=links_[index];const auto& a=bodies_[l.a];const auto& b=bodies_[l.b];
                const auto ra=rotate(l.joint.anchorA,a.angle),rb=rotate(l.joint.anchorB,b.angle);
                const auto delta=sub(add(b.center,rb),add(a.center,ra));
                const auto length=len(delta), distance=length-l.joint.length;
                const auto n0=length>eps?mul(delta,1/length):Vec{1,0};
                if((l.joint.mode==JointMode::spring&&it>0)||(l.joint.mode==JointMode::rope&&distance<-eps))continue;
                const double rel=dot(velocities(l.a,l.b,ra,rb),n0);
                const double weight=effective(l.a,l.b,ra,rb,n0);
                const double cap=l.joint.maxForce>0?l.joint.maxForce*dt:std::numeric_limits<double>::infinity();
                double change{};
                if(l.joint.mode==JointMode::spring){
                    const double hz=config_.hz;
                    // Implicit spring-damper update with stiffness normalized
                    // to the engine tick rate and a bounded substep impulse.
                    const double gain=l.joint.stiffness*hz*hz, drag=2*l.joint.damping*hz;
                    const double kick=std::clamp(-dt*(gain*distance+(drag+dt*gain)*rel)/
                                                  (1+dt*drag+dt*dt*gain),
                                                  -config_.speedLimit/4,config_.speedLimit/4);
                    change=kick/weight;
                }else{
                    const double target=std::clamp(-l.joint.stiffness*distance/dt,-config_.speedLimit/4,config_.speedLimit/4);
                    change=(target-rel)/weight;
                    if(l.joint.damping>0)change/=1+l.joint.damping;
                }
                const double next=std::clamp(jointSums[index]+change,-cap,l.joint.mode==JointMode::rope?0.:cap);
                auto impulse=mul(n0,next-jointSums[index]);
                jointSums[index]=next;
                accelerate(l.a,ra,mul(impulse,-1));accelerate(l.b,rb,impulse);
            }
        }
        for(const auto& p:push){
            const auto ma=inverseMass_[p.a],mb=inverseMass_[p.b];
            // Retain a tiny tolerance against contact chatter (0.005 px).
            const auto correction=mul(p.normal,.66*std::max(0.0,p.depth-.005)/(ma+mb));
            bodies_[p.a].center=sub(bodies_[p.a].center,mul(correction,ma));
            bodies_[p.b].center=add(bodies_[p.b].center,mul(correction,mb));
        }
        for(auto& b:bodies_)if(b.mass){
            b.velocity=vectorLimit(b.velocity,config_.speedLimit);
            b.angularVelocity=std::clamp(b.angularVelocity,-config_.angularSpeedLimit,config_.angularSpeedLimit);
        }
        // Expose the last substep's contact set, not a historic accumulation.
        if(substep+1==config_.substeps)for(const auto& c:constraints)
            contacts_.push_back({bodies_[c.a].id,bodies_[c.b].id,c.point,c.normal,c.normalSum});
    }
    std::fill(forces_.begin(),forces_.end(),Vec{});
}

int main(int argc,char** argv){
    try {
        if(argc!=3)throw std::invalid_argument("usage: engine rigid-shape-2d SCENE.json");
        if(std::string_view(argv[2])=="--help"){
            std::cout<<"usage: engine rigid-shape-2d SCENE.json\n"
                     <<"Bounded fixed-substep simulation, JSON samples on stdout.\n"
                     <<"Shapes: circle, box, convex polygon (3–16 vertices), compound (1–8 flat parts).\n"
                     <<"Body flags: kinematic (mass 0), sensor (begin/end), one_way (axis-aligned mass-0 box).\n"
                     <<"Joints: distance, spring, rope. Actions: impulse, angular_impulse, per-tick force.\n"
                     <<"Arbitrary shaped contacts are discrete; use rigid-2d for continuous AABB.\n";
            return 0;
        }
        std::ifstream f(argv[2],std::ios::binary);
        if(!f)throw std::invalid_argument("cannot open shaped rigid scene");
        constexpr std::size_t maxFile=2*1024*1024;
        std::string raw(maxFile+1,'\0');
        f.read(raw.data(),static_cast<std::streamsize>(raw.size()));
        if(f.bad()||static_cast<std::size_t>(f.gcount())>maxFile)throw std::invalid_argument("shaped rigid scene too large");
        raw.resize(static_cast<std::size_t>(f.gcount()));
        const auto scene=Json::parse(raw);
        const auto cfg=scene.value("config",Json::object());
        if(!cfg.is_object())throw std::invalid_argument("invalid shaped rigid config");
        Config config;
        config.hz=optionalUInt(cfg,"hz",config.hz);
        config.substeps=optionalUInt(cfg,"substeps",config.substeps);
        config.iterations=optionalUInt(cfg,"iterations",config.iterations);
        config.gravity=optionalVec(cfg,"gravity",config.gravity);
        config.speedLimit=optionalReal(cfg,"speed_limit",config.speedLimit);
        config.angularSpeedLimit=optionalReal(cfg,"angular_speed_limit",config.angularSpeedLimit);
        config.bounceThreshold=optionalReal(cfg,"bounce_threshold",config.bounceThreshold);
        const auto broadphase=cfg.value("broadphase",std::string("sweep"));
        if(broadphase!="sweep"&&broadphase!="brute")throw std::invalid_argument("unknown broadphase");
        config.sweepBroadphase=broadphase=="sweep";
        const auto reportStats=scene.value("stats",false);
        const auto frames=optionalUInt(scene,"ticks",1), stride=optionalUInt(scene,"sample_every",frames);
        const auto& items=scene.at("bodies");
        const auto constraints=scene.value("joints",Json::array());
        if(!items.is_array()||items.size()>128||!constraints.is_array()||constraints.size()>256||
           frames<1||frames>3600||stride<1||config.substeps<1||config.substeps>16||
           config.iterations<1||config.iterations>32||
           std::uint64_t(frames)*config.substeps*config.iterations*(items.size()*items.size()+constraints.size())>100'000'000)
            throw std::invalid_argument("shaped body, joint, tick or work limit");
        std::vector<Body> bodies;
        for(const auto& item:items){
            Body b;
            b.id=uint(item.at("id"));b.center=vec(item.at("center"));
            b.shape=parseShape(item.at("shape"));
            b.velocity=optionalVec(item,"velocity",b.velocity);
            b.angle=optionalReal(item,"angle",b.angle);
            b.angularVelocity=optionalReal(item,"angular_velocity",b.angularVelocity);
            b.mass=optionalReal(item,"mass",b.mass);
            b.friction=optionalReal(item,"friction",b.friction);
            b.restitution=optionalReal(item,"restitution",b.restitution);
            b.layer=optionalUInt(item,"layer",b.layer);
            b.mask=optionalUInt(item,"mask",b.mask);
            b.kinematic=item.value("kinematic",false);
            b.sensor=item.value("sensor",false);
            b.oneWay=item.value("one_way",false);
            bodies.push_back(std::move(b));
        }
        const bool reportSensors=std::ranges::any_of(bodies,[](const Body& b){return b.sensor;});
        std::uint64_t shapeWork=0;
        for(std::size_t i=0;i<bodies.size();++i)for(std::size_t j=i+1;j<bodies.size();++j){
            if(extended(bodies[i].shape.kind)||extended(bodies[j].shape.kind))
                shapeWork+=complexity(bodies[i].shape)*complexity(bodies[j].shape);
        }
        if(shapeWork*frames*config.substeps>50'000'000)
            throw std::invalid_argument("extended geometry work limit");
        std::vector<DistanceJoint> joints;
        for(const auto& item:constraints){
            const auto type=item.value("type",std::string{"distance"});
            DistanceJoint j;
            if(type=="spring")j.mode=JointMode::spring;
            else if(type=="rope")j.mode=JointMode::rope;
            else if(type!="distance")throw std::invalid_argument("unknown joint type");
            j.damping=optionalReal(item,"damping",j.damping);
            j.a=uint(item.at("a"));j.b=uint(item.at("b"));
            j.anchorA=optionalVec(item,"anchor_a",j.anchorA);
            j.anchorB=optionalVec(item,"anchor_b",j.anchorB);
            j.length=real(item.at("length"));
            j.stiffness=optionalReal(item,"stiffness",j.stiffness);
            j.maxForce=optionalReal(item,"max_force",j.maxForce);
            j.collideConnected=item.value("collide_connected",j.collideConnected);
            joints.push_back(j);
        }
        World world(config,std::move(bodies),std::move(joints));
        struct Action{unsigned at;Id id;std::optional<Vec> impulse,force,point;double angular;};
        std::vector<Action> actions;
        const auto actuate=scene.value("actions",Json::array());
        if(!actuate.is_array()||actuate.size()>4096)throw std::invalid_argument("shaped rigid actions limit");
        for(const auto& a:actuate){
            const auto tick=uint(a.at("tick"));
            const bool linear=a.contains("impulse"), angular=a.contains("angular_impulse"), force=a.contains("force");
            if(tick<1||tick>frames||int(linear)+int(angular)+int(force)!=1||(!linear&&a.contains("point")))
                throw std::invalid_argument("expected exactly one force or impulse at a valid tick");
            Action next{tick,uint(a.at("id")),std::nullopt,std::nullopt,std::nullopt,0};
            if(linear){next.impulse=vec(a.at("impulse"));if(a.contains("point"))next.point=vec(a.at("point"));}
            else if(force)next.force=vec(a.at("force"));
            else next.angular=real(a.at("angular_impulse"));
            actions.push_back(next);
        }
        std::ranges::stable_sort(actions,{},&Action::at);
        std::size_t job=0, budget=0;
        auto framesOut=Json::array(),sensorOut=Json::array();
        StepStats stats;
        for(unsigned t=1;t<=frames;++t){
            for(;job<actions.size()&&actions[job].at==t;++job){
                const auto& a=actions[job];
                if(!(a.impulse?world.applyImpulse(a.id,*a.impulse,a.point):
                     a.force?world.applyForce(a.id,*a.force):world.applyAngularImpulse(a.id,a.angular)))
                    throw std::invalid_argument("cannot apply force or impulse to that body");
            }
            world.step();
            stats.testedPairs+=world.stepStats().testedPairs;
            stats.shapeTests+=world.stepStats().shapeTests;
            if(reportSensors)for(const auto& e:world.sensorEvents()){
                if(++budget>100'000)throw std::invalid_argument("too much shaped rigid sensor output");
                sensorOut.push_back({{"a",e.a},{"b",e.b},{"tick",t},{"type",e.entered?"begin":"end"}});
            }
            if(t!=frames&&t%stride!=0)continue;
            budget+=world.bodies().size()+world.contacts().size();
            if(budget>100'000)throw std::invalid_argument("too much sampled shaped rigid output");
            auto bodiesOut=Json::array(),contactsOut=Json::array();
            for(const auto& b:world.bodies())bodiesOut.push_back({{"id",b.id},{"center",ary(b.center)},
                {"velocity",ary(b.velocity)},{"angle",b.angle},{"angular_velocity",b.angularVelocity}});
            for(const auto& c:world.contacts())contactsOut.push_back({{"a",c.a},{"b",c.b},
                {"point",ary(c.point)},{"normal",ary(c.normal)},{"impulse",c.impulse}});
            Json sample={{"tick",world.tick()},{"bodies",std::move(bodiesOut)},{"contacts",std::move(contactsOut)}};
            if(reportSensors){
                sample["sensor_events"]=std::move(sensorOut);
                sensorOut=Json::array();
            }
            framesOut.push_back(std::move(sample));
        }
        Json out={{"hz",config.hz},{"samples",std::move(framesOut)}};
        if(reportStats)out["stats"]={{"broadphase",broadphase},{"candidate_pair_tests",stats.testedPairs},
                                   {"narrowphase_tests",stats.shapeTests}};
        std::cout<<out.dump()<<'\n';
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"rigid-shape-2d: "<<e.what()<<'\n';
        return 2;
    }
}
} // namespace pixel::rigid_shape2d
