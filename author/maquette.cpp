#include "author/io.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <numbers>
#include <set>
#include <deque>

namespace pixel::author {
namespace {
struct V { double x{},y{},z{}; };
V operator+(V a,V b) {return {a.x+b.x,a.y+b.y,a.z+b.z};}
V operator-(V a,V b) {return {a.x-b.x,a.y-b.y,a.z-b.z};}
V operator*(V a,double k) {return {a.x*k,a.y*k,a.z*k};}
double dot(V a,V b) {return a.x*b.x+a.y*b.y+a.z*b.z;}
V cross(V a,V b) {return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
V normalized(V a) {
    double n=std::sqrt(dot(a,a));
    if(n<1e-9) throw Error("zero vector or degenerate triangle","/geometry");
    return a*(1/n);
}
V vector(const Json& j,std::string_view path) {
    list(j,3,3,path);
    return {real(j[0],-128,128,path),real(j[1],-128,128,path),real(j[2],-128,128,path)};
}
struct UV { double u{},v{}; };
UV uv(const Json& value,std::string_view path){
    list(value,2,2,path);
    return {real(value[0],-1024,1024,path),real(value[1],-1024,1024,path)};
}
enum class Wrap { Clamp,Repeat,Mirror };
Wrap wrapping(const Json& j,const std::string& path){
    auto value=string(j,path);
    if(value=="clamp")return Wrap::Clamp;
    if(value=="repeat")return Wrap::Repeat;
    if(value=="mirror")return Wrap::Mirror;
    throw Error("unsupported texture address mode",path);
}
struct Texture {
    int w,h;
    Wrap u,v;
    std::vector<Pixel> pixels;
};
struct Surface {
    const Texture* atlas;
    std::vector<std::array<Pixel,3>> shaded;
    static int address(double x,int pixels,Wrap wrap){
        if(wrap==Wrap::Repeat)x-=std::floor(x);
        else if(wrap==Wrap::Mirror){
            x-=2*std::floor(x/2);
            if(x>1)x=2-x;
        }
        return std::clamp(int(std::floor(x*pixels)),0,pixels-1);
    }
    Pixel sample(UV q,int light) const {
        return shaded[size_t(address(q.v,atlas->h,atlas->v))*atlas->w+address(q.u,atlas->w,atlas->u)][light];
    }
};
uint8_t digit(char c,const std::string& p){
    if(c>='0'&&c<='9')return uint8_t(c-'0');
    if(c>='a'&&c<='f')return uint8_t(c-'a'+10);
    if(c>='A'&&c<='F')return uint8_t(c-'A'+10);
    throw Error("invalid RGB8 hexadecimal digit",p);
}
uint8_t textureChannel(uint8_t c,double factor){
    double src=double(c)/255.;
    const double linear=src<=.04045?src/12.92:std::pow((src+.055)/1.055,2.4);
    const auto q=linear*factor;
    const auto encoded=q<=.0031308?12.92*q:1.055*std::pow(q,1/2.4)-.055;
    return uint8_t(std::clamp(std::lround(encoded*255),0L,255L));
}
struct Triangle {
    V a,b,c,n;
    size_t material;
    const Surface* texture=nullptr;
    std::array<UV,3> texcoords{};
};
struct View { std::string id; V eye,right,up; };
struct Sample { double x,y,z; };
double wedge(Sample a,Sample b,double x,double y) {
    return (b.x-a.x)*(y-a.y)-(b.y-a.y)*(x-a.x);
}
class Model {
public:
    Point size;
    double scale;
    V light;
    std::vector<Triangle> triangles;
    std::vector<std::array<Pixel,3>> ramps;
    std::map<std::string,Texture> textures;
    std::deque<Surface> surfaces;
    std::map<std::string,V> marks;
    std::vector<View> views;
    explicit Model(const Json& data) {
        only(data,{"version","size","pixels_per_unit","light","materials","boxes","meshes","anchors","views","textures"},"");
        integer(data.at("version"),1,1,"/version");
        size=point(data.at("size"),"/size");
        if(size.x<8||size.y<8||size.x>128||size.y>128) throw Error("expected 8..128 native pixels","/size");
        scale=real(data.at("pixels_per_unit"),.125,32,"/pixels_per_unit");
        light=normalized(vector(data.at("light"),"/light"));
        std::map<std::string,size_t> material;
        const auto& mats=data.at("materials");
        if(!mats.is_object()||mats.empty()||mats.size()>32) throw Error("expected 1..32 named material ramps","/materials");
        for(const auto& [key,v]:mats.items()) {
            list(v,3,3,"/materials/"+key);
            std::array<Pixel,3> ramp;
            for(int i=0;i<3;++i) {
                ramp[i]=color(string(v[i],"/materials/"+key));
                if(ramp[i].a!=255) throw Error("material ramps must be opaque","/materials",key);
            }
            material.emplace(key,ramps.size()); ramps.push_back(ramp);
        }
        auto ink=[&](const Json& value,std::string_view p) {
            auto key=string(value,p);
            if(!material.contains(key)) throw Error("unknown material",std::string(p),key);
            return material.at(key);
        };
        if(data.contains("textures")){
            const auto& entries=data.at("textures");
            if(!entries.is_object()||entries.empty()||entries.size()>16)
                throw Error("provide 1..16 named RGB8 textures","/textures");
            size_t area=0;
            for(const auto& [key,t]:entries.items()){
                const auto path="/textures/"+key;
                if(key.empty()||key.size()>64)throw Error("invalid texture ID",path);
                only(t,{"size","rgb8","wrap_s","wrap_t"},path);
                auto dims=point(required(t,"size",path),path+"/size");
                if(dims.x<1||dims.y<1||dims.x>256||dims.y>256||
                   (area+=size_t(dims.x)*dims.y)>256*256*2)
                    throw Error("texture sample budget exceeded",path);
                const auto samples=string(required(t,"rgb8",path),path+"/rgb8");
                if(samples.size()!=size_t(dims.x)*dims.y*6)
                    throw Error("RGB8 hex length does not match dimensions",path+"/rgb8");
                Texture bitmap{dims.x,dims.y,wrapping(t.value("wrap_s",Json("repeat")),path+"/wrap_s"),
                    wrapping(t.value("wrap_t",Json("repeat")),path+"/wrap_t"),{}};
                auto samplePath=path+"/rgb8";
                auto channel=[&](size_t i){return uint8_t(digit(samples[i],samplePath)*16+digit(samples[i+1],samplePath));};
                bitmap.pixels.reserve(size_t(dims.x)*dims.y);
                for(size_t i=0;i<samples.size();i+=6)
                    bitmap.pixels.push_back({channel(i),channel(i+2),channel(i+4),255});
                textures.emplace(key,std::move(bitmap));
            }
        }
        size_t preparedSamples=0;
        auto tri=[&](V a,V b,V c,size_t m,const Surface* tex=nullptr,std::array<UV,3> uv={}) {
            if(triangles.size()>=384) throw Error("triangle budget exceeded","/geometry");
            triangles.push_back({a,b,c,normalized(cross(b-a,c-a)),m,tex,uv});
        };
        if(data.contains("boxes")) {
            const auto& boxes=data.at("boxes");
            list(boxes,1,32,"/boxes");
            for(const auto& b:boxes) {
                only(b,{"min","max","material"},"/boxes");
                auto a=vector(b.at("min"),"/boxes/min"),z=vector(b.at("max"),"/boxes/max");
                if(a.x>=z.x||a.y>=z.y||a.z>=z.z) throw Error("box must have positive dimensions","/boxes");
                std::array<V,8> v={a,{z.x,a.y,a.z},{z.x,z.y,a.z},{a.x,z.y,a.z},
                                  {a.x,a.y,z.z},{z.x,a.y,z.z},z,{a.x,z.y,z.z}};
                std::array<std::array<int,4>,6> faces={{{0,3,2,1},{4,5,6,7},{0,4,7,3},{1,2,6,5},{0,1,5,4},{3,7,6,2}}};
                auto m=ink(b.at("material"),"/boxes/material");
                for(auto f:faces) {tri(v[f[0]],v[f[1]],v[f[2]],m);tri(v[f[0]],v[f[2]],v[f[3]],m);}
            }
        }
        if(data.contains("meshes")) {
            const auto& meshes=data.at("meshes");
            list(meshes,1,32,"/meshes");
            for(const auto& q:meshes) {
                only(q,{"vertices","triangles","material","texcoords","texture","base_color"},"/meshes");
                const auto& src=q.at("vertices"); list(src,3,256,"/meshes/vertices");
                std::vector<V> v;
                for(const auto& entry:src) v.push_back(vector(entry,"/meshes/vertices"));
                auto m=ink(q.at("material"),"/meshes/material");
                const Surface* surface=nullptr;
                std::vector<UV> coords;
                if(q.contains("texture")){
                    auto name=string(q.at("texture"),"/meshes/texture");
                    if(!textures.contains(name))throw Error("unknown texture","/meshes/texture",name);
                    auto& tex=textures.at(name);
                    if((preparedSamples+=tex.pixels.size())>256*256*8)
                        throw Error("prepared texture sample budget exceeded","/meshes/texture");
                    const auto& coordinates=required(q,"texcoords","/meshes");
                    list(coordinates,v.size(),v.size(),"/meshes/texcoords");
                    for(const auto& a:coordinates)coords.push_back(uv(a,"/meshes/texcoords"));
                    auto factor=q.value("base_color",Json::array({1,1,1}));
                    list(factor,3,3,"/meshes/base_color");
                    const std::array<double,3> rgb{real(factor[0],0,1,"/meshes/base_color"),
                                                  real(factor[1],0,1,"/meshes/base_color"),
                                                  real(factor[2],0,1,"/meshes/base_color")};
                    Surface s{&tex,{}};s.shaded.reserve(tex.pixels.size());
                    std::array<std::array<std::array<uint8_t,256>,3>,3> lookup{};
                    for(size_t tone=0;tone<3;++tone)
                        for(size_t channel=0;channel<3;++channel)
                            for(size_t c=0;c<256;++c)
                                lookup[tone][channel][c]=textureChannel(uint8_t(c),rgb[channel]*std::array{.55,.82,1.}[tone]);
                    for(Pixel p:tex.pixels){
                        std::array<Pixel,3> out{};
                        for(size_t i=0;i<3;++i)
                            out[i]={lookup[i][0][p.r],lookup[i][1][p.g],lookup[i][2][p.b],255};
                        s.shaded.push_back(out);
                    }
                    surfaces.push_back(std::move(s));surface=&surfaces.back();
                }else if(q.contains("texcoords")||q.contains("base_color"))
                    throw Error("texture coordinates/base_color require a texture","/meshes");
                const auto& f=q.at("triangles"); list(f,1,384,"/meshes/triangles");
                for(const auto& t:f) {
                    list(t,3,3,"/meshes/triangles");
                    std::array<size_t,3> j{};
                    for(size_t i=0;i<3;++i)j[i]=size_t(integer(t[i],0,int(v.size())-1,"/meshes/triangles"));
                    tri(v[j[0]],v[j[1]],v[j[2]],m,surface,
                        surface?std::array{coords[j[0]],coords[j[1]],coords[j[2]]}:std::array<UV,3>{});
                }
            }
        }
        if(triangles.empty()) throw Error("provide boxes or triangulated meshes","/geometry");
        if(data.contains("anchors")) {
            const auto& anchors=data.at("anchors");
            if(!anchors.is_object()||anchors.size()>32) throw Error("expected named 3D anchors","/anchors");
            for(const auto& [k,v]:anchors.items()) marks.emplace(k,vector(v,"/anchors/"+k));
        }
        std::set<std::string> ids;
        const auto& src=data.at("views");
        list(src,1,16,"/views");
        for(const auto& v:src) {
            only(v,{"id","yaw","pitch"},"/views");
            auto id=string(v.at("id"),"/views/id");
            if(id.size()>32||id.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")!=std::string::npos||!ids.insert(id).second)
                throw Error("invalid or repeated view id","/views/id",id);
            const double rad=std::numbers::pi/180;
            double a=real(v.at("yaw"),-360,360,"/views/yaw")*rad;
            double b=real(v.at("pitch"),-89,89,"/views/pitch")*rad;
            V eye{std::sin(a)*std::cos(b),std::sin(b),std::cos(a)*std::cos(b)};
            V right{std::cos(a),0,-std::sin(a)};
            views.push_back({id,eye,right,cross(eye,right)});
        }
    }
    Sample project(V a,const View& v) const {
        return {size.x*.5+dot(a,v.right)*scale,size.y*.5-dot(a,v.up)*scale,dot(a,v.eye)};
    }
    std::pair<Image,Json> render(const View& v) const {
        Image image(size.x,size.y);
        std::vector<double> depth(size_t(size.x)*size.y,-std::numeric_limits<double>::infinity());
        bool clipped=false;
        for(const auto& t:triangles) {
            auto a=project(t.a,v),b=project(t.b,v),c=project(t.c,v);
            double determinant=wedge(a,b,c.x,c.y);
            if(std::abs(determinant)<1e-9) continue;
            double left=std::min({a.x,b.x,c.x}),right=std::max({a.x,b.x,c.x});
            double top=std::min({a.y,b.y,c.y}),bottom=std::max({a.y,b.y,c.y});
            clipped|=left<0||top<0||right>size.x||bottom>size.y;
            auto facing=dot(t.n,light);
            const int tone=facing<-.05?0:facing<.55?1:2;
            const auto color=ramps[t.material][tone];
            for(int y=std::max(0,int(std::floor(top)));y<std::min(size.y,int(std::ceil(bottom)));++y)
                for(int x=std::max(0,int(std::floor(left)));x<std::min(size.x,int(std::ceil(right)));++x) {
                    double u=wedge(b,c,x+.5,y+.5)/determinant,vv=wedge(c,a,x+.5,y+.5)/determinant,w=1-u-vv;
                    if(std::min({u,vv,w}) < -1e-10) continue;
                    double z=a.z*u+b.z*vv+c.z*w;
                    auto& prev=depth[size_t(y)*size.x+x];
                    if(z>prev+1e-9) {
                        prev=z;
                        if(t.texture){
                            const auto& q=t.texcoords;
                            image.at(x,y)=t.texture->sample({u*q[0].u+vv*q[1].u+w*q[2].u,
                                                           u*q[0].v+vv*q[1].v+w*q[2].v},tone);
                        }else image.at(x,y)=color;
                    }
                }
        }
        int left=size.x,right=-1,top=size.y,bottom=-1,count=0;
        for(int y=0;y<size.y;++y) for(int x=0;x<size.x;++x) if(image.at(x,y).a) {
            ++count;left=std::min(left,x);right=std::max(right,x);top=std::min(top,y);bottom=std::max(bottom,y);
        }
        Json anchors=Json::object();
        for(const auto& [name,mark]:marks) {
            auto p=project(mark,v);
            int x=int(std::floor(p.x)),y=int(std::floor(p.y));
            bool inside=x>=0&&x<size.x&&y>=0&&y<size.y;
            anchors[name]={{"pixel",{x,y}},{"in_view",inside},{"occluded",inside&&depth[size_t(y)*size.x+x]>p.z+1/scale}};
        }
        return {std::move(image),{{"id",v.id},{"pixels",count},{"clipped",clipped},{"anchors",anchors},
            {"bounds",count?Json::array({left,top,right-left+1,bottom-top+1}):Json(nullptr)}}};
    }
};
}
Json renderMaquette(const Path& input,const Path& output) {
    auto spec=readJson(input);
    Model model(spec);
    auto count=model.views.size();
    Json report={{"version",1},{"revision",hash(spec.dump())},{"role","proportion_reference_not_final_art"},
                 {"pixels_per_unit",model.scale},{"native_size",{model.size.x,model.size.y}},
                 {"triangles",model.triangles.size()},{"views",Json::array()}};
    if(!model.textures.empty())report["texture_count"]=model.textures.size();
    bundle(output,[&](const Path& dir){
        int cols=int(std::min(size_t(4),count));
        Image atlas(model.size.x*cols,model.size.y*int((count+cols-1)/cols));
        for(size_t i=0;i<count;++i) {
            auto [frame,result]=model.render(model.views[i]);
            auto x=int(i%cols)*model.size.x,y=int(i/cols)*model.size.y;
            blit(atlas,frame,x,y);
            result["file"]=model.views[i].id+".png";
            result["atlas_at"]={x,y};
            rgbaPng(dir/result["file"].get<std::string>(),frame);
            report["views"].push_back(result);
        }
        rgbaPng(dir/"views.png",atlas);
        rgbaPng(dir/"views-4x.png",atlas,4);
        atomicFile(dir/"maquette.json",report.dump(2)+"\n");
    });
    return report;
}
}

