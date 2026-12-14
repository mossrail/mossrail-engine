#include "author/asset.hpp"
#include <algorithm>
#include <cmath>
#include <map>
#include <queue>

namespace pixel::author {
namespace {
char ink(const Asset& a,const Json& entry,std::string_view path) {
    auto col=string(entry,path);
    if (col=="." || (col.size()==1 && colorIndex(col[0])>=0 && colorIndex(col[0])<int(a.palette.size()))) return col[0];
    throw Error("color outside asset palette",std::string(path));
}
bool inside(Region r,Point p) { return p.x>=r.x && p.y>=r.y && p.x<r.x+r.w && p.y<r.y+r.h; }
int distance(Pixel a,Pixel b) {
    int r=a.r-b.r,g=a.g-b.g,bl=a.b-b.b,al=a.a-b.a;
    return r*r+g*g+bl*bl+2*al*al;
}
void line(Point a,Point b,const std::function<void(Point)>& plot) {
    int dx=std::abs(b.x-a.x),dy=-std::abs(b.y-a.y);
    int sx=a.x<b.x?1:-1,sy=a.y<b.y?1:-1,err=dx+dy;
    for (;;) {
        plot(a);
        if (a.x==b.x && a.y==b.y) break;
        int twice=2*err;
        if (twice>=dy) { err+=dy; a.x+=sx; }
        if (twice<=dx) { err+=dx; a.y+=sy; }
    }
}
}
Json importAsset(const Path& path,const Path& settings,const Path& out,bool preview) {
    auto source=readPng(path);
    auto spec=readJson(settings);
    only(spec,{"version","id","kind","palette","frames","mapping","provenance","scale"},"");
    integer(required(spec,"version",""),1,1,"/version");
    string(required(spec,"id",""),"/id");
    const auto& colors=required(spec,"palette","");
    list(colors,1,64,"/palette");
    std::vector<Pixel> palette;
    for (const auto& entry:colors) {
        auto c=color(string(entry,"/palette"));
        if (!c.a || std::ranges::find(palette,c)!=palette.end()) throw Error("duplicate or transparent palette entry","/palette");
        palette.push_back(c);
    }
    std::map<Pixel,int> mapping;
    if (spec.contains("mapping")) {
        if (!spec["mapping"].is_object()) throw Error("mapping must be an object","/mapping");
        for (const auto& [key,value]:spec["mapping"].items()) mapping.emplace(color(key),integer(value,0,palette.size()-1,"/mapping"));
    }
    Json frames=spec.value("frames",Json::array({{{"id","idle"},{"rect",{0,0,source.w,source.h}},{"pivot",{0,0}},{"duration",1}}}));
    list(frames,1,128,"/frames");
    Json document{{"version",1},{"id",spec["id"]},{"kind",spec.value("kind",std::string("sprite"))},
                  {"palette",colors},{"layers",Json::array({{{"id","ink"}}})},{"cels",Json::object()},{"frames",Json::array()},
                  {"dependencies",Json::array({{{"name",path.filename().string()},{"sha256",hash(readBytes(path))}}})},
                  {"provenance",spec.value("provenance",Json::object())}};
    int scale=integer(spec.value("scale",Json(1)),1,4,"/scale");
    if (!document["provenance"].is_object()) throw Error("provenance must be an object","/provenance");
    document["provenance"]["logical_scale"]=scale;
    std::map<Pixel,int> missing,remapped;
    int width=0,height=0;
    std::vector<Image> approximations;
    for (auto f:frames) {
        only(f,{"id","rect","pivot","hitbox","duration","view","state","anchors","events","variant"},"/frames");
        auto r=region(required(f,"rect","/frames"),source.w,source.h,"/frames/rect");
        if (r.w%scale || r.h%scale) throw Error("atlas region must align to logical scale","/frames/rect");
        if (!width) {width=r.w/scale;height=r.h/scale;}
        if (r.w/scale!=width || r.h/scale!=height || width>128 || height>128)
            throw Error("atlas frames must share a 1..128 logical canvas","/frames/rect");
        Rows rows(height,std::string(width,'.'));
        Image approximation(width,height);
        for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
            auto p=source.at(r.x+x*scale,r.y+y*scale);
            for (int py=0;py<scale;++py) for (int px=0;px<scale;++px) {
                auto q=source.at(r.x+x*scale+px,r.y+y*scale+py);
                if (!(p.a==0 && q.a==0) && p!=q) throw Error("not a nearest-neighbor pixel block at requested scale","/scale");
            }
            if (!p.a) continue;
            auto exact=std::ranges::find(palette,p);
            int index=0;
            if (exact!=palette.end()) index=exact-palette.begin();
            else if (auto it=mapping.find(p);it!=mapping.end()) { index=it->second; ++remapped[p]; }
            else {
                ++missing[p];
                index=std::ranges::min_element(palette,{},[&](auto c){return distance(p,c);})-palette.begin();
            }
            rows[y][x]=indices[index];
            approximation.at(x,y)=palette[index];
        }
        std::string cellId="import:"+std::to_string(document["frames"].size());
        auto rect=f["rect"];
        f.erase("rect");
        f["source_rect"]=rect;
        f["cels"]={{"ink",cellId}};
        document["cels"][cellId]=rows;
        document["frames"].push_back(std::move(f));
        approximations.push_back(std::move(approximation));
    }
    document["size"]={width,height};
    auto summary=[](const auto& values) {
        Json result=Json::array();
        for (auto [p,count]:values) {
            if (result.size()==1024) break;
            result.push_back({{"rgba",hex(p)},{"pixels",count}});
        }
        return result;
    };
    Json report{{"version",1},{"asset",document["id"]},{"missing",summary(missing)},
                {"unmapped_unique",missing.size()},{"explicitly_remapped",summary(remapped)},
                {"lossless",missing.empty() && remapped.empty()},{"preview",preview},{"output",out.string()}};
    Asset asset(std::move(document));
    if (preview) {
        bundle(out,[&](const Path& root){
            for (size_t f=0;f<approximations.size();++f) rgbaPng(root/("frame-"+std::to_string(f)+".png"),approximations[f]);
            writeText(root/"report.json",report.dump(2)+"\n");
        });
    } else if (!missing.empty()) {
        Error err("unmapped colors; provide an explicit mapping or request a preview","/palette",asset.doc["id"].get<std::string>());
        err.details=report;
        throw err;
    } else {
        report["revision"]=asset.revision();
        atomicFile(out,asset.doc.dump(2)+"\n");
    }
    return report;
}

Json patchAsset(const Asset& base,const Json& patch,const Path& out,bool dryRun) {
    only(patch,{"version","base_revision","operations"},"");
    integer(required(patch,"version",""),1,1,"/version");
    if (required(patch,"base_revision","")!=base.revision()) throw Error("base revision conflict","/base_revision",base.doc["id"].get<std::string>());
    const auto& ops=required(patch,"operations","");
    list(ops,1,256,"/operations");
    Json doc=base.doc, changes=Json::array();
    std::map<std::pair<std::string,std::string>,Rows> variants;
    for (size_t i=0;i<ops.size();++i) {
        const auto& op=ops[i];
        std::string path="/operations/"+std::to_string(i);
        only(op,{"op","frame","layer","region","point","points","from","to","color","map","mask","cel","at","axis","delta","protect","control","alternate","density","match"},path);
        auto name=string(required(op,"op",path),path+"/op");
        auto frame=string(required(op,"frame",path),path+"/frame");
        auto layer=string(required(op,"layer",path),path+"/layer");
        if (base.layer(layer).value("representation",std::string("indexed"))=="rgba")
            throw Error("archived RGBA layer is immutable; select an indexed overlay",path+"/layer");
        auto [entry,created]=variants.try_emplace({frame,layer});
        if (created) entry->second=base.cel(frame,layer);
        auto& rows=entry->second;
        auto selection=region(required(op,"region",path),base.size.x,base.size.y,path+"/region");
        std::optional<Rows> mask;
        if (op.contains("mask")) {
            list(op["mask"],selection.h,selection.h,path+"/mask");
            mask=op["mask"].get<Rows>();
            for (const auto& row:*mask) if (row.size()!=size_t(selection.w) || row.find_first_not_of(".#")!=std::string::npos)
                throw Error("selection mask must use '.' or '#' and match the region",path+"/mask");
        }
        std::vector<Region> protectedAreas;
        if (op.contains("protect")) {
            list(op["protect"],0,64,path+"/protect");
            for (const auto& item:op["protect"])
                protectedAreas.push_back(region(item,base.size.x,base.size.y,path+"/protect"));
        }
        auto selected=[&](Point p){
            return inside(selection,p) && (!mask || (*mask)[p.y-selection.y][p.x-selection.x]=='#') &&
                   std::ranges::none_of(protectedAreas,[&](auto r){return inside(r,p);});
        };
        auto apply=[&](Point p,char color){
            if (selected(p)) rows[p.y][p.x]=color;
        };
        auto each=[&](auto body){
            for (int y=selection.y;y<selection.y+selection.h;++y)
                for (int x=selection.x;x<selection.x+selection.w;++x) if (selected({x,y})) body(x,y);
        };
        auto coord=[&](std::string_view key){return point(required(op,key,path),path+"/"+std::string(key));};
        if (name=="pencil" || name=="line" || name=="fill" || name=="polygon") {
            char paint=ink(base,required(op,"color",path),path+"/color");
            if (name=="pencil") apply(coord("point"),paint);
            else if (name=="line") line(coord("from"),coord("to"),[&](Point p){apply(p,paint);});
            else if (name=="fill") {
                auto start=coord("point");
                if (!selected(start)) throw Error("fill origin outside selection",path+"/point");
                const char previous=rows[start.y][start.x];
                if (previous==paint) continue;
                std::queue<Point> pending;
                auto enqueue=[&](Point p){
                    if (selected(p) && rows[p.y][p.x]==previous) {apply(p,paint); pending.push(p);}
                };
                enqueue(start);
                while (!pending.empty()) {
                    auto p=pending.front(); pending.pop();
                    enqueue({p.x+1,p.y});enqueue({p.x-1,p.y});enqueue({p.x,p.y+1});enqueue({p.x,p.y-1});
                }
            } else {
                const auto& source=required(op,"points",path);
                list(source,3,64,path+"/points");
                std::vector<Point> vertices;
                for (const auto& p:source) vertices.push_back(point(p,path+"/points"));
                each([&](int x,int y){
                    bool within=false;
                    Point previous=vertices.back();
                    for (auto p:vertices) {
                        if ((p.y>y+.5)!=(previous.y>y+.5) &&
                            x+.5<(double(previous.x-p.x)*(y+.5-p.y)/(previous.y-p.y)+p.x)) within=!within;
                        previous=p;
                    }
                    if (within) apply({x,y},paint);
                });
                for (size_t v=0;v<vertices.size();++v) line(vertices[v],vertices[(v+1)%vertices.size()],[&](Point p){apply(p,paint);});
            }
        } else if (name=="replace" || name=="dither" || name=="curve" || name=="edge") {
            char paint=ink(base,required(op,"color",path),path+"/color");
            if (name=="replace") {
                const char target=ink(base,required(op,"match",path),path+"/match");
                each([&](int x,int y){if(rows[y][x]==target) apply({x,y},paint);});
            } else if (name=="curve") {
                const auto a=coord("from"),b=coord("control"),c=coord("to");
                const int length=std::max(1,std::abs(b.x-a.x)+std::abs(b.y-a.y)+std::abs(c.x-b.x)+std::abs(c.y-b.y));
                Point prev=a;
                for(int step=1;step<=length;++step) {
                    const double t=double(step)/length,u=1-t;
                    Point at{int(std::lround(u*u*a.x+2*u*t*b.x+t*t*c.x)),int(std::lround(u*u*a.y+2*u*t*b.y+t*t*c.y))};
                    line(prev,at,[&](Point pos){apply(pos,paint);}); prev=at;
                }
            } else if(name=="dither") {
                const char alternate=ink(base,required(op,"alternate",path),path+"/alternate");
                const int density=integer(required(op,"density",path),0,16,path+"/density");
                constexpr int bayer[4][4]={{0,8,2,10},{12,4,14,6},{3,11,1,9},{15,7,13,5}};
                each([&](int x,int y){apply({x,y},bayer[y%4][x%4]<density?paint:alternate);});
            } else {
                const char target=ink(base,required(op,"match",path),path+"/match");
                const char neighbor=ink(base,required(op,"alternate",path),path+"/alternate");
                const auto before=rows;
                each([&](int x,int y){
                    if(before[y][x]!=target) return;
                    for(auto offset:{Point{0,1},Point{0,-1},Point{1,0},Point{-1,0}}) {
                        auto xx=x+offset.x,yy=y+offset.y;
                        if(xx>=0&&yy>=0&&xx<base.size.x&&yy<base.size.y&&before[yy][xx]==neighbor) {apply({x,y},paint);break;}
                    }
                });
            }
        } else if (name=="clear") {
            each([&](int x,int y){apply({x,y},'.');});
        } else if (name=="ramp") {
            const auto& swaps=required(op,"map",path);
            if (!swaps.is_object()) throw Error("ramp must be an index mapping",path+"/map");
            std::map<char,char> colors;
            for (const auto& [src,dest]:swaps.items()) colors.emplace(ink(base,Json(src),path),ink(base,dest,path));
            each([&](int x,int y){if (auto it=colors.find(rows[y][x]);it!=colors.end()) apply({x,y},it->second);});
        } else if (name=="flip" || name=="translate" || name=="rotate90") {
            auto old=rows;
            Point delta{};
            auto axis=op.value("axis",std::string("x"));
            if (name=="translate") delta=coord("delta");
            else if (name=="rotate90" && selection.w!=selection.h) throw Error("rotation needs a square region",path+"/region");
            else if (name=="flip" && axis!="x" && axis!="y" && axis!="xy") throw Error("expected x, y or xy",path+"/axis");
            each([&](int x,int y){
                Point src{x-delta.x,y-delta.y};
                if (name=="rotate90") src={selection.x+y-selection.y,selection.y+selection.w-1-x+selection.x};
                if (name=="flip" && axis.find('x')!=std::string::npos) src.x=2*selection.x+selection.w-1-x;
                if (name=="flip" && axis.find('y')!=std::string::npos) src.y=2*selection.y+selection.h-1-y;
                apply({x,y},selected(src)?old[src.y][src.x]:'.');
            });
        } else if (name=="compose") {
            auto id=string(required(op,"cel",path),path+"/cel");
            if (!doc["cels"].contains(id)) throw Error("unknown cel",path+"/cel");
            auto source=doc["cels"][id].get<Rows>();
            auto at=coord("at");
            each([&](int x,int y){
                int sx=x-at.x,sy=y-at.y;
                if (sx>=0 && sy>=0 && sx<base.size.x && sy<base.size.y && source[sy][sx]!='.')
                    apply({x,y},source[sy][sx]);
            });
        } else throw Error("unknown editing operation",path+"/op");
    }
    for (const auto& [target,pixels]:variants) {
        const auto& [frame,layer]=target;
        auto before=base.cel(frame,layer);
        int different=0;
        for (int y=0;y<base.size.y;++y) for (int x=0;x<base.size.x;++x) different+=before[y][x]!=pixels[y][x];
        if (!different) continue;
        auto cellId="sha256:"+hash(Json(pixels).dump());
        doc["cels"][cellId]=pixels;
        for (auto& f:doc["frames"]) if (f["id"]==frame) f["cels"][layer]=cellId;
        changes.push_back({{"frame",frame},{"layer",layer},{"changed_pixels",different},{"cel",cellId}});
    }
    if (!changes.empty()) {
        if (!doc.contains("history")) doc["history"]=Json::array();
        doc["history"].push_back({{"base_revision",base.revision()},{"operations_sha256",hash(ops.dump())},{"changes",changes}});
    }
    Asset variant(std::move(doc));
    if (!dryRun) {
        if (out.empty()) throw Error("patch needs a variant path");
        atomicFile(out,variant.doc.dump(2)+"\n");
    }
    return {{"version",1},{"id",base.doc["id"]},{"base_revision",base.revision()},{"revision",variant.revision()},
            {"changes",changes},{"dry_run",dryRun},{"output",dryRun?Json(nullptr):Json(out.string())}};
}
}
