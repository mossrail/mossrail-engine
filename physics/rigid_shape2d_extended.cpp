#include "physics/rigid_shape2d_extended.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <numbers>
#include <stdexcept>
#include <tuple>

namespace pixel::rigid_shape2d {
namespace {
constexpr std::size_t MaxVertices=16,MaxParts=8;
constexpr double Eps=1e-8,MinExtent=.02,MaxLocal=1e5;
constexpr double Pi=std::numbers::pi;
Vec add(Vec a,Vec b){return {a.x+b.x,a.y+b.y};}
Vec sub(Vec a,Vec b){return {a.x-b.x,a.y-b.y};}
Vec mul(Vec p,double scale){return {p.x*scale,p.y*scale};}
double dot(Vec a,Vec b){return a.x*b.x+a.y*b.y;}
double cross(Vec a,Vec b){return a.x*b.y-a.y*b.x;}
double length(Vec v){return std::hypot(v.x,v.y);}
Vec perpendicular(Vec v){return {-v.y,v.x};}
Vec rotate(Vec v,double angle){
    const auto c=std::cos(angle),s=std::sin(angle);
    return {v.x*c-v.y*s,v.x*s+v.y*c};
}
bool bound(double v,double max){return std::isfinite(v)&&std::abs(v)<=max;}
bool bound(Vec v,double max){return bound(v.x,max)&&bound(v.y,max);}
void need(bool condition,const char* reason){
    if(!condition) throw std::invalid_argument(reason);
}

struct Piece {
    Kind kind;
    double radius;
    Vec half,offset;
    double angle;
    std::span<const Vec> vertices;
};

template<class Fn>
void eachPiece(const Shape& shape,Fn apply){
    if(shape.kind!=Kind::compound){
        apply(Piece{shape.kind,shape.radius,shape.half,{},0,shape.vertices});
        return;
    }
    need(!shape.parts.empty()&&shape.parts.size()<=MaxParts,"invalid compound part count");
    for(const auto& part:shape.parts){
        apply(Piece{part.kind,part.radius,part.half,part.offset,part.angle,part.vertices});
    }
}

void validatePolygon(std::span<const Vec> points){
    need(points.size()>=3&&points.size()<=MaxVertices,"polygon needs 3–16 vertices");
    for(const auto p:points) need(bound(p,MaxLocal),"polygon vertex outside local bounds");
    const auto a=points[0],b=points[1],c=points[2];
    const auto side=cross(sub(b,a),sub(c,a));
    need(std::abs(side)>Eps,"polygon vertices must be strictly convex");
    const double winding=side>0?1.:-1.;
    for(std::size_t i=0;i<points.size();++i){
        const auto p=points[i];
        const auto k=(i+1)%points.size();
        const auto edge=sub(points[k],p);
        const auto len=length(edge);
        need(len>=MinExtent,"polygon edge is too short");
        // Testing every other vertex against every directed edge rejects
        // collinearity, reflex corners, duplicate vertices and star orderings.
        const auto inward=mul(perpendicular(edge),winding/len);
        for(std::size_t j=0;j<points.size();++j)
            if(j!=i&&j!=k)
                need(dot(inward,sub(points[j],p))>Eps,"polygon must be uniformly wound and strictly convex");
    }
}

std::array<Vec,4> boxCorners(Vec half){
    return {Vec{-half.x,-half.y},Vec{half.x,-half.y},half,Vec{-half.x,half.y}};
}
struct Primitive {
    bool circle{};
    Vec center{};
    double radius{};
    double outer{};
    std::array<Vec,MaxVertices> points{};
    std::size_t count{};
};
Primitive worldPiece(Piece p,const Body& b){
    Primitive out;
    out.center=add(b.center,rotate(p.offset,b.angle));
    out.circle=p.kind==Kind::circle;
    if(out.circle){out.radius=out.outer=p.radius;return out;}
    const auto box=boxCorners(p.half);
    const std::span<const Vec> corners=p.kind==Kind::box?std::span<const Vec>{box}:p.vertices;
    need(corners.size()>=3&&corners.size()<=MaxVertices,"invalid extended polygon topology");
    for(const auto vertex:corners){
        out.outer=std::max(out.outer,length(vertex));
        out.points[out.count++]=add(out.center,rotate(vertex,b.angle+p.angle));
    }
    return out;
}
struct Pieces {
    std::array<Primitive,MaxParts> data;
    std::size_t count{};
};
Pieces primitives(const Body& b){
    Pieces result;
    eachPiece(b.shape,[&](Piece part){result.data[result.count++]=worldPiece(part,b);});
    return result;
}

struct Range {double low,high;};
Range project(const Primitive& p,Vec axis,Vec origin){
    if(p.circle){
        const auto location=dot(sub(p.center,origin),axis);
        return {location-p.radius,location+p.radius};
    }
    Range bounds{std::numeric_limits<double>::infinity(),-std::numeric_limits<double>::infinity()};
    for(std::size_t i=0;i<p.count;++i){
        const auto value=dot(sub(p.points[i],origin),axis);
        bounds.low=std::min(bounds.low,value);
        bounds.high=std::max(bounds.high,value);
    }
    return bounds;
}

struct Support {double plane;Range tangent;};
Support support(const Primitive& p,Vec direction,Vec tangent,Vec origin){
    const auto plane=project(p,direction,origin).high;
    if(p.circle){
        const auto along=dot(sub(p.center,origin),tangent);
        return {plane,{along,along}};
    }
    Range along{std::numeric_limits<double>::infinity(),-std::numeric_limits<double>::infinity()};
    for(std::size_t i=0;i<p.count;++i){
        const auto v=sub(p.points[i],origin);
        if(plane-dot(v,direction)<=Eps){
            const auto side=dot(v,tangent);
            along.low=std::min(along.low,side);
            along.high=std::max(along.high,side);
        }
    }
    return {plane,along};
}

Vec nearestVertex(const Primitive& p,Vec center){
    auto best=p.points[0];
    auto amount=dot(sub(best,center),sub(best,center));
    for(std::size_t i=1;i<p.count;++i){
        const auto v=p.points[i],rel=sub(v,center);
        const auto current=dot(rel,rel);
        if(current<amount||(current==amount&&std::tie(v.x,v.y)<std::tie(best.x,best.y))){
            amount=current;best=v;
        }
    }
    return best;
}

std::optional<ExtendedContact> between(const Primitive& a,const Primitive& b){
    const auto delta=sub(b.center,a.center);
    if(length(delta)>a.outer+b.outer) return std::nullopt;
    if(a.circle&&b.circle){
        const auto d=length(delta),depth=a.radius+b.radius-d;
        if(depth<=Eps) return std::nullopt;
        const auto n=d>Eps?mul(delta,1/d):Vec{1,0};
        return ExtendedContact{n,depth,add(a.center,mul(n,a.radius-depth*.5))};
    }
    auto best=std::numeric_limits<double>::infinity();
    Vec normal{}, chosen{};
    const auto origin=a.center;
    const auto consider=[&](Vec axis){
        const auto size=length(axis);
        if(size<=Eps) return true; // a circle center may coincide with a vertex
        axis=mul(axis,1/size);
        if(axis.x<0||(axis.x==0&&axis.y<0)) axis=mul(axis,-1);
        const auto ra=project(a,axis,origin),rb=project(b,axis,origin);
        const auto positive=ra.high-rb.low,negative=rb.high-ra.low;
        if(positive<=Eps||negative<=Eps) return false;
        const auto depth=std::min(positive,negative);
        const auto side=positive<=negative?1.:-1.;
        if(depth<best-Eps||(std::abs(depth-best)<=Eps&&
                           std::tie(axis.y,axis.x)<std::tie(chosen.y,chosen.x))){
            best=depth;chosen=axis;normal=mul(axis,side);
        }
        return true;
    };
    const auto edges=[&](const Primitive& primitive){
        if(primitive.circle) return true;
        for(std::size_t i=0;i<primitive.count;++i){
            if(!consider(perpendicular(sub(primitive.points[(i+1)%primitive.count],primitive.points[i]))))
                return false;
        }
        return true;
    };
    if(!edges(a)||!edges(b)||
       (a.circle&&!consider(sub(a.center,nearestVertex(b,a.center))))||
       (b.circle&&!consider(sub(b.center,nearestVertex(a,b.center))))) return std::nullopt;
    if(!std::isfinite(best)) return std::nullopt;
    const auto tangent=perpendicular(normal);
    const auto sa=support(a,normal,tangent,origin),sb=support(b,mul(normal,-1),tangent,origin);
    // For intersecting support intervals use the patch center. For separated
    // support features use the midpoint of their nearest tangent coordinates.
    const auto low=std::max(sa.tangent.low,sb.tangent.low), high=std::min(sa.tangent.high,sb.tangent.high);
    const auto along=(low+high)*.5;
    const auto plane=(sa.plane-sb.plane)*.5;
    return ExtendedContact{normal,best,add(origin,add(mul(normal,plane),mul(tangent,along)))};
}

struct Moment {double area, perMass;};
Moment properties(Piece piece){
    if(piece.kind==Kind::circle){
        const auto r2=piece.radius*piece.radius;
        return {Pi*r2,.5*r2+dot(piece.offset,piece.offset)};
    }
    if(piece.kind==Kind::box){
        return {4*piece.half.x*piece.half.y,dot(piece.half,piece.half)/3+dot(piece.offset,piece.offset)};
    }
    // Shift before summing so small polygons placed far from the local
    // origin retain their centroid and inertia with stable precision.
    const auto base=piece.vertices.front();
    double signedArea2=0;
    Vec localCentroid{};
    for(std::size_t i=0;i<piece.vertices.size();++i){
        const auto a=sub(piece.vertices[i],base),b=sub(piece.vertices[(i+1)%piece.vertices.size()],base);
        const auto crossAB=cross(a,b);
        signedArea2+=crossAB;
        localCentroid=add(localCentroid,mul(add(a,b),crossAB));
    }
    localCentroid=mul(localCentroid,1/(3*signedArea2));
    double polar=0;
    for(std::size_t i=0;i<piece.vertices.size();++i){
        const auto a=sub(sub(piece.vertices[i],base),localCentroid);
        const auto b=sub(sub(piece.vertices[(i+1)%piece.vertices.size()],base),localCentroid);
        polar+=cross(a,b)*(dot(a,a)+dot(a,b)+dot(b,b));
    }
    const auto massCenter=add(piece.offset,rotate(add(base,localCentroid),piece.angle));
    return {std::abs(signedArea2)*.5,polar/(6*signedArea2)+dot(massCenter,massCenter)};
}
}

void validateExtended(const Shape& shape){
    need(shape.kind==Kind::compound?shape.vertices.empty():shape.parts.empty(),"nested or mixed extended shape data");
    eachPiece(shape,[&](Piece part){
        need(bound(part.offset,MaxLocal)&&bound(part.angle,1e6),"invalid compound transform");
        if(part.kind==Kind::polygon) validatePolygon(part.vertices);
        else{
            need(part.vertices.empty(),"non-polygon piece cannot contain vertices");
            if(part.kind==Kind::circle)
                need(bound(part.radius,MaxLocal)&&part.radius>=MinExtent,"invalid extended circle radius");
            else if(part.kind==Kind::box)
                need(bound(part.half,MaxLocal)&&part.half.x>=MinExtent&&part.half.y>=MinExtent,"invalid extended box extents");
            else throw std::invalid_argument("compound pieces cannot contain nested compounds");
        }
    });
}

double extendedRadius(const Shape& shape){
    double radius=0;
    eachPiece(shape,[&](Piece part){
        if(part.kind==Kind::circle) radius=std::max(radius,length(part.offset)+part.radius);
        else{
            const auto box=boxCorners(part.half);
            const std::span<const Vec> corners=part.kind==Kind::box?std::span<const Vec>{box}:part.vertices;
            for(const auto v:corners) radius=std::max(radius,length(add(part.offset,rotate(v,part.angle))));
        }
    });
    return radius;
}

double extendedInertia(const Shape& shape,double mass){
    need(bound(mass,1e6)&&mass>=0,"invalid extended shape mass");
    if(mass==0) return 0;
    double area=0,weighted=0;
    eachPiece(shape,[&](Piece part){
        const auto measure=properties(part);
        area+=measure.area;
        weighted+=measure.area*measure.perMass;
    });
    const auto inertia=mass*weighted/area;
    need(inertia>0&&std::isfinite(inertia),"invalid extended shape inertia");
    return inertia;
}

std::optional<ExtendedContact> extendedCollision(const Body& a,const Body& b){
    // Canonicalize by body ID so swapping caller order exactly reverses the
    // normal while keeping the chosen part pair and contact point.
    if(a.id>b.id){
        auto contact=extendedCollision(b,a);
        if(contact) contact->normal=mul(contact->normal,-1);
        return contact;
    }
    const auto pa=primitives(a),pb=primitives(b);
    std::optional<ExtendedContact> best;
    for(std::size_t i=0;i<pa.count;++i)
        for(std::size_t j=0;j<pb.count;++j){
            const auto contact=between(pa.data[i],pb.data[j]);
            if(contact&&(!best||contact->depth>best->depth+Eps)) best=contact;
        }
    return best;
}

}
