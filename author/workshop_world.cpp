#include "author/asset.hpp"
#include "author/rig.hpp"
#include "author/workshop_driver.hpp"
#include "audio/audio.hpp"
#include "physics/physics.hpp"
#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <unordered_map>

namespace pixel::author {
Json renderMaquette(const Path&,const Path&);
Json projectND(const Path&,const Path&);
void runSpace(const Path&,const Path&);
namespace {
struct Shape {
    std::string id,kind,step;
    int floor;
    Region rect;
    Pixel ink;
    std::vector<uint8_t> mask;
    bool pixel(int x,int y) const {
        return x>=rect.x&&y>=rect.y&&x<rect.x+rect.w&&y<rect.y+rect.h&&
               (mask.empty()||mask[size_t(y-rect.y)*rect.w+x-rect.x]);
    }
};
struct Link { std::string id; int from,to; Region rect; };
struct Affordance {std::string id, event; Point at; int level, reach;};
struct Art {
    std::vector<Image> frames; Point at; int floor; bool front; int period{1},phase{};
    const Image& sample(int clock) const {return frames.at((clock+phase)/period%frames.size());}
};
constexpr std::array<std::string_view,8> dirs={"s","sw","w","nw","n","ne","e","se"};
constexpr std::array<Point,8> deltas={{{0,1},{-1,1},{-1,0},{-1,-1},{0,-1},{1,-1},{1,0},{1,1}}};
struct PoseArt { std::string id; Image image; Json contacts; int duration; };
Box box(Region r) {return {double(r.x),double(r.y),double(r.w),double(r.h)};}
bool covers(Region r,Point p) { return p.x>=r.x && p.y>=r.y && p.x<r.x+r.w && p.y<r.y+r.h; }
Json xy(Point p) {return {p.x,p.y};}
Json rect(Region r) {return {r.x,r.y,r.w,r.h};}
using Ring=std::vector<Point>;
int64_t orient(Point a,Point b,Point c) {
    return int64_t(b.x-a.x)*(c.y-a.y)-int64_t(b.y-a.y)*(c.x-a.x);
}
bool intersects(Point a,Point b,Point c,Point d) {
    auto spanning=[](int a,int b,int c,int d){return std::min(a,b)<=std::max(c,d)&&std::min(c,d)<=std::max(a,b);};
    if(!spanning(a.x,b.x,c.x,d.x)||!spanning(a.y,b.y,c.y,d.y)) return false;
    auto opp=[](int64_t x,int64_t y){return x==0||y==0||(x<0)!=(y<0);};
    return opp(orient(a,b,c),orient(a,b,d))&&opp(orient(c,d,a),orient(c,d,b));
}
bool within(const Ring& ring,double x,double y) {
    bool result=false;
    for(size_t i=0,j=ring.size()-1;i<ring.size();j=i++) {
        auto a=ring[i],b=ring[j];
        if((a.y>y)!=(b.y>y)&&x<(b.x-a.x)*(y-a.y)/(b.y-a.y)+a.x) result=!result;
    }
    return result;
}
Ring polygon(const Json& input,int w,int h,std::string ptr) {
    list(input,3,64,ptr);
    Ring ring;
    std::set<std::pair<int,int>> used;
    for(const auto& item:input) {
        auto p=point(item,ptr);
        if(p.x<0||p.x>w||p.y<0||p.y>h||!used.emplace(p.x,p.y).second) throw Error("polygon vertex out of bounds or repeated",ptr);
        ring.push_back(p);
    }
    int64_t area=0;
    for(size_t i=0;i<ring.size();++i) {
        auto j=(i+1)%ring.size();
        area+=orient({},ring[i],ring[j]);
        for(size_t k=i+2;k<ring.size();++k) {
            auto l=(k+1)%ring.size();
            if(i!=l&&intersects(ring[i],ring[j],ring[k],ring[l])) throw Error("polygon self-intersects",ptr);
        }
    }
    if(!area) throw Error("polygon has zero area",ptr);
    return ring;
}
bool ringsIntersect(const Ring& a,const Ring& b) {
    for(size_t i=0;i<a.size();++i) for(size_t j=0;j<b.size();++j)
        if(intersects(a[i],a[(i+1)%a.size()],b[j],b[(j+1)%b.size()])) return true;
    return false;
}
void shapeMask(Shape& shape,const Json& s,int w,int h,int64_t& budget) {
    if(s.contains("rect")==s.contains("polygon")) throw Error("provide exactly one of rect or polygon","/volumes",shape.id);
    if(s.contains("rect")) {
        if(s.contains("holes")) throw Error("holes need a polygon outer ring","/volumes/holes",shape.id);
        shape.rect=region(s.at("rect"),w,h,"/volumes/rect");
        return;
    }
    const auto ring=polygon(s.at("polygon"),w,h,"/volumes/polygon");
    std::vector<Ring> holes;
    if(s.contains("holes")) {
        list(s.at("holes"),0,8,"/volumes/holes");
        for(const auto& item:s.at("holes")) {
            auto hole=polygon(item,w,h,"/volumes/holes");
            if(ringsIntersect(ring,hole)||!within(ring,hole[0].x,hole[0].y)) throw Error("hole must be strictly inside outline","/volumes/holes",shape.id);
            for(const auto& h:holes) if(ringsIntersect(h,hole)||within(h,hole[0].x,hole[0].y)||within(hole,h[0].x,h[0].y))
                throw Error("holes may not overlap","/volumes/holes",shape.id);
            holes.push_back(std::move(hole));
        }
    }
    int l=w,r=0,t=h,b=0;
    for(auto p:ring) {l=std::min(l,p.x); r=std::max(r,p.x); t=std::min(t,p.y); b=std::max(b,p.y);}
    shape.rect={l,t,r-l,b-t};
    budget+=int64_t(r-l)*(b-t);
    if(budget>2'000'000) throw Error("polygon raster budget exceeded","/volumes/polygon",shape.id);
    shape.mask.reserve(size_t(r-l)*(b-t));
    bool hasInk=false;
    for(int y=t;y<b;++y) for(int x=l;x<r;++x) {
        bool selected=within(ring,x+.5,y+.5)&&std::ranges::none_of(holes,[&](const Ring& h){return within(h,x+.5,y+.5);});
        shape.mask.push_back(selected);hasInk|=selected;
    }
    if(!hasInk) throw Error("polygon covers no native pixels","/volumes/polygon",shape.id);
}
bool dialogueControl(std::string_view action) {
    return action=="dialogue_next"||action=="dialogue_skip"||
        (action.size()==8&&action.starts_with("choice_")&&action.back()>='1'&&action.back()<='4');
}
struct World {
    int w,h,floor,face=0,clock=0,worldClock=0;
    std::string id;
    bool interactHeld{};
    Point at,pivot;
    Region feet;
    std::vector<Shape> shapes;
    std::vector<Link> links;
    std::vector<Art> art;
    std::vector<Affordance> interactions;
    std::array<std::vector<PoseArt>,8> poses;
    std::unique_ptr<Rig> rig;
    Palette rigPalette;
    Point rigOrigin{};
    std::array<std::string,8> rigClips,rigIdle;
    std::map<int,std::vector<const Shape*>> solids;
    std::map<int,std::vector<std::vector<const Shape*>>> terrain;
    std::string revision;
    World(const Path& path) {
        const auto d=readJson(path);
        only(d,{"version","id","size","volumes","links","decals","player","interactions","tile_layers"},"");
        integer(d.at("version"),1,1,"/version");
        id=string(d.at("id"),"/id");
        auto size=point(d.at("size"),"/size"); w=size.x; h=size.y;
        if(w<8||h<8||w>512||h>512) throw Error("world dimensions must be 8..512 native pixels","/size");
        auto level=[&](const Json& j){return integer(j,-4,4,"/level");};
        auto resolve=[&](const Json& j){return dependencyPath(path.parent_path(),string(j,"/asset"));};
        std::set<std::string> ids;
        auto validId=[&](const Json& j) {
            auto key=string(j,"/id");
            if(!ids.insert(key).second) throw Error("duplicate world id","/id",key);
            return key;
        };
        const auto& volumes=d.at("volumes"); list(volumes,1,128,"/volumes");
        int64_t maskBudget=0;
        for(const auto& s:volumes) {
            only(s,{"id","level","kind","rect","polygon","holes","color","step"},"/volumes");
            Shape x{validId(s.at("id")),string(s.at("kind"),"/kind"),s.contains("step")?string(s.at("step"),"/volumes/step"):std::string{},
                    level(s.at("level")),{},color(string(s.at("color"),"/color")),{}};
            if(!x.step.empty()&&x.kind!="floor") throw Error("step sound key only belongs to walkable floors","/volumes/step",x.id);
            shapeMask(x,s,w,h,maskBudget);
            if(x.kind!="floor"&&x.kind!="water"&&x.kind!="solid"&&x.kind!="occluder"&&x.kind!="decor")
                throw Error("expected floor, water, solid, occluder or decor","/kind",x.id);
            shapes.push_back(std::move(x));
        }
        for(const auto& s:shapes) {
            if(s.kind=="solid") solids[s.floor].push_back(&s);
            if(s.kind!="floor"&&s.kind!="water") continue;
            auto& grid=terrain[s.floor];
            if(grid.empty()) grid.resize(h,std::vector<const Shape*>(w));
            for(int y=s.rect.y;y<s.rect.y+s.rect.h;++y) for(int x=s.rect.x;x<s.rect.x+s.rect.w;++x) if(s.pixel(x,y)) grid[y][x]=&s;
        }
        if(d.contains("links")) {
            list(d.at("links"),0,64,"/links");
            for(const auto& l:d.at("links")) {
                only(l,{"id","from","to","rect"},"/links");
                Link x{validId(l.at("id")),level(l.at("from")),level(l.at("to")),region(l.at("rect"),w,h,"/rect")};
                if(x.from==x.to || !terrain.contains(x.from) || !terrain.contains(x.to))
                    throw Error("link must join distinct existing levels","/links",x.id);
                for(const auto& y:links) if(y.from==x.from&&overlaps(box(y.rect),box(x.rect)))
                    throw Error("ambiguous overlapping outgoing link","/links",x.id);
                links.push_back(std::move(x));
            }
        }
        Json versions=Json::array();
        int64_t rasterBudget=0;
        if(d.contains("tile_layers")) {
            const auto& layers=d.at("tile_layers");
            list(layers,1,16,"/tile_layers");
            for(const auto& layer:layers) {
                only(layer,{"id","atlas","tile","at","level","tiles","rows","front","period","phase"},"/tile_layers");
                auto id=validId(layer.at("id"));
                auto source=resolve(layer.at("atlas"));
                auto bytes=readBytes(source);
                auto atlas=decodePng(bytes);
                versions.push_back(hash(bytes));
                auto ts=point(layer.at("tile"),"/tile_layers/tile");
                if(ts.x<1||ts.y<1||ts.x>128||ts.y>128) throw Error("invalid tile size","/tile_layers/tile",id);
                auto origin=point(layer.at("at"),"/tile_layers/at");
                auto z=level(layer.at("level"));
                const auto& tiles=layer.at("tiles");
                if(!tiles.is_object()||tiles.empty()||tiles.size()>94) throw Error("expected 1..94 tile symbols","/tile_layers/tiles",id);
                std::map<char,std::vector<Image>> palette;
                size_t cycle=1;
                for(const auto& [key,value]:tiles.items()) {
                    if(key.size()!=1||key[0]<33||key[0]>126||key==".")
                        throw Error("tile key must be one ASCII symbol other than '.'","/tile_layers/tiles",id);
                    Json positions;
                    if(value.is_object()) {
                        only(value,{"frames"},"/tile_layers/tiles/"+key);
                        positions=value.at("frames");list(positions,2,8,"/tile_layers/tiles/"+key+"/frames");
                    } else positions=Json::array({value});
                    if(positions.size()>1) {
                        if(cycle>1&&cycle!=positions.size()) throw Error("all animations in a tile layer must have the same length","/tile_layers/tiles",id);
                        cycle=positions.size();
                    }
                    for(const auto& position:positions) {
                        auto q=point(position,"/tile_layers/tiles/"+key);
                        palette[key[0]].push_back(crop(atlas,q.x,q.y,ts.x,ts.y));
                    }
                }
                const auto& rows=layer.at("rows");
                list(rows,1,128,"/tile_layers/rows");
                size_t cols=0;
                for(const auto& line:rows) {
                    auto row=string(line,"/tile_layers/rows");
                    if(!cols) cols=row.size();
                    if(row.size()!=cols||cols>128) throw Error("raster rows must have one width, at most 128 cells","/tile_layers/rows",id);
                }
                const int pw=int(cols)*ts.x,ph=int(rows.size())*ts.y;
                rasterBudget+=int64_t(pw)*ph*cycle;
                if(rasterBudget>4'000'000||pw>2048||ph>2048) throw Error("tile layer exceeds raster budget","/tile_layers",id);
                std::vector<Image> assembled;
                for(size_t k=0;k<cycle;++k) assembled.emplace_back(pw,ph);
                for(size_t y=0;y<rows.size();++y) {
                    auto row=rows[y].get<std::string>();
                    for(size_t x=0;x<cols;++x) {
                        if(row[x]=='.') continue;
                        if(!palette.contains(row[x])) throw Error("undefined tile symbol","/tile_layers/rows/"+std::to_string(y)+"/"+std::to_string(x),id);
                        const auto& tiles=palette.at(row[x]);
                        for(size_t k=0;k<cycle;++k) blit(assembled[k],tiles[k%tiles.size()],int(x)*ts.x,int(y)*ts.y);
                    }
                }
                art.push_back({std::move(assembled),origin,z,layer.value("front",false),
                    integer(layer.value("period",Json(1)),1,600,"/tile_layers/period"),
                    integer(layer.value("phase",Json(0)),0,3600,"/tile_layers/phase")});
            }
        }
        if(d.contains("decals")) {
            list(d.at("decals"),0,128,"/decals");
            for(const auto& a:d.at("decals")) {
                only(a,{"id","asset","frame","frames","at","level","front","period","phase"},"/decals");
                validId(a.at("id"));
                auto doc=loadAsset(resolve(a.at("asset")));
                if(a.contains("frame")==a.contains("frames")) throw Error("provide frame or frames, not both","/decals");
                auto sequence=a.contains("frames")?a.at("frames"):Json::array({a.at("frame")});
                list(sequence,1,16,"/decals/frames");
                versions.push_back(doc.revision());
                rasterBudget+=int64_t(doc.size.x)*doc.size.y*sequence.size();
                if(rasterBudget>4'000'000) throw Error("workshop raster budget exceeded","/decals");
                std::vector<Image> frames;
                for(const auto& frame:sequence) frames.push_back(doc.composite(string(frame,"/decals/frames")));
                art.push_back({std::move(frames),point(a.at("at"),"/at"),level(a.at("level")),a.value("front",false),
                    integer(a.value("period",Json(1)),1,600,"/decals/period"),
                    integer(a.value("phase",Json(0)),0,3600,"/decals/phase")});
            }
        }
        if(d.contains("interactions")) {
            list(d.at("interactions"),0,64,"/interactions");
            for(const auto& i:d.at("interactions")) {
                only(i,{"id","event","at","level","reach"},"/interactions");
                Affordance item{validId(i.at("id")),string(i.at("event"),"/interactions/event"),
                    point(i.at("at"),"/interactions/at"),level(i.at("level")),integer(i.at("reach"),1,32,"/interactions/reach")};
                if(item.at.x<0||item.at.x>=w||item.at.y<0||item.at.y>=h||!terrain.contains(item.level))
                    throw Error("interaction target outside world","/interactions",item.id);
                interactions.push_back(std::move(item));
            }
        }
        const auto& pl=d.at("player");
        only(pl,{"at","level","asset","body","takes","anchors","rig"},"/player");
        at=point(pl.at("at"),"/player/at"); floor=level(pl.at("level"));
        auto doc=loadAsset(resolve(pl.at("asset")));
        versions.push_back(doc.revision());
        pivot=point(doc.doc.at("frames").at(0).at("pivot"),"/player/asset/pivot");
        auto b=pl.at("body");
        list(b,4,4,"/player/body");
        feet={integer(b[0],-16,0,"/player/body"),integer(b[1],-16,0,"/player/body"),integer(b[2],1,32,"/player/body"),integer(b[3],1,32,"/player/body")};
        if(pl.contains("rig")) {
            const auto& bundle=pl.at("rig");
            only(bundle,{"asset","palette","origin","clips","idle"},"/player/rig");
            if(w>pixel::width||h>pixel::height) throw Error("rig view exceeds 320x180; split the scene","/player/rig");
            rig=std::make_unique<Rig>(resolve(bundle.at("asset")));
            versions.push_back(rig->dependencies());
            const auto& colors=bundle.at("palette");
            list(colors,1,64,"/player/rig/palette");
            for(const auto& c:colors) {
                auto ink=color(string(c,"/player/rig/palette"));
                Rgb rgb{ink.r,ink.g,ink.b};
                if(ink.a!=255||std::ranges::find(rigPalette.colors,rgb)!=rigPalette.colors.end())
                    throw Error("rig palette requires distinct opaque colors","/player/rig/palette");
                rigPalette.colors.push_back(rgb);
            }
            rigPalette.build();
            if(bundle.contains("origin")) rigOrigin=point(bundle.at("origin"),"/player/rig/origin");
            auto setClips=[&](std::string key,auto& target) {
                if(!bundle.contains(key)) return;
                const auto& authored=bundle.at(key);
                if(!authored.is_object()) throw Error("expected clips by direction","/player/rig/"+key);
                for(const auto& [d,name]:authored.items()) {
                    auto pos=std::ranges::find(dirs,d);
                    if(pos==dirs.end()) throw Error("unknown clip direction","/player/rig/"+key,d);
                    auto clip=string(name,"/player/rig/"+key);
                    rig->clip(clip);
                    target[size_t(pos-dirs.begin())]=clip;
                }
            };
            setClips("clips",rigClips);
            setClips("idle",rigIdle);
        }
        auto takes=pl.at("takes");
        auto anchors=pl.value("anchors",Json::object());
        if(!takes.is_object() || takes.size()!=dirs.size() || !anchors.is_object()) throw Error("provide a take for each of the eight directions and an anchor object","/player");
        std::set<std::string> used;
        for(size_t i=0;i<dirs.size();++i) {
            const auto& take=takes.at(std::string(dirs[i])); list(take,1,12,"/player/takes");
            for(const auto& f:take) {
                auto frame=string(f,"/player/takes"); used.insert(frame);
                const auto& entry=doc.frame(frame);
                const auto framePivot=point(entry.at("pivot"),"/player/asset/pivot");
                if(framePivot.x!=pivot.x||framePivot.y!=pivot.y) throw Error("direction changes must preserve the sprite pivot","/player/takes",frame);
                Json marks=anchors.value(frame,entry.value("anchors",Json::object()));
                if(!marks.is_object()||marks.size()>16) throw Error("invalid named anchors","/player/anchors",frame);
                rasterBudget+=int64_t(doc.size.x)*doc.size.y;
                if(rasterBudget>4'000'000) throw Error("workshop raster budget exceeded","/player/takes");
                auto image=doc.composite(frame);
                for(const auto& [key,v]:marks.items()) {
                    auto pos=point(v,"/player/anchors");
                    if(pos.x<0||pos.y<0||pos.x>=image.w||pos.y>=image.h||!image.at(pos.x,pos.y).a)
                        throw Error("anchor must land on an opaque sprite pixel","/player/anchors",key);
                }
                poses[i].push_back({frame,std::move(image),marks,entry.value("duration",1)});
            }
        }
        for(const auto& [name,value]:anchors.items())
            if(!used.contains(name)) throw Error("anchors target an unused pose","/player/anchors",name);
        for(const auto& sh:shapes) if(!terrain.contains(sh.floor)) throw Error("volume uses a level without terrain","/volumes",sh.id);
        for(const auto& a:art) if(!terrain.contains(a.floor)) throw Error("decal uses a level without terrain","/decals");
        if(auto hit=check(at,floor);!hit.empty()) throw Error("spawn cannot fit: "+hit,"/player/at",id);
        revision=hash(d.dump()+versions.dump());
    }
    Region body(Point pos) const { return {pos.x+feet.x,pos.y+feet.y,feet.w,feet.h}; }
    std::string check(Point p,int z) const {
        auto r=body(p);
        if(r.x<0||r.y<0||r.x+r.w>w||r.y+r.h>h) return "$edge";
        if(auto by=solids.find(z);by!=solids.end()) for(auto s:by->second) if(overlaps(box(r),box(s->rect))) {
            if(s->mask.empty()) return s->id;
            for(int y=r.y;y<r.y+r.h;++y) for(int x=r.x;x<r.x+r.w;++x) if(s->pixel(x,y)) return s->id;
        }
        auto by=terrain.find(z);
        if(by==terrain.end()) return "$no-floor";
        for(int y=r.y;y<r.y+r.h;++y) for(int x=r.x;x<r.x+r.w;++x) {
            const auto* s=by->second[y][x];
            if(!s) return "$no-floor";
            if(s->kind=="water") return s->id;
        }
        return {};
    }
    const PoseArt& pose() const {
        const auto& frames=poses[face];
        if(frames.size()==1 || clock==0) return frames.front();
        int duration=0;
        for(const auto& f:frames) duration+=std::max(1,f.duration);
        int n=(clock-1)%duration;
        for(const auto& f:frames) {
            n-=std::max(1,f.duration);
            if(n<0) return f;
        }
        return frames.front();
    }
    const std::string& activeRig() const {return (clock?rigClips:rigIdle)[face];}
    RigPose drivenPose() const {
        return rig->pose(activeRig(),std::max(0,clock-1),{double(at.x+rigOrigin.x),double(at.y+rigOrigin.y)});
    }
    void drawActor(Image& dest,bool debug=false) const {
        if(activeRig().empty()) {
            if(!debug) compositeOver(dest,pose().image,at.x-pivot.x,at.y-pivot.y);
            return;
        }
        Canvas temp(255);
        rig->draw(temp,rigPalette,drivenPose(),{0,0},debug);
        for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
            auto index=temp.pixels[y*pixel::width+x];
            if(index!=255) {
                auto c=rigPalette.colors.at(index);
                dest.at(x,y)={c.r,c.g,c.b,255};
            }
        }
    }
    static void paint(Image& img,Region r,Pixel c) {
        for(int y=r.y;y<r.y+r.h;++y) for(int x=r.x;x<r.x+r.w;++x) img.at(x,y)=sourceOver(c,img.at(x,y));
    }
    static void shapePaint(Image& img,const Shape& shape,Pixel c) {
        if(shape.mask.empty()) {paint(img,shape.rect,c); return;}
        const auto r=shape.rect;
        for(int y=r.y;y<r.y+r.h;++y) for(int x=r.x;x<r.x+r.w;++x)
            if(shape.pixel(x,y)) img.at(x,y)=sourceOver(c,img.at(x,y));
    }
    Image render(bool debug=false) const {
        Image img(w,h);
        paint(img,{0,0,w,h},color("#171D23"));
        for(const auto& [level,grid]:terrain) {
            (void)grid;
            for(int pass=0;pass<2;++pass) for(const auto& it:shapes) if(it.floor==level && it.kind!="occluder" && ((it.kind=="floor"||it.kind=="water")==(pass==0))) {
                if(debug && it.kind=="decor") continue;
                auto c=it.ink;
                if(debug) c=level!=floor?color("#35444C"):it.kind=="solid"?color("#A24058"):it.kind=="water"?color("#205B8E"):color("#408062");
                shapePaint(img,it,c);
            }
            if(!debug) for(const auto& a:art) if(a.floor==level&&!a.front) compositeOver(img,a.sample(worldClock),a.at.x,a.at.y);
            if(level==floor) drawActor(img,debug);
            if(!debug) for(const auto& a:art) if(a.floor==level&&a.front) compositeOver(img,a.sample(worldClock),a.at.x,a.at.y);
            for(const auto& it:shapes) if(it.floor==level&&it.kind=="occluder")
                shapePaint(img,it,debug?color("#FAE19455"):it.ink);
        }
        if(debug) {
            for(const auto& l:links) if(l.from==floor) paint(img,l.rect,color("#B58AF078"));
            paint(img,body(at),color("#FFFF83"));
        }
        return img;
    }
    Json interactionsAt(Point p,bool activate) const {
        const Affordance* best=nullptr;
        int dist=65;
        for(const auto& item:interactions) {
            if(item.level!=floor) continue;
            auto d=std::abs(item.at.x-p.x)+std::abs(item.at.y-p.y);
            if(d>item.reach||d>dist||(d==dist&&best&&item.id>=best->id)) continue;
            bool clear=true;
            // A prop's own endpoint can be solid; intermediate blockers still occlude use.
            const auto level=solids.find(floor);
            if(level!=solids.end()) {
                int n=std::max(std::abs(item.at.x-p.x),std::abs(item.at.y-p.y));
                for(int i=1;i<n&&clear;++i) {
                    Point q{p.x+(item.at.x-p.x)*i/n,p.y+(item.at.y-p.y)*i/n};
                    for(auto sh:level->second) if(sh->pixel(q.x,q.y)) {
                        clear=false; break;
                    }
                }
            }
            if(clear) {dist=d;best=&item;}
        }
        if(!best) return nullptr;
        return {{"id",best->id},{"target",xy(best->at)},{"distance",dist},
                {"event",activate?Json(best->event):Json(nullptr)}};
    }
    struct Move {Point at; int level; std::string blocked,link;};
    Move move(Point from,int z,int direction) const {
        auto d=deltas.at(direction);
        Point next{from.x+d.x,from.y+d.y};
        std::string hit;
        if(d.x&&d.y) {
            hit=check({from.x+d.x,from.y},z);
            if(hit.empty()) hit=check({from.x,from.y+d.y},z);
        }
        if(hit.empty()) hit=check(next,z);
        if(!hit.empty()) return {from,z,std::move(hit),{}};
        for(const auto& l:links) if(l.from==z&&!covers(l.rect,from)&&covers(l.rect,next)) {
            if(auto stop=check(next,l.to);!stop.empty()) return {from,z,l.id+":"+stop,{}};
            return {next,l.to,{},l.id};
        }
        return {next,z,{},{}};
    }
    Json step(std::string input,int tick) {
        worldClock=tick;
        auto prev=at;
        int prevFloor=floor;
        std::string obstruction,usedLink;
        auto r=std::ranges::find(dirs,input);
        if(input!="idle"&&input!="interact"&&!dialogueControl(input)&&r==dirs.end()) throw Error("unknown movement input","/steps/move",input,tick);
        if(r!=dirs.end()) {
            int newFace=int(r-dirs.begin());
            if(face!=newFace) clock=0;
            face=newFace;
            auto next=move(at,floor,face);
            at=next.at;floor=next.level;
            obstruction=std::move(next.blocked);usedLink=std::move(next.link);
        }
        bool moved=prev.x!=at.x||prev.y!=at.y;
        clock=moved?clock+1:0;
        const auto& p=pose();
        Json marks=Json::object();
        for(const auto& [k,v]:p.contacts.items()) {
            auto m=point(v,"/anchors");
            marks[k]=xy({at.x-pivot.x+m.x,at.y-pivot.y+m.y});
        }
        Json rigReport=nullptr;
        if(!activeRig().empty()) {
            rigReport=rig->report(drivenPose());
            rigReport["clip"]=activeRig();
            marks=rigReport.at("anchors");
        }
        Json conceal=Json::array();
        Box drawn{double(at.x-pivot.x),double(at.y-pivot.y),double(p.image.w),double(p.image.h)};
        for(const auto& s:shapes) if(activeRig().empty()&&s.kind=="occluder"&&s.floor>=floor&&overlaps(drawn,box(s.rect))) conceal.push_back(s.id);
        const Shape* ground=nullptr;
        if(auto g=terrain.find(floor);g!=terrain.end()&&at.x>=0&&at.y>=0&&at.x<w&&at.y<h)
            ground=g->second[at.y][at.x];
        const bool tapped=input=="interact"&&!interactHeld;
        interactHeld=input=="interact";
        return {{"tick",tick},{"input",input},{"at",xy(at)},{"ground",ground?Json(ground->id):Json(nullptr)},
            {"step_key",ground&&!ground->step.empty()?ground->step:"step"},{"level",floor},{"previous_level",prevFloor},
            {"delta",xy({at.x-prev.x,at.y-prev.y})},{"hit",obstruction.empty()?Json(nullptr):Json(obstruction)},
            {"link",usedLink.empty()?Json(nullptr):Json(usedLink)},{"body",rect(body(at))},{"pose",activeRig().empty()?p.id:"rig:"+activeRig()},
            {"rig",rigReport},{"direction",dirs[face]},{"interaction",interactionsAt(at,tapped)},{"anchors",marks},{"occlusion_candidates",conceal}};
    }
};

Json route(const Path& worldPath,const Path& queryPath,const Path& out) {
    World world(worldPath);
    const auto q=readJson(queryPath);
    only(q,{"target","level","budget","diagonal"},"/path");
    auto destination=point(q.at("target"),"/path/target");
    int targetLevel=integer(q.at("level"),-4,4,"/path/level");
    const bool diagonal=q.value("diagonal",true);
    const int budget=integer(q.value("budget",Json(30000)),1,120000,"/path/budget");
    auto blocked=world.check(destination,targetLevel);
    const auto key=[&](Point p,int z){return ((z+4)*world.h+p.y)*world.w+p.x;};
    struct Node {Point at;int level,parent,via;};
    std::vector<Node> queue{{world.at,world.floor,-1,-1}};
    std::unordered_map<int,int> visited{{key(world.at,world.floor),0}};
    bool exhausted=false;
    int goal=-1;
    if(blocked.empty()) {
        for(size_t i=0;i<queue.size();++i) {
            auto node=queue[i];
            if(node.at.x==destination.x&&node.at.y==destination.y&&node.level==targetLevel) {goal=int(i);break;}
            for(int d=0;d<int(dirs.size());++d) {
                if(!diagonal && d%2) continue;
                auto next=world.move(node.at,node.level,d);
                if(!next.blocked.empty()) continue;
                auto k=key(next.at,next.level);
                if(visited.contains(k)) continue;
                if(int(queue.size())>=budget) {exhausted=true;continue;}
                visited.emplace(k,int(queue.size()));
                queue.push_back({next.at,next.level,int(i),d});
            }
        }
    }
    Json replay=Json::array(), nodes=Json::array();
    int cost=0;
    if(goal>=0) {
        std::vector<Node> reversed;
        for(int i=goal;i>=0;i=queue[i].parent) reversed.push_back(queue[i]);
        std::ranges::reverse(reversed);
        cost=int(reversed.size())-1;
        for(const auto& n:reversed) {
            nodes.push_back({{"at",xy(n.at)},{"level",n.level}});
            if(n.via<0) continue;
            auto direction=dirs[n.via];
            if(!replay.empty()&&replay.back()["move"]==direction&&replay.back()["ticks"].get<int>()<600)
                replay.back()["ticks"]=1+replay.back()["ticks"].get<int>();
            else replay.push_back({{"move",direction},{"ticks",1}});
        }
        if(replay.empty()) replay.push_back({{"move","idle"},{"ticks",1}});
    }
    bool exportable=goal>=0&&cost<=1200&&replay.size()<=600;
    Json report={{"ok",goal>=0},{"world_revision",world.revision},{"explored",visited.size()},
        {"target",xy(destination)},{"target_level",targetLevel},{"reason",goal>=0?"reachable":!blocked.empty()?"blocked_target":exhausted?"budget_exhausted":"no_route"},
        {"ticks",cost},{"exportable",exportable}};
    if(!blocked.empty()) report["blocker"]=blocked;
    bundle(out,[&](const Path& dir){
        atomicFile(dir/"report.json",report.dump(2)+"\n");
        if(goal>=0) atomicFile(dir/"route.json",nodes.dump(2)+"\n");
        if(exportable) {
            const int interval=std::max(6,int((int64_t(world.w)*world.h*2*std::max(1,cost))/26'000'000)+1);
            atomicFile(dir/"replay.json",Json{{"steps",replay},{"capture_every",interval},
                {"assert",Json::array({{{"tick",std::max(0,cost-1)},{"equals",{{"at",xy(destination)},{"level",targetLevel}}}}})}}.dump(2)+"\n");
        }
    });
    return report;
}
Json replay(const Path& world,const Path& script,const Path& out) {
    World w(world);
    auto events=readJson(script);
    only(events,{"steps","capture_every","assert","contacts","capture_edl","cues"},"");
    const bool edl=events.value("capture_edl",false);
    std::map<std::string,Sfx> cues;
    if(events.contains("cues")) {
        if(!edl) throw Error("cues require capture_edl","/cues");
        const auto& c=events.at("cues");
        if(!c.is_object()||c.size()>64) throw Error("expected at most 64 keyed cue files","/cues");
        for(const auto& [key,value]:c.items()) cues.emplace(key,loadSfx(dependencyPath(script.parent_path(),string(value,"/cues"))));
    }
    auto capture=events.contains("capture_every")?integer(events.at("capture_every"),1,600,"/capture_every"):6;
    const auto& steps=events.at("steps"); list(steps,1,600,"/steps");
    int total=0;
    for(const auto& e:steps) {
        only(e,{"move","ticks"},"/steps");
        total+=integer(e.at("ticks"),1,600,"/steps/ticks");
        string(e.at("move"),"/steps/move");
    }
    if(edl&&(total>480||w.w>pixel::width||w.h>pixel::height)) throw Error("EDL capture supports 480 ticks at up to 320x180","/capture_edl");
    if(total>1200 || 2*int64_t(total/capture+3)*w.w*w.h>30'000'000)
        throw Error("replay exceeds screenshot or time budget");
    Json trace=Json::array(), defects=Json::array(), result, edlFrames=Json::array();
    Song song;
    Mixer mixer(song,1847,false);
    std::vector<int16_t> pcm;
    int successfulSteps=0;
    bundle(out,[&](const Path& dir) {
        std::filesystem::create_directory(dir/"frames");
        rgbaPng(dir/"before.png",w.render());
        if(edl) std::filesystem::create_directory(dir/"edl");

        int tick=0;
        for(const auto& e:steps) for(int i=0;i<e.at("ticks").get<int>();++i) {
            auto row=w.step(e.at("move").get<std::string>(),tick);
            if(tick%capture==0||tick+1==total) {
                std::string name="frames/"+std::to_string(tick)+".png";
                rgbaPng(dir/name,w.render());
                row["frame"]=name;
                std::string debugName="frames/"+std::to_string(tick)+"-geometry.png";
                rgbaPng(dir/debugName,w.render(true));
                row["geometry"]=debugName;
            }
            if(edl) {
                Json emitted=Json::array();
                auto emit=[&](std::string type,std::string key) {
                    emitted.push_back({{"type",type},{"key",key},{"sample",tick*frameSamples}});
                    auto cue=cues.find(key);
                    if(cue==cues.end()) cue=cues.find(type);
                    if(cue!=cues.end()) mixer.trigger(cue->second);
                };
                if(row["delta"]!=Json::array({0,0})) {
                    if(successfulSteps++%8==0) emit("step",row.at("step_key").get<std::string>());
                }
                if(row["link"].is_string()) emit("level_change","level_change");
                if(row["interaction"].is_object() && row["interaction"]["event"].is_string())
                    emit("interact",row["interaction"]["event"].get<std::string>());
                row["gameplay"]={{"events",emitted}};
                Image shot(pixel::width,pixel::height);
                World::paint(shot,{0,0,pixel::width,pixel::height},color("#171D23"));
                compositeOver(shot,w.render(),(pixel::width-w.w)/2,(pixel::height-w.h)/2);
                std::string frame="edl/"+std::to_string(tick)+".png";
                rgbaPng(dir/frame,shot);
                edlFrames.push_back({{"tick",tick},{"file",frame},{"sha256",hash(readBytes(dir/frame))}});
                mixer.frame(pcm);
            }
            trace.push_back(std::move(row));
            ++tick;
        }
        if(events.contains("assert")) {
            const auto& checks=events.at("assert");
            list(checks,1,1024,"/assert");
            for(const auto& e:checks) {
                only(e,{"tick","equals"},"/assert");
                int t=integer(e.at("tick"),0,total-1,"/assert/tick");
                const auto& fields=e.at("equals");
                if(!fields.is_object()||fields.empty()) throw Error("expected nonempty fields","/assert/equals");
                for(const auto& [f,expected]:fields.items()) {
                    if(!trace[t].contains(f)) throw Error("unknown trace field","/assert/equals",f,t);
                    if(trace[t][f]!=expected) defects.push_back({{"tick",t},{"field",f},{"expected",expected},{"actual",trace[t][f]},{"at",trace[t]["at"]}});
                }
            }
        }
        Json contacts=Json::array();
        if(events.contains("contacts")) {
            const auto& checks=events.at("contacts");
            list(checks,1,128,"/contacts");
            for(const auto& e:checks) {
                only(e,{"id","anchor","from","through","target","max_error"},"/contacts");
                std::string id=string(e.at("id"),"/contacts/id"), anchor=string(e.at("anchor"),"/contacts/anchor");
                int first=integer(e.at("from"),0,total-1,"/contacts/from");
                int last=integer(e.at("through"),first,total-1,"/contacts/through");
                int bound=integer(e.at("max_error"),0,64,"/contacts/max_error");
                auto target=point(e.at("target"),"/contacts/target");
                int worst=0, failCount=0;
                for(int i=first;i<=last;++i) {
                    const auto& marks=trace[i].at("anchors");
                    if(!marks.contains(anchor)) {
                        defects.push_back({{"tick",i},{"field","contact:"+id},{"actual",nullptr},{"expected",anchor},{"at",trace[i]["at"]}});
                        ++failCount; continue;
                    }
                    auto pos=point(marks.at(anchor),"/trace/anchors");
                    auto delta=Point{pos.x-target.x,pos.y-target.y};
                    int error=std::max(std::abs(delta.x),std::abs(delta.y));
                    worst=std::max(worst,error);
                    if(error>bound) {
                        defects.push_back({{"tick",i},{"field","contact:"+id},{"anchor",anchor},{"actual",xy(pos)},{"expected",xy(target)},{"error",error},{"at",trace[i]["at"]}});
                        ++failCount;
                    }
                }
                contacts.push_back({{"id",id},{"anchor",anchor},{"error_max",worst},{"failed_ticks",failCount}});
            }
        }
        rgbaPng(dir/"last.png",w.render());
        rgbaPng(dir/"pixel-4x.png",w.render(),4);
        rgbaPng(dir/"collision.png",w.render(true));
        result={{"world",w.id},{"world_revision",w.revision},{"script_revision",hash(events.dump())},
            {"tick_hz",60},{"ticks",total},{"ok",defects.empty()},{"defects",defects},{"contacts",contacts},{"artistic_review","pending"}};
        atomicFile(dir/"report.json",result.dump(2)+"\n");
        std::string rows;
        for(const auto& row:trace) rows+=row.dump()+"\n";
        atomicFile(dir/"trace.jsonl",rows);
        if(edl && defects.empty()) {
            writeWav(dir/"audio.wav",pcm);
            std::vector<int16_t> silent(pcm.size(),0);
            Json stems=Json::object();
            for(std::string bus:{"music","ambience","sfx","voice_ui"}) {
                auto file=bus+".wav";
                writeWav(dir/file,bus=="sfx"?pcm:silent);
                stems[bus]={{"file",file},{"sha256",hash(readBytes(dir/file))}};
            }
            const Json manifest={{"version",1},{"kind","gameplay"},{"timebase",{1,60}},
                {"start",0},{"end",total},{"resolution",{pixel::width,pixel::height}},{"world_revision",w.revision},
                {"trace_sha256",hash(readBytes(dir/"trace.jsonl"))},{"frames",edlFrames},
                {"audio",{{"sha256",hash(readBytes(dir/"audio.wav"))},{"samples",pcm.size()},{"rate",sampleRate},{"stems",stems}}}};
            atomicFile(dir/"scene.json",manifest.dump(2)+"\n");
        }
    });
    return result;
}
Json compare(const Path& before,const Path& after,const Path& script,const Path& out) {
    Json summary;
    bundle(out,[&](const Path& dir){
        auto a=replay(before,script,dir/"baseline"), b=replay(after,script,dir/"variant");
        const auto first=readPng(dir/"baseline/last.png"), second=readPng(dir/"variant/last.png");
        if(first.w!=second.w||first.h!=second.h) throw Error("A/B requires matching native viewports");
        Image image(first.w,first.h);
        int pixels=0, minx=first.w, miny=first.h, maxx=-1, maxy=-1;
        for(int y=0;y<first.h;++y) for(int x=0;x<first.w;++x) {
            auto c=first.at(x,y);
            if(c==second.at(x,y)) image.at(x,y)={uint8_t(c.r/3),uint8_t(c.g/3),uint8_t(c.b/3),c.a};
            else {
                image.at(x,y)=color("#FF67AD");
                ++pixels; minx=std::min(minx,x); miny=std::min(miny,y); maxx=std::max(maxx,x); maxy=std::max(maxy,y);
            }
        }
        int movementDiff=0, poseDiff=0;
        std::string lx,ly;
        std::istringstream ax(readText(dir/"baseline/trace.jsonl")), bx(readText(dir/"variant/trace.jsonl"));
        while(std::getline(ax,lx) && std::getline(bx,ly)) {
            auto x=Json::parse(lx),y=Json::parse(ly);
            movementDiff+=x.at("at")!=y.at("at")||x.at("level")!=y.at("level")||x.at("hit")!=y.at("hit");
            poseDiff+=x.at("pose")!=y.at("pose")||x.at("anchors")!=y.at("anchors")||x.at("rig")!=y.at("rig");
        }
        rgbaPng(dir/"diff.png",image);
        summary={{"baseline_ok",a.at("ok")},{"variant_ok",b.at("ok")},{"changed_render_pixels",pixels},
                 {"changed_region",pixels?rect({minx,miny,maxx-minx+1,maxy-miny+1}):Json(nullptr)},
                 {"different_movement_ticks",movementDiff},{"different_pose_ticks",poseDiff},{"comparison_tick",a.at("ticks").get<int>()-1},
                 {"artistic_review","pending"}};
        atomicFile(dir/"compare.json",summary.dump(2)+"\n");
    });
    return summary;
}
}
struct WorkshopDriver::Impl {
    World world;
    std::vector<std::string> actions;
    Json sources=Json::array();
    int next{},runSteps{};
    std::string previous;
    Impl(const Path& path,const Path& script,int ticks):world(path) {
        if(!script.empty()) {
        auto spec=readJson(script);
        only(spec,{"steps","capture_every","assert","contacts","capture_edl","cues"},"/workshop/input");
        const auto& steps=spec.at("steps");
        list(steps,1,3600,"/workshop/input/steps");
        for(const auto& entry:steps) {
            only(entry,{"move","ticks"},"/workshop/input/steps");
            const auto move=string(entry.at("move"),"/workshop/input/move");
            if(!WorkshopDriver::validAction(move))
                throw Error("unknown workshop movement","/workshop/input/move",move);
            const auto count=integer(entry.at("ticks"),1,600,"/workshop/input/ticks");
            if(actions.size()+count>3600) throw Error("workshop input exceeds 3600 ticks","/workshop/input");
            actions.insert(actions.end(),count,move);
        }
        }
        if(ticks<int(actions.size())) throw Error("stage is shorter than workshop input","/workshop/input");
        actions.resize(ticks,"idle");
        sources.push_back({{"kind","workshop_world"},{"file",path.filename().string()},{"revision",world.revision}});
        if(!script.empty()) sources.push_back({{"kind","workshop_input"},{"file",script.filename().string()},{"sha256",hash(readBytes(script))}});
    }
};
WorkshopDriver::WorkshopDriver(const Path& world,const Path& script,int ticks):impl(std::make_unique<Impl>(world,script,ticks)) {}
WorkshopDriver::~WorkshopDriver()=default;
Json WorkshopDriver::dependencies() const {return impl->sources;}
Point WorkshopDriver::player() const {return impl->world.at;}
Point WorkshopDriver::camera() const {
    const auto& w=impl->world;
    auto follow=[](int p,int world,int screen) {
        return world<=screen?-(screen-world)/2:std::clamp(p-screen/2,0,world-screen);
    };
    return {follow(w.at.x,w.w,pixel::width),follow(w.at.y,w.h,pixel::height)};
}
bool WorkshopDriver::validAction(std::string_view action) {
    return action=="idle"||action=="interact"||dialogueControl(action)||std::ranges::find(dirs,action)!=dirs.end();
}
Json WorkshopDriver::step(int tick,std::string_view overrideAction) {
    if(tick!=impl->next||tick>=int(impl->actions.size())) throw Error("workshop driver expected sequential ticks","/workshop/input",{},tick);
    std::string action=overrideAction.empty()?impl->actions[tick]:std::string(overrideAction);
    if(!validAction(action)) throw Error("unknown workshop action","/step",action,tick);
    ++impl->next;
    auto row=impl->world.step(action,tick);
    if(dialogueControl(action)&&action!=impl->previous) row["dialogue_action"]=action;
    impl->previous=action;
    Json events=Json::array();
    auto emit=[&](std::string type,Json key) {
        events.push_back({{"type",type},{"key",key},{"sample",tick*frameSamples},{"at",row["at"]}});
    };
    if(row["delta"]!=Json::array({0,0}) && impl->runSteps++%8==0) emit("step",row.at("step_key"));
    if(row["link"].is_string()) emit("level_change",row["link"]);
    if(row["interaction"].is_object()&&row["interaction"]["event"].is_string()) emit("interact",row["interaction"]["event"]);
    row["events"]=std::move(events);
    return row;
}
int WorkshopDriver::draw(Canvas& dest,const Palette& palette,Point cam,bool exact,int tick,bool debug) const {
    auto art=impl->world.render(debug);
    std::map<Pixel,std::pair<int,bool>> ink;
    int remapped=0;
    for(int y=0;y<pixel::height;++y) for(int x=0;x<pixel::width;++x) {
        int sx=x+cam.x,sy=y+cam.y;
        if(sx<0||sy<0||sx>=art.w||sy>=art.h) continue;
        auto c=art.at(sx,sy);
        auto it=ink.find(c);
        if(it==ink.end()) {
            int best=INT32_MAX,index=0;
            for(size_t i=0;i<palette.colors.size();++i) {
                auto p=palette.colors[i];int r=int(c.r)-p.r,g=int(c.g)-p.g,b=int(c.b)-p.b;
                int score=2*r*r+4*g*g+b*b;
                if(score<best) {best=score;index=int(i);}
            }
            it=ink.emplace(c,std::pair(index,best!=0)).first;
        }
        const auto [color,mapped]=it->second;
        if(mapped&&exact&&!debug) {
            Error err("world pixel is absent from the stage palette","/workshop/palette_mode",impl->world.id,tick);
            err.details={{"rgba",hex(c)},{"world_xy",{sx,sy}}};
            throw err;
        }
        remapped+=mapped;
        dest.put(x,y,color);
    }
    return remapped;
}
static int workshopCommand(int argc,char** argv) {
    if(argc<=2 || std::string_view(argv[2])=="--help") {
        std::cout<<"engine workshop inspect --in WORLD.json\n"
            <<"engine workshop poses|session|maquette|nd-view --in WORLD.json --out NEW_DIRECTORY\n"
            <<"engine workshop session3d --in WORLD3D.json [--out LOG_DIRECTORY]\n"
            <<"engine workshop path --in WORLD.json --input TARGET.json --out NEW_DIRECTORY\n"
            <<"engine workshop replay --in WORLD.json --input REPLAY.json --out NEW_DIRECTORY\n"
            <<"engine workshop compare --before WORLD.json --in WORLD.json --input REPLAY.json --out NEW_DIRECTORY\n";
        return 0;
    }
    std::map<std::string,Path> options;
    for(int i=3;i<argc;i+=2) {
        std::string key=argv[i];
        if(i+1>=argc||(key!="--in"&&key!="--input"&&key!="--out"&&key!="--before")||
            !options.emplace(key,argv[i+1]).second) throw Error("invalid workshop option: "+key);
    }
    const std::string action=argv[2];
    if(action=="inspect"&&options.size()==1&&options.contains("--in")) {
        World w(options.at("--in"));
        Json levels=Json::array();
        for(const auto& [z,g]:w.terrain) { (void)g; levels.push_back(z); }
        Json data={{"id",w.id},{"revision",w.revision},{"size",xy({w.w,w.h})},{"spawn",xy(w.at)},
                   {"levels",levels},{"player_body",rect(w.body(w.at))},{"links",w.links.size()}};
        std::cout<<data.dump(2)<<'\n';
        return 0;
    }
    if(action=="session3d"&&(options.size()==1||options.size()==2)&&options.contains("--in")) {
        runSpace(options.at("--in"),options.contains("--out")?options.at("--out"):Path{});
        return 0;
    }
    if(action=="nd-view"&&options.size()==2) {
        std::cout<<projectND(options.at("--in"),options.at("--out")).dump(2)<<'\n';
        return 0;
    }
    if(action=="maquette"&&options.size()==2) {
        std::cout<<renderMaquette(options.at("--in"),options.at("--out")).dump(2)<<'\n';
        return 0;
    }
    if(action=="session"&&options.size()==2) {
        World world(options.at("--in"));
        const Path out=options.at("--out");
        bundle(out,[&](const Path& stage){rgbaPng(stage/"spawn.png",world.render());});
        std::cout<<Json{{"ready",true},{"at",xy(world.at)},{"frame","spawn.png"}}.dump()<<std::endl;
        for(int tick=0;tick<1200;++tick) {
            std::string line;
            for(char c; std::cin.get(c) && c!='\n';) {
                line+=c;
                if(line.size()>256) throw Error("session input line exceeds 256 bytes");
            }
            if(line.empty()&&!std::cin) break;
            const auto e=Json::parse(line);
            only(e,{"move","capture"},"");
            auto move=string(e.at("move"),"/move");
            const bool capture=e.value("capture",false);
            auto result=world.step(move,tick);
            if(capture) {
                auto name=std::to_string(tick)+".png";
                rgbaPng(out/name,world.render());
                result["frame"]=name;
            }
            std::cout<<result.dump()<<std::endl;
        }
        return 0;
    }
    if(action=="poses"&&options.size()==2) {
        World world(options.at("--in"));
        bundle(options.at("--out"),[&](const Path& dir){
            int cols=0, cellW=0, cellH=0;
            for(const auto& fs:world.poses) for(const auto& f:fs) {
                cols=std::max(cols,int(fs.size()));
                cellW=std::max(cellW,f.image.w+2);
                cellH=std::max(cellH,f.image.h+2);
            }
            if(int64_t(cols)*cellW*8*cellH>2'000'000) throw Error("pose sheet exceeds native review budget");
            Image sheet(cols*cellW,8*cellH);
            Json rows=Json::array();
            for(int i=0;i<8;++i) {
                auto& fs=world.poses[i];
                for(size_t f=0;f<fs.size();++f) {
                    const auto pos=Point{int(f)*cellW+1,i*cellH+1};
                    compositeOver(sheet,fs[f].image,pos.x,pos.y);
                    rows.push_back({{"direction",dirs[i]},{"frame",fs[f].id},{"duration",fs[f].duration},
                                   {"at",xy(pos)},{"pivot",xy(world.pivot)},{"anchors",fs[f].contacts}});
                }
            }
            rgbaPng(dir/"poses.png",sheet);
            atomicFile(dir/"poses.json",rows.dump(2)+"\n");
        });
        return 0;
    }
    if(action=="path"&&options.size()==3&&options.contains("--in")&&options.contains("--input")&&options.contains("--out")) {
        auto r=route(options.at("--in"),options.at("--input"),options.at("--out"));
        std::cout<<r.dump(2)<<'\n';
        return r.at("ok").get<bool>()?0:2;
    }
    if(action=="compare"&&options.size()==4) {
        auto r=compare(options.at("--before"),options.at("--in"),options.at("--input"),options.at("--out"));
        std::cout<<r.dump(2)<<'\n';
        return r.at("variant_ok").get<bool>()?0:2;
    }
    if(action!="replay"||options.size()!=3) throw Error("see workshop --help");
    auto r=replay(options.at("--in"),options.at("--input"),options.at("--out"));
    std::cout<<r.dump(2)<<'\n';
    return r.at("ok").get<bool>()?0:2;
}
int workshopMain(int argc,char** argv) {
    try { return workshopCommand(argc,argv); }
    catch(const Error& e) {
        std::cerr<<Json{{"ok",false},{"error",e.what()},{"path",e.pointer},{"asset",e.asset},{"tick",e.tick}}.dump()<<'\n';
        return 1;
    } catch(const std::exception& e) {
        std::cerr<<Json{{"ok",false},{"error",e.what()}}.dump()<<'\n';
        return 1;
    }
}
}
