#include "author/lighting.hpp"
#include <algorithm>
#include <cmath>

namespace pixel::author {
void polygon(Mask& result,Point size,const Json& vertices,uint8_t value,bool worldCoordinates) {
    list(vertices,3,128,"/materials/polygon");
    std::vector<Point> points;
    for (auto& v:vertices) {
        auto p=point(v,"/materials/polygon");
        if (!worldCoordinates && (p.x<0||p.y<0||p.x>size.x||p.y>size.y)) throw Error("material vertex outside canvas","/materials/polygon");
        points.push_back(p);
    }
    double area=0;
    for (size_t i=0;i<points.size();++i) {
        auto a=points[i], b=points[(i+1)%points.size()];
        area+=double(a.x)*b.y-double(b.x)*a.y;
    }
    if (std::abs(area)<1) throw Error("material polygon is degenerate","/materials/polygon");
    int start=std::ranges::min(points,{},&Point::y).y;
    int end=std::ranges::max(points,{},&Point::y).y;
    for (int y=std::max(0,start);y<std::min(size.y,end);++y) {
        std::vector<double> intersections;
        auto a=points.back();
        for (auto b:points) {
            if ((a.y>y+.5)!=(b.y>y+.5))
                intersections.push_back(a.x+(y+.5-a.y)*(b.x-a.x)/(b.y-a.y));
            a=b;
        }
        std::ranges::sort(intersections);
        for (size_t i=0;i+1<intersections.size();i+=2) {
            int lo=std::clamp(int(std::ceil(intersections[i]-.5)),0,size.x);
            int hi=std::clamp(int(std::ceil(intersections[i+1]-.5)),lo,size.x);
            std::fill_n(result.begin()+size_t(y)*size.x+lo,hi-lo,value);
        }
    }
}
static std::array<double,256> linearLut() {
    std::array<double,256> linear{};
    for (size_t i=0;i<linear.size();++i) {
        double s=i/255.;
        linear[i]=s<=.04045?s/12.92:std::pow((s+.055)/1.055,2.4);
    }
    return linear;
}
Pixel lightColor(Pixel base,Pixel lamp,double strength) {
    static const auto linear=linearLut();
    auto encode=[](double val){
        val=std::clamp(val,0.,1.);
        double out=val<=.0031308?12.92*val:1.055*std::pow(val,1./2.4)-.055;
        return uint8_t(std::lround(out*255));
    };
    auto channel=[&](uint8_t in,uint8_t tone) {
        return encode(linear[in]+strength*linear[tone]*(1-linear[in]));
    };
    return {channel(base.r,lamp.r),channel(base.g,lamp.g),channel(base.b,lamp.b),base.a};
}
bool occluded(const Mask& shadow,Point size,Point from,Point to) {
    if (shadow.empty()) return false;
    int span=std::max(std::abs(to.x-from.x),std::abs(to.y-from.y));
    for (int i=1;i<span;++i) {
        int x=from.x+(to.x-from.x)*i/span,y=from.y+(to.y-from.y)*i/span;
        if (x>=0 && y>=0 && x<size.x && y<size.y && shadow[size_t(y)*size.x+x]) return true;
    }
    return false;
}
}
