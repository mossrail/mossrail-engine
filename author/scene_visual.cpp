#include "author/scene_visual.hpp"
#include "author/io.hpp"
#include "core/scene_graph.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <iostream>
#include <map>

namespace pixel::author {
namespace {
constexpr std::string_view prefix = "data:image/png;base64,";
constexpr std::string_view glyphs = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
constexpr size_t MaxDraw = 32'000'000;
const Json& object(const Json& j) {
    if(!j.is_object()) throw Error("Esperado objeto visual.");
    return j;
}
Vec vector2(const Json& j) {
    list(j,2,2,"pivot");
    return {real(j[0],-1e9,1e9,"pivot/x"),real(j[1],-1e9,1e9,"pivot/y")};
}
Bytes unpackPng(const std::string& data, size_t& pixels) {
    if(!data.starts_with(prefix) || data.size()>5'500'000) throw Error("Esperado PNG embutido na cena.");
    const auto s=std::string_view(data).substr(prefix.size());
    if(s.empty() || s.size()%4) throw Error("Base64 inválido.");
    Bytes result;
    result.reserve(s.size()/4*3);
    for(size_t i=0;i<s.size();i+=4) {
        std::array<unsigned,4> bytes{};
        int pad=0;
        for(size_t b=0;b<4;++b) {
            const char c=s[i+b];
            const auto val=glyphs.find(c);
            if(c=='=' && b>=2 && i+4==s.size()) ++pad;
            else if(pad || val==std::string_view::npos) throw Error("Base64 inválido.");
            else bytes[b]=val;
        }
        if((pad==1 && (bytes[2]&3)) || (pad==2 && (bytes[1]&15))) throw Error("Base64 inválido.");
        result.push_back((bytes[0]<<2)|(bytes[1]>>4));
        if(pad<2) result.push_back((bytes[1]<<4)|(bytes[2]>>2));
        if(!pad) result.push_back((bytes[2]<<6)|bytes[3]);
    }
    if(result.size()<24 || std::string_view(reinterpret_cast<const char*>(result.data()+12),4)!="IHDR")
        throw Error("PNG sem cabeçalho.");
    const auto read=[&](size_t i) {
        return (uint32_t(result[i])<<24)|(uint32_t(result[i+1])<<16)|(uint32_t(result[i+2])<<8)|result[i+3];
    };
    const auto w=read(16),h=read(20);
    if(w==0 || h==0 || w>4096 || h>4096 || uint64_t(w)*h>4'000'000 || (pixels+=size_t(w)*h)>8'000'000)
        throw Error("PNG excede orçamento de pixels.");
    return result;
}
int pixelBound(double v,int high) {
    if(!std::isfinite(v)) throw Error("Transformação excede intervalo de desenho.");
    return static_cast<int>(std::clamp(std::ceil(v-0.5),0.0,double(high)));
}
void drawMap(Image& target, const Json& map, const Vec origin) {
    const auto tile=integer(map.at("tile"),1,256,"map/tile");
    const auto& rows=map.at("rows");
    list(rows,0,256,"map/rows");
    std::map<char32_t,Pixel> palette;
    const auto& colors=object(map.at("palette"));
    if(colors.size()>256) throw Error("Paleta de mapa excede 256 cores.");
    for(const auto& [key,val]:colors.items()) {
        const auto code=utf8(key);
        const auto hexcolor=string(val,"map/palette");
        if(code.size()!=1 || code[0]>0xffff || hexcolor.size()!=7 || hexcolor[0]!='#')
            throw Error("Paleta de tiles inválida.");
        palette.emplace(code[0],color(hexcolor));
    }
    for(size_t y=0;y<rows.size();++y) {
        const auto row=utf8(string(rows[y],"map/rows"));
        if(row.size()>256) throw Error("Largura do mapa excede 256 tiles.");
        const int ya=pixelBound(y*tile-origin.y,target.h),yb=pixelBound((y+1)*tile-origin.y,target.h);
        for(size_t x=0;x<row.size();++x) {
            const auto found=palette.find(row[x]);
            if(found==palette.end()) continue;
            const int a=pixelBound(x*tile-origin.x,target.w),b=pixelBound((x+1)*tile-origin.x,target.w);
            for(int py=ya;py<yb;++py)
                std::fill_n(target.pixels.begin()+size_t(py)*target.w+a,b-a,found->second);
        }
    }
}
bool drawSpriteVisual(Image& target, const Image& source, int w, int h, int frame, Vec pivot,
                 scene_graph::Affine m, Vec origin, size_t& drawn) {
    m.tx-=origin.x; m.ty-=origin.y;
    const double det=m.a*m.d-m.c*m.b;
    if(!std::isfinite(det)) throw Error("Transformação excede intervalo de desenho.");
    if(det==0) return false;
    const auto upper=scene_graph::transformPoint(m,{-pivot.x,-pivot.y});
    const auto ns=std::array{upper,scene_graph::transformPoint(m,{w-pivot.x,-pivot.y}),
        scene_graph::transformPoint(m,{-pivot.x,h-pivot.y}),scene_graph::transformPoint(m,{w-pivot.x,h-pivot.y})};
    double xa=upper.x,xb=upper.x,ya=upper.y,yb=upper.y;
    for(const auto& p:ns) {
        if(!std::isfinite(p.x)||!std::isfinite(p.y)) throw Error("Transformação excede intervalo de desenho.");
        xa=std::min(xa,p.x); xb=std::max(xb,p.x); ya=std::min(ya,p.y); yb=std::max(yb,p.y);
    }
    const int x0=pixelBound(xa,target.w),x1=pixelBound(xb,target.w),
              y0=pixelBound(ya,target.h),y1=pixelBound(yb,target.h);
    drawn+=size_t(x1-x0)*(y1-y0);
    if(drawn>MaxDraw) throw Error("Orçamento de composição excedido.");
    const int sx=frame%(source.w/w)*w, sy=frame/(source.w/w)*h;
    for(int y=y0;y<y1;++y) for(int x=x0;x<x1;++x) {
        const double dx=x+0.5-upper.x,dy=y+0.5-upper.y;
        const double u=(m.d*dx-m.c*dy)/det, v=(-m.b*dx+m.a*dy)/det;
        if(u>=0 && v>=0 && u<w && v<h)
            target.at(x,y)=sourceOver(source.at(sx+int(u),sy+int(v)),target.at(x,y));
    }
    return x1>x0 && y1>y0;
}
double applyMotion(std::vector<scene_graph::Node>& nodes,const Json& value,double time) {
    const auto& motion=object(value);
    const auto duration=real(motion.at("duration"),.05,120,"motion/duration");
    const auto& tracks=object(motion.at("tracks"));
    std::map<std::string_view,size_t,std::less<>> byId;
    for(size_t i=0;i<nodes.size();++i) byId.emplace(nodes[i].id,i);
    const double sample=std::min(time,duration);
    size_t count=0;
    for(const auto& [id,keys]:tracks.items()) {
        const auto node=byId.find(id);
        if(node==byId.end()) throw Error("Trilha aponta para nó ausente.");
        list(keys,0,128,"motion/tracks");
        if((count+=keys.size())>2048) throw Error("Cena excede limite de 2048 poses.");
        if(keys.empty()) continue;
        Json transforms=Json::array();
        std::vector<double> times;
        for(const auto& key:keys) {
            const auto t=real(key.at("t"),0,duration,"motion/key/time");
            if(!times.empty() && t<=times.back()) throw Error("Tempos de poses fora de ordem.");
            times.push_back(t);
            transforms.push_back({{"id",std::to_string(times.size())},{"local",object(key.at("local"))}});
        }
        const auto poses=scene_graph::parse({{"version",1},{"nodes",transforms}});
        auto& local=nodes[node->second].local;
        const auto it=std::lower_bound(times.begin(),times.end(),sample);
        if(it==times.begin()) local=poses.front().local;
        else if(it==times.end()) local=poses.back().local;
        else {
            const auto index=size_t(it-times.begin());
            const auto& a=poses[index-1].local;
            const auto& b=poses[index].local;
            const auto f=(sample-times[index-1])/(times[index]-times[index-1]);
            const auto mix=[&](double x,double y){return std::lerp(x,y,f);};
            const auto pair=[&](Vec x,Vec y){return Vec{mix(x.x,y.x),mix(x.y,y.y)};};
            local={pair(a.position,b.position),mix(a.rotation_degrees,b.rotation_degrees),pair(a.scale,b.scale)};
        }
    }
    return sample;
}
Json render(const Json& doc,const Path& dest,int time) {
    auto nodes=scene_graph::parse(doc);
    const auto& visual=object(doc.at("visual"));
    const double t=visual.contains("motion")?applyMotion(nodes,visual.at("motion"),time/1000.):time/1000.;
    const auto worlds=scene_graph::resolve(nodes);
    const auto& cv=object(visual.at("camera"));
    const auto w=integer(cv.at("width"),1,4096,"camera/width"), h=integer(cv.at("height"),1,4096,"camera/height");
    if(int64_t(w)*h>8'000'000) throw Error("Câmera excede orçamento de pixels.");
    const Vec origin{real(cv.at("x"),-1e9,1e9,"camera/x")-w/2.,real(cv.at("y"),-1e9,1e9,"camera/y")-h/2.};
    Image target(w,h);
    if(visual.contains("map")) drawMap(target,object(visual.at("map")),origin);
    const Json empty=Json::object();
    const auto& images=visual.contains("sprites")?object(visual.at("sprites")):empty;
    if(images.size()>128) throw Error("Cena excede limite de 128 sprites.");
    const auto known=std::count_if(nodes.begin(),nodes.end(),[&](const auto& n){return images.contains(n.id);});
    if(size_t(known)!=images.size()) throw Error("Sprite aponta para nó ausente.");
    Json layers=Json::array();
    size_t pixels=0,drawn=0;
    for(size_t i=0;i<nodes.size();++i) {
        const auto it=images.find(nodes[i].id);
        if(it==images.end()) continue;
        const auto& obj=object(*it);
        const auto sw=integer(obj.at("frame_width"),1,2048,"frame_width");
        const auto sh=integer(obj.at("frame_height"),1,2048,"frame_height");
        const auto frames=integer(obj.at("frames"),1,120,"frames");
        const auto fps=integer(obj.at("fps"),1,30,"fps");
        const auto pivot=vector2(obj.at("pivot"));
        const auto encoded=string(obj.at("data"),"sprite/data");
        const auto sprite=decodePng(unpackPng(encoded,pixels));
        if(sprite.w/sw*(sprite.h/sh)<frames) throw Error("A folha não comporta os quadros declarados.");
        const int frame=int64_t(t*fps)%frames;
        const bool visible=drawSpriteVisual(target,sprite,sw,sh,frame,pivot,worlds[i],origin,drawn);
        layers.push_back({{"id",nodes[i].id},{"frame",frame},{"intersects_view",visible}});
    }
    Json report={{"schema",1},{"time_ms",time},{"width",w},{"height",h},
                 {"origin",{origin.x,origin.y}},{"sample_seconds",t},{"rendering","native_cpu_rgba_nearest"},
                 {"candidate_pixels",drawn},{"layers",layers}};
    bundle(dest,[&](const Path& temp) {
        rgbaPng(temp/"frame.png",target);
        atomicFile(temp/"render.json",report.dump(2)+"\n");
    });
    return report;
}
}
int sceneVisualMain(int argc,char** argv) {
    constexpr auto usage="Usage: engine scene-visual render SCENE.json --out NEW_DIR [--time-ms 0..86400000]";
    if(argc==3 && std::string_view(argv[2])=="--help") {std::cout<<usage<<'\n';return 0;}
    try {
        if((argc!=6 && argc!=8) || std::string_view(argv[2])!="render" || std::string_view(argv[4])!="--out")
            throw Error(usage);
        int time=0;
        if(argc==8) {
            const std::string_view n=argv[7];
            const auto result=std::from_chars(n.data(),n.data()+n.size(),time);
            if(std::string_view(argv[6])!="--time-ms" || result.ec!=std::errc{} || result.ptr!=n.data()+n.size() || time<0 || time>86400000)
                throw Error(usage);
        }
        const Path path=argv[3];
        if(!std::filesystem::is_regular_file(path)) throw Error("Informe um arquivo de cena.");
        const auto bytes=readBytes(path,8*1024*1024);
        std::cout<<render(Json::parse(bytes),argv[5],time).dump()<<'\n';
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"scene-visual: "<<e.what()<<'\n';
        return 1;
    }
}
}
