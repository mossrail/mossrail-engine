#include "core/scene_graph.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <numbers>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace pixel::scene_graph {
namespace {
constexpr std::size_t limit=16384;
constexpr std::uintmax_t maxBytes=8u*1024u*1024u;
constexpr std::size_t none=std::numeric_limits<std::size_t>::max();
constexpr double localLimit=1e9;

[[noreturn]] void invalid(std::string message){throw std::invalid_argument(std::move(message));}
bool validId(std::string_view s){
    return !s.empty()&&s.size()<=128&&std::none_of(s.begin(),s.end(),[](unsigned char c){return c<32||c==127;});
}
bool validNumber(double n){return std::isfinite(n)&&std::abs(n)<=localLimit;}
bool finite(const Affine& m){
    const std::array values{m.a,m.b,m.c,m.d,m.tx,m.ty};
    return std::all_of(values.begin(),values.end(),[](double n){return std::isfinite(n);});
}
void validLocal(const Local& local, std::string_view id={}){
    const auto [x,y]=local.position;
    const auto [sx,sy]=local.scale;
    if(!validNumber(x)||!validNumber(y)||!validNumber(local.rotation_degrees)||!validNumber(sx)||!validNumber(sy))
        invalid("Local transform must have finite values in [-1000000000,1000000000]"+(id.empty()?std::string{}:": "+std::string(id)));
}
const Json& field(const Json& o,std::string_view key){
    const auto it=o.find(key);
    if(it==o.end())invalid("Missing scene graph field: "+std::string(key));
    return *it;
}
double scalar(const Json& j,std::string_view name){
    if(!j.is_number())invalid(std::string(name)+" must be numeric");
    const auto n=j.get<double>();
    if(!validNumber(n))invalid(std::string(name)+" must be finite and within the local transform range");
    return n;
}
Vec pair(const Json& j,std::string_view name){
    if(!j.is_array()||j.size()!=2)invalid(std::string(name)+" must be an array of two numbers");
    return {scalar(j[0],name),scalar(j[1],name)};
}
std::string identifier(const Json& j,std::string_view label){
    if(!j.is_string())invalid(std::string(label)+" must be a string");
    auto id=j.get<std::string>();
    if(!validId(id))invalid(std::string(label)+" must contain 1–128 non-control bytes");
    return id;
}
Local readLocal(const Json& j){
    if(!j.is_object())invalid("local must be an object");
    Local local;
    if(j.contains("position"))local.position=pair(j["position"],"position");
    if(j.contains("rotation_degrees"))local.rotation_degrees=scalar(j["rotation_degrees"],"rotation_degrees");
    if(j.contains("scale"))local.scale=pair(j["scale"],"scale");
    // Reject misspelled transform properties instead of silently applying identity.
    for(auto it=j.cbegin();it!=j.cend();++it)
        if(it.key()!="position"&&it.key()!="rotation_degrees"&&it.key()!="scale")
            invalid("Unknown local transform field: "+it.key());
    return local;
}
std::uint32_t readBits(const Json& j,std::string_view label){
    if(!j.is_number_integer() || (!j.is_number_unsigned() && j.get<std::int64_t>()<0) ||
       j.get<std::uint64_t>()>0xffffffffu)
        invalid(std::string(label)+" must be a 32-bit unsigned integer");
    return j.get<std::uint32_t>();
}
Collider2D readCollider(const Json& j){
    if(!j.is_object())invalid("collider2d must be an object");
    for(auto it=j.cbegin();it!=j.cend();++it)
        if(it.key()!="box"&&it.key()!="layer"&&it.key()!="mask")
            invalid("Unknown collider2d field: "+it.key());
    const auto& b=field(j,"box");
    if(!b.is_array()||b.size()!=4)invalid("collider2d.box must be [x,y,width,height]");
    Collider2D c{{scalar(b[0],"box.x"),scalar(b[1],"box.y"),scalar(b[2],"box.width"),scalar(b[3],"box.height")}};
    if(c.box.w<.001||c.box.h<.001||c.box.w>1e6||c.box.h>1e6)
        invalid("collider2d box dimensions must be in [0.001,1000000]");
    if(j.contains("layer"))c.layer=readBits(j["layer"],"collider2d.layer");
    if(j.contains("mask"))c.mask=readBits(j["mask"],"collider2d.mask");
    if(!c.layer)invalid("collider2d.layer must include at least one layer bit");
    return c;
}
Box bounds(const Collider2D& c,const Affine& m){
    const auto [x,y,w,h]=c.box;
    // Transform the center and half-extents. A rotated/sheared collider is
    // represented explicitly by its conservative world AABB.
    const auto center=transformPoint(m,{x+w*.5,y+h*.5});
    const auto dx=std::abs(m.a)*w+std::abs(m.c)*h;
    const auto dy=std::abs(m.b)*w+std::abs(m.d)*h;
    const Box out{center.x-dx*.5,center.y-dy*.5,dx,dy};
    if(!std::isfinite(out.x)||!std::isfinite(out.y)||std::abs(out.x)>1e7||std::abs(out.y)>1e7||
       !std::isfinite(dx)||!std::isfinite(dy)||dx<.001||dy<.001||dx>1e6||dy>1e6)
        invalid("collider2d world AABB exceeds the rigid-2d range or is degenerate");
    // Don't interpret a zero-area affine as a solid even if its oblique
    // bounding box is nonempty.
    const auto det=m.a*m.d-m.b*m.c;
    if(!std::isfinite(det)||det==0)invalid("collider2d transform collapses its local box");
    return out;
}
}

Vec transformPoint(const Affine& m,Vec p){
    return {m.a*p.x+m.c*p.y+m.tx,m.b*p.x+m.d*p.y+m.ty};
}
Affine fromLocal(const Local& local){
    validLocal(local);
    const double radians=std::remainder(local.rotation_degrees,360.)*std::numbers::pi/180.;
    const double c=std::cos(radians),s=std::sin(radians);
    return {c*local.scale.x,s*local.scale.x,-s*local.scale.y,c*local.scale.y,local.position.x,local.position.y};
}
Affine compose(const Affine& p,const Affine& l){
    const Vec t=transformPoint(p,{l.tx,l.ty});
    return {p.a*l.a+p.c*l.b,p.b*l.a+p.d*l.b,p.a*l.c+p.c*l.d,p.b*l.c+p.d*l.d,t.x,t.y};
}
std::vector<Node> parse(const Json& doc){
    if(!doc.is_object()||!doc.contains("version")||!doc["version"].is_number_integer()||doc["version"]!=1)
        invalid("Expected scene graph version 1");
    const auto& list=field(doc,"nodes");
    if(!list.is_array()||list.size()>limit)invalid("nodes must be an array of at most 16384 elements");
    std::vector<Node> nodes;
    nodes.reserve(list.size());
    for(const auto& n:list){
        if(!n.is_object())invalid("Each scene graph node must be an object");
        Node node{identifier(field(n,"id"),"id"),std::nullopt,{}};
        if(n.contains("parent")&&!n["parent"].is_null())
            node.parent=identifier(n["parent"],"parent");
        if(n.contains("local"))node.local=readLocal(n["local"]);
        if(n.contains("collider2d"))node.collider=readCollider(n["collider2d"]);
        nodes.push_back(std::move(node));
    }
    return nodes;
}
std::vector<Affine> resolve(const std::vector<Node>& nodes){
    if(nodes.size()>limit)invalid("Scene graph may contain at most 16384 nodes");
    std::map<std::string_view,std::size_t,std::less<>> byId;
    for(std::size_t i=0;i<nodes.size();++i){
        const auto& node=nodes[i];
        if(!validId(node.id))invalid("id must contain 1–128 non-control bytes");
        if(!byId.emplace(node.id,i).second)invalid("Duplicate scene graph node: "+node.id);
        validLocal(node.local,node.id);
    }
    std::vector<std::size_t> parent(nodes.size(),none);
    for(std::size_t i=0;i<nodes.size();++i){
        if(!nodes[i].parent)continue;
        const auto found=byId.find(*nodes[i].parent);
        if(found==byId.end())invalid("Missing parent '"+*nodes[i].parent+"' of scene graph node: "+nodes[i].id);
        parent[i]=found->second;
    }
    // Iterative dependency walk: a deep valid chain never consumes the call stack.
    enum State : unsigned char { unseen, visiting, resolved };
    std::vector<State> states(nodes.size(),unseen);
    std::vector<Affine> world(nodes.size());
    std::vector<std::size_t> chain;
    for(std::size_t i=0;i<nodes.size();++i){
        if(states[i]==resolved)continue;
        auto at=i;
        while(at!=none&&states[at]==unseen){
            states[at]=visiting;chain.push_back(at);at=parent[at];
        }
        if(at!=none&&states[at]==visiting)invalid("Cycle in scene graph at node: "+nodes[at].id);
        while(!chain.empty()){
            const auto j=chain.back();chain.pop_back();
            const Affine local=fromLocal(nodes[j].local);
            world[j]=parent[j]==none?local:compose(world[parent[j]],local);
            if(!finite(world[j]))invalid("World transform overflow at scene graph node: "+nodes[j].id);
            states[j]=resolved;
        }
    }
    return world;
}
Json resolveDocument(const Json& doc){
    const auto nodes=parse(doc);
    const auto world=resolve(nodes);
    Json result=Json::array();
    for(std::size_t i=0;i<nodes.size();++i){
        const auto& m=world[i];
        Json row={{"id",nodes[i].id},{"parent",nodes[i].parent?Json(*nodes[i].parent):Json(nullptr)},
                  {"world",{m.a,m.b,m.c,m.d,m.tx,m.ty}}};
        if(const auto& c=nodes[i].collider){
            const auto b=bounds(*c,m);
            row["collider2d_world"]={{"box",{b.x,b.y,b.w,b.h}},{"layer",c->layer},{"mask",c->mask}};
        }
        result.push_back(std::move(row));
    }
    return {{"version",1},{"nodes",std::move(result)}};
}
int main(int argc,char** argv){
    constexpr std::string_view usage="Usage: engine scene-graph resolve FILE.json\n"
        "Outputs each node's world matrix [a,b,c,d,tx,ty] in source order.\n";
    if(argc==3&&std::string_view(argv[2])=="--help"){std::cout<<usage;return 0;}
    try{
        if(argc!=4||std::string_view(argv[2])!="resolve")invalid(std::string(usage));
        const std::filesystem::path path=argv[3];
        if(!std::filesystem::is_regular_file(path))invalid("Scene graph must be a regular file");
        if(std::filesystem::file_size(path)>maxBytes)invalid("Scene graph exceeds the 8 MiB data limit");
        std::ifstream stream(path,std::ios::binary);
        if(!stream)invalid("Cannot open scene graph: "+path.string());
        const auto result=resolveDocument(Json::parse(stream)); // No partial stdout on validation failure.
        std::cout<<result.dump()<<'\n';
        return 0;
    }catch(const std::exception& e){
        std::cerr<<"Scene graph: "<<e.what()<<'\n';
        return 1;
    }
}
}
