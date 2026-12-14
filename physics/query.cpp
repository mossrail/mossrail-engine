#include "physics/query.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <nlohmann/json.hpp>
#include <stdexcept>
#include <string_view>

namespace pixel::query {
namespace {
bool valid(Box b) {
    return std::isfinite(b.x) && std::isfinite(b.y) && std::isfinite(b.w) && std::isfinite(b.h)
        && b.w > 0 && b.h > 0 && std::isfinite(b.x + b.w) && std::isfinite(b.y + b.h)
        && b.x + b.w > b.x && b.y + b.h > b.y;
}
bool finite(Vec v) { return std::isfinite(v.x) && std::isfinite(v.y); }
bool intersect(Box a, Box b) {
    return a.x < b.x+b.w && b.x < a.x+a.w && a.y < b.y+b.h && b.y < a.y+a.h;
}
bool matches(const Collider& c, const Filter& f) {
    return (c.layer & f.mask) != 0 && (!f.sourceLayer || (c.mask & f.sourceLayer) != 0)
        && (c.area ? f.areas : f.bodies)
        && std::find(f.exclude.begin(), f.exclude.end(), c.id) == f.exclude.end();
}
struct SegmentHit { long double fraction; Vec normal; };
std::optional<SegmentHit> hitBox(Box b, Vec a, Vec end, bool hitInside) {
    const double right=b.x+b.w, bottom=b.y+b.h;
    const bool strictlyInside=a.x>b.x&&a.x<right&&a.y>b.y&&a.y<bottom;
    if(strictlyInside) return hitInside ? std::optional<SegmentHit>{{0,{}}} : std::nullopt;
    if(a.x==end.x && a.y==end.y) {
        if(hitInside && a.x>=b.x && a.x<=right && a.y>=b.y && a.y<=bottom)
            return SegmentHit{0,{}};
        return std::nullopt;
    }
    long double entry=-std::numeric_limits<long double>::infinity(), leave=1;
    Vec normal{};
    auto clip = [&](long double origin, long double delta, long double low, long double high,
                    Vec lowNormal, Vec highNormal) {
        if(delta==0) return origin>=low && origin<=high;
        long double near=(low-origin)/delta, far=(high-origin)/delta;
        if(delta<0) { std::swap(near,far); std::swap(lowNormal,highNormal); }
        if(near>entry) { entry=near; normal=lowNormal; } // X first on exact corner ties.
        leave=std::min(leave,far);
        return entry<=leave;
    };
    if(!clip(a.x,static_cast<long double>(end.x)-a.x,b.x,right,{-1,0},{1,0})
        ||!clip(a.y,static_cast<long double>(end.y)-a.y,b.y,bottom,{0,-1},{0,1})
        ||leave<0) return std::nullopt;
    if(entry<0) return hitInside && a.x>=b.x && a.x<=right && a.y>=b.y && a.y<=bottom
        ? std::optional<SegmentHit>{{0,{}}} : std::nullopt;
    return SegmentHit{entry,normal};
}

using Json=nlohmann::json;
Bits bits(const Json& j) {
    if(!j.is_number_integer()) throw std::invalid_argument("expected an unsigned 32-bit integer");
    if(!j.is_number_unsigned() && j.get<std::int64_t>()<0)
        throw std::invalid_argument("negative layer, mask or ID");
    const auto v=j.get<std::uint64_t>();
    if(v>std::numeric_limits<Bits>::max()) throw std::invalid_argument("integer out of 32-bit range");
    return static_cast<Bits>(v);
}
Bits optionalBits(const Json& j, std::string_view key, Bits fallback) {
    return j.contains(key) ? bits(j.at(key)) : fallback;
}
double number(const Json& j) {
    if(!j.is_number()) throw std::invalid_argument("expected a coordinate");
    return j.get<double>();
}
Box box(const Json& j) {
    if(!j.is_array()||j.size()!=4) throw std::invalid_argument("box requires [x,y,width,height]");
    return {number(j.at(0)),number(j.at(1)),number(j.at(2)),number(j.at(3))};
}
Vec vector(const Json& j) {
    if(!j.is_array()||j.size()!=2) throw std::invalid_argument("vector requires [x,y]");
    return {number(j.at(0)),number(j.at(1))};
}
Json vectors(Vec v) { return Json::array({v.x,v.y}); }
Json pairs(const std::vector<AreaPair>& found) {
    Json a=Json::array();
    for(const auto& p:found) a.push_back(Json::array({p.area,p.other}));
    return a;
}
} // namespace

bool canCollide(const Collider& a,const Collider& b) noexcept {
    return a.id!=b.id && (a.mask & b.layer)!=0 && (b.mask & a.layer)!=0;
}
World::World(std::vector<Collider> colliders) : colliders_(std::move(colliders)) {
    std::ranges::sort(colliders_,{},&Collider::id);
    Id previous=0;
    for(const auto& c:colliders_) {
        if(!c.id || c.id==previous || !valid(c.box))
            throw std::invalid_argument("colliders need nonzero unique IDs and finite positive boxes");
        previous=c.id;
    }
}
std::vector<Id> World::overlap(Box bounds,Filter filter) const {
    if(!valid(bounds)) throw std::invalid_argument("invalid overlap query box");
    std::vector<Id> result;
    for(const auto& c:colliders_) if(matches(c,filter)&&intersect(bounds,c.box)) result.push_back(c.id);
    return result;
}
std::optional<RayHit> World::raycast(Vec from,Vec to,Filter filter,bool hitInside) const {
    if(!finite(from)||!finite(to)) throw std::invalid_argument("ray endpoints must be finite");
    std::optional<RayHit> best;
    long double bestFraction=2;
    for(const auto& c:colliders_) if(matches(c,filter)) {
        auto hit=hitBox(c.box,from,to,hitInside);
        if(!hit || hit->fraction>=bestFraction) continue; // Equal fractions: smallest ID.
        bestFraction=hit->fraction;
        const double t=static_cast<double>(bestFraction);
        best=RayHit{c.id,t,{std::lerp(from.x,to.x,t),std::lerp(from.y,to.y,t)},hit->normal,c.area};
    }
    return best;
}
std::optional<ShapeHit> World::shapeCast(Box moving,Vec delta,Filter filter,bool hitInside) const {
    const Vec from{moving.x,moving.y},to{moving.x+delta.x,moving.y+delta.y};
    if(!valid(moving)||!finite(delta)||!finite(to)||
       !valid({to.x,to.y,moving.w,moving.h}))
        throw std::invalid_argument("invalid translated box for shape cast");
    std::optional<ShapeHit> best;
    long double bestFraction=2;
    for(const auto& c:colliders_) if(matches(c,filter)) {
        // Sweeping [x,x+w] against [lo,hi] is equivalent to tracing x
        // against [lo-w,hi]. Closed impacts are distinct from overlap().
        const Box expanded{c.box.x-moving.w,c.box.y-moving.h,c.box.w+moving.w,c.box.h+moving.h};
        if(!valid(expanded))throw std::invalid_argument("shape cast dimensions exceed finite world limits");
        auto hit=hitBox(expanded,from,to,hitInside);
        if(!hit||hit->fraction>=bestFraction) continue;
        bestFraction=hit->fraction;
        const double t=static_cast<double>(bestFraction);
        best=ShapeHit{c.id,t,{std::lerp(from.x,to.x,t),std::lerp(from.y,to.y,t)},hit->normal,c.area};
    }
    return best;
}
AreaChanges World::areaChanges(std::span<const AreaPair> previous,bool monitorAreas) const {
    AreaChanges result;
    for(const auto& a:colliders_) if(a.area)
        for(const auto& b:colliders_) if(a.id!=b.id&&(monitorAreas||!b.area)&&(a.mask&b.layer)&&intersect(a.box,b.box))
            result.current.push_back({a.id,b.id});
    std::vector<AreaPair> before(previous.begin(),previous.end());
    std::ranges::sort(before);
    before.erase(std::unique(before.begin(),before.end()),before.end());
    std::ranges::set_difference(result.current,before,std::back_inserter(result.entered));
    std::ranges::set_difference(before,result.current,std::back_inserter(result.exited));
    return result;
}

int main(int argc,char** argv) {
    try {
        if(argc==2 || (argc==3&&std::string_view(argv[2])=="--help")) {
            std::cout<<"engine physics-query SCENE.json\n"; return 0;
        }
        if(argc!=3) throw std::invalid_argument("usage: engine physics-query SCENE.json");
        std::ifstream f(argv[2],std::ios::binary);
        if(!f) throw std::runtime_error("unable to read query scene");
        constexpr std::size_t limit=4*1024*1024;
        std::string json(limit+1,'\0');
        f.read(json.data(),static_cast<std::streamsize>(json.size()));
        if(f.bad() || static_cast<std::size_t>(f.gcount())>limit) throw std::runtime_error("query scene too large or unreadable");
        json.resize(static_cast<std::size_t>(f.gcount()));
        const auto scene=Json::parse(json);
        const auto& shapes=scene.at("colliders");
        const auto& queries=scene.at("queries");
        if(!scene.is_object()||!shapes.is_array()||shapes.size()>4096||!queries.is_array()||queries.size()>1024)
            throw std::invalid_argument("scene must provide collider and query arrays within limits");
        std::vector<Collider> entries;
        entries.reserve(shapes.size());
        for(const auto& c:shapes) {
            entries.push_back({bits(c.at("id")),box(c.at("box")),optionalBits(c,"layer",1),
                optionalBits(c,"mask",allLayers),c.value("area",false)});
        }
        const World world(std::move(entries));
        const auto sensors=static_cast<std::size_t>(std::ranges::count_if(world.colliders(),&Collider::area));
        std::size_t work=0, resultItems=0;
        const auto spend=[&](std::size_t n) {
            work+=n;
            if(work>1'000'000) throw std::invalid_argument("query scene exceeds work budget");
        };
        const auto take=[&](std::size_t n) {
            resultItems+=n;
            if(resultItems>100'000) throw std::invalid_argument("query result exceeds item budget");
        };
        Json out=Json::array();
        for(const auto& q:queries) {
            const auto kind=q.at("type").get<std::string>();
            if(kind=="areas") {
                std::vector<AreaPair> previous;
                if(q.contains("previous")) {
                    const auto& prior=q.at("previous");
                    if(!prior.is_array()||prior.size()>65536)
                        throw std::invalid_argument("invalid previous area collection");
                    for(const auto& p:prior) {
                        if(!p.is_array()||p.size()!=2) throw std::invalid_argument("area pair requires [area,other]");
                        previous.push_back({bits(p.at(0)),bits(p.at(1))});
                    }
                }
                spend((sensors+1)*world.colliders().size()+previous.size());
                const auto changes=world.areaChanges(previous,q.value("monitor_areas",false));
                take(changes.current.size()+changes.entered.size()+changes.exited.size());
                out.push_back({{"current",pairs(changes.current)},
                    {"entered",pairs(changes.entered)},{"exited",pairs(changes.exited)}});
                continue;
            }
            std::vector<Id> excluded;
            if(q.contains("exclude")) {
                const auto& ex=q.at("exclude");
                if(!ex.is_array()||ex.size()>4096) throw std::invalid_argument("invalid exclusion array");
                for(const auto& id:ex) excluded.push_back(bits(id));
            }
            const Filter filter{optionalBits(q,"mask",allLayers),optionalBits(q,"source_layer",0),
                q.value("bodies",true),q.value("areas",false),excluded};
            spend((excluded.size()+1)*world.colliders().size());
            if(kind=="overlap") {
                const auto ids=world.overlap(box(q.at("box")),filter);
                take(ids.size());
                out.push_back(ids);
            }
            else if(kind=="raycast") {
                const auto hit=world.raycast(vector(q.at("from")),vector(q.at("to")),filter,q.value("hit_from_inside",false));
                if(!hit) out.push_back(nullptr);
                else out.push_back({{"id",hit->id},{"fraction",hit->fraction},{"point",vectors(hit->point)},
                                    {"normal",vectors(hit->normal)},{"area",hit->area}});
            } else if(kind=="shape_cast") {
                const auto hit=world.shapeCast(box(q.at("box")),vector(q.at("delta")),filter,
                                               q.value("hit_from_inside",false));
                if(!hit)out.push_back(nullptr);
                else out.push_back({{"id",hit->id},{"fraction",hit->fraction},{"position",vectors(hit->position)},
                                    {"normal",vectors(hit->normal)},{"area",hit->area}});
            } else throw std::invalid_argument("unknown query type: "+kind);
        }
        std::cout<<Json{{"results",std::move(out)}}.dump()<<'\n';
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"physics-query: "<<e.what()<<'\n';
        return 2;
    }
}
} // namespace pixel::query
