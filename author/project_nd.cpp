#include "author/io.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <numbers>

namespace pixel::author {
namespace {
using Vector = std::array<double,8>;
struct Projected { double x,y,z; };
struct View {int x,y,depth;};
void line(Image& image,std::vector<double>& z,Projected a,Projected b,Pixel ink) {
    const auto x0=int(std::lround(a.x)),y0=int(std::lround(a.y));
    const auto x1=int(std::lround(b.x)),y1=int(std::lround(b.y));
    const int n=std::max(std::abs(x1-x0),std::abs(y1-y0));
    for(int i=0;i<=n;++i) {
        double t=n?double(i)/n:.5;
        int x=std::lround(std::lerp(a.x,b.x,t)),y=std::lround(std::lerp(a.y,b.y,t));
        if(x<0||x>=image.w||y<0||y>=image.h) continue;
        double depth=std::lerp(a.z,b.z,t);
        auto& nearest=z[size_t(y)*image.w+x];
        if(depth>=nearest) {nearest=depth;image.at(x,y)=ink;}
    }
}
}
Json projectND(const Path& input,const Path& output) {
    const auto spec=readJson(input);
    only(spec,{"version","dimensions","size","scale","axes","rotations","vertices","edges"},"");
    integer(spec.at("version"),1,1,"/version");
    const int dimensions=integer(spec.at("dimensions"),2,8,"/dimensions");
    const auto size=point(spec.at("size"),"/size");
    if(size.x<8||size.y<8||size.x>256||size.y>256) throw Error("dimensions must be 8..256 pixels","/size");
    const double scale=real(spec.at("scale"),.25,32,"/scale");
    const auto& axis=spec.at("axes");
    list(axis,2,3,"/axes");
    auto index=[&](size_t n){return integer(axis[n],0,dimensions-1,"/axes");};
    View view{index(0),index(1),axis.size()>2?index(2):-1};
    if(view.x==view.y||view.depth==view.x||view.depth==view.y) throw Error("screen and depth axes must differ","/axes");
    struct Rotation { int a,b; double c,s; };
    std::vector<Rotation> rotations;
    if(spec.contains("rotations")) {
        const auto& entries=spec.at("rotations");
        list(entries,0,32,"/rotations");
        for(const auto& r:entries) {
            only(r,{"plane","degrees"},"/rotations");
            const auto& plane=r.at("plane");list(plane,2,2,"/rotations/plane");
            int a=integer(plane[0],0,dimensions-1,"/rotations/plane"),b=integer(plane[1],0,dimensions-1,"/rotations/plane");
            if(a==b) throw Error("rotation plane needs distinct axes","/rotations/plane");
            double theta=real(r.at("degrees"),-360,360,"/rotations/degrees")*std::numbers::pi/180.0;
            rotations.push_back({a,b,std::cos(theta),std::sin(theta)});
        }
    }
    std::vector<Projected> vertices;
    Json trace=Json::array();
    const auto& nodes=spec.at("vertices");
    list(nodes,2,1024,"/vertices");
    for(const auto& v:nodes) {
        list(v,dimensions,dimensions,"/vertices");
        Vector point{};
        for(int i=0;i<dimensions;++i) point[i]=real(v[i],-32,32,"/vertices");
        for(const auto& r:rotations) {
            double a=point[r.a],b=point[r.b];
            point[r.a]=r.c*a-r.s*b;point[r.b]=r.s*a+r.c*b;
        }
        Projected p{size.x/2.0+scale*point[view.x],size.y/2.0-scale*point[view.y],
                    view.depth<0?0.0:point[view.depth]};
        vertices.push_back(p);
        Json rotated=Json::array();
        for(int i=0;i<dimensions;++i) rotated.push_back(point[i]);
        trace.push_back({{"screen",{p.x,p.y}},{"depth",p.z},{"rotated",rotated}});
    }
    Image image(size.x,size.y);
    std::vector<double> depth(size_t(size.x)*size.y,-std::numeric_limits<double>::infinity());
    const auto& edges=spec.at("edges");
    list(edges,1,2048,"/edges");
    for(const auto& edge:edges) {
        only(edge,{"from","to","color"},"/edges");
        int a=integer(edge.at("from"),0,int(vertices.size())-1,"/edges/from");
        int b=integer(edge.at("to"),0,int(vertices.size())-1,"/edges/to");
        if(a==b) throw Error("edge cannot connect vertex to itself","/edges");
        auto ink=color(string(edge.at("color"),"/edges/color"));
        if(ink.a!=255) throw Error("wireframe edge color must be opaque","/edges/color");
        line(image,depth,vertices[a],vertices[b],ink);
    }
    Json summary={{"version",1},{"dimensions",dimensions},{"size",{size.x,size.y}},{"vertices",trace},
        {"revision",hash(spec.dump())},{"purpose","orthographic_wireframe_reference"}};
    bundle(output,[&](const Path& dir){
        rgbaPng(dir/"projection.png",image);
        rgbaPng(dir/"projection-4x.png",image,4);
        atomicFile(dir/"projection.json",summary.dump(2)+"\n");
    });
    return summary;
}
}

