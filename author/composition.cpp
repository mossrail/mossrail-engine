#include "author/composition.hpp"
#include "author/quality.hpp"
#include <algorithm>
#include <cmath>
#include <set>

namespace pixel::author {
namespace {
constexpr Point size{width,height};
Pixel rgb(Rgb c) {return {c.r,c.g,c.b,255};}
int nearest(const Palette& palette,Pixel c,size_t original) {
    int result=original;
    auto distance=[&](Rgb a) {
        int r=int(a.r)-c.r,g=int(a.g)-c.g,b=int(a.b)-c.b;
        return 2*r*r+4*g*g+b*b;
    };
    int best=distance(palette.colors[original]);
    for (size_t i=0;i<palette.colors.size();++i) if (int v=distance(palette.colors[i]);v<best) {
        result=i;
        best=v;
    }
    return result;
}
int luma(Rgb c) {return (54*c.r+183*c.g+19*c.b)/256;}
bool solid(std::string_view role) {return role=="mass" || role=="landmark" || role=="prop";}
Json translate(const Json& face,Point camera) {
    Json result=Json::array();
    for (const auto& v:face) {
        auto p=point(v,"/composition/polygons");
        result.push_back({p.x-camera.x,p.y-camera.y});
    }
    return result;
}
bool in(Region r,Point p) {
    return p.x>=r.x && p.y>=r.y && p.x<r.x+r.w && p.y<r.y+r.h;
}
Region area(const Json& a) {
    list(a,4,4,"/composition/zones/rect");
    return {integer(a[0],-8192,8192,"/composition/zones/rect"),
            integer(a[1],-8192,8192,"/composition/zones/rect"),
            integer(a[2],1,2048,"/composition/zones/rect"),
            integer(a[3],1,2048,"/composition/zones/rect")};
}
}
Composition::Composition(const Json& spec,const Palette& palette)
    :families(spec.value("families",Json::object())),placements(spec.value("placements",Json::array())),
     placementReport(Json::array()),route(spec.value("route",Json::array())),zones(spec.value("zones",Json::array())),
     owners(width*height),blockers(width*height),baseOwners(width*height),lighting(spec.value("lighting",true)),
     contacts(spec.value("contacts",true)),shadowSize(point(spec.value("shadow_size",Json({8,2})),"/composition/shadow_size")) {
    only(spec,{"materials","lights","route","zones","families","placements","lighting","contacts","shadow_size","transitions","route_contrast","minimum_variant_distance"},"/composition");
    if (shadowSize.x<1 || shadowSize.y<1 || shadowSize.x>32 || shadowSize.y>8)
        throw Error("contact shadow radii outside 1–32 × 1–8","/composition/shadow_size");
    auto materials=required(spec,"materials","/composition");
    list(materials,1,32,"/composition/materials");
    std::map<std::string,uint8_t> ids;
    Mask scratch(width*height);
    for (const auto& m:materials) {
        only(m,{"id","role","polygons","holes","occluder"},"/composition/materials");
        auto id=string(m.at("id"),"/composition/materials/id"), role=string(m.at("role"),"/composition/materials/role");
        if (!ids.emplace(id,surfaces.size()+1).second || id.empty()) throw Error("duplicate or empty material id","/composition/materials/id");
        if (!solid(role) && role!="ground" && role!="route" && role!="water")
            throw Error("unknown material role","/composition/materials/role",id);
        auto faces=m.at("polygons"),holes=m.value("holes",Json::array());
        list(faces,1,24,"/composition/materials/polygons");
        list(holes,0,24,"/composition/materials/holes");
        for (const auto& face:faces) polygon(scratch,size,face,1,true);
        for (const auto& hole:holes) polygon(scratch,size,hole,0,true);
        surfaces.push_back({id,role,faces,holes,m.value("occluder",false)});
    }
    routeContrast=integer(spec.value("route_contrast",Json(0)),0,64,"/composition/route_contrast");
    auto transitions=spec.value("transitions",Json::array());
    list(transitions,0,16,"/composition/transitions");
    for (const auto& edge:transitions) {
        only(edge,{"from","to","depth","color"},"/composition/transitions");
        auto from=string(edge.at("from"),"/composition/transitions/from");
        auto to=string(edge.at("to"),"/composition/transitions/to");
        if (from==to || !ids.contains(from) || !ids.contains(to)) throw Error("transition needs distinct named materials","/composition/transitions");
        edges.push_back({ids.at(from),ids.at(to),integer(edge.value("depth",Json(1)),1,4,"/composition/transitions/depth"),
                         integer(edge.at("color"),0,int(palette.colors.size())-1,"/composition/transitions/color")});
    }
    minimumVariantDistance=real(spec.value("minimum_variant_distance",Json(.05)),.02,.8,"/composition/minimum_variant_distance");
    list(route,0,128,"/composition/route");
    for (const auto& p:route) point(p,"/composition/route");
    for (size_t i=1;i<route.size();++i) {
        auto a=point(route[i-1],"/composition/route"),b=point(route[i],"/composition/route");
        if (std::max(std::abs(a.x-b.x),std::abs(a.y-b.y))>2048)
            throw Error("route segment exceeds 2048 pixels","/composition/route");
    }
    list(zones,0,16,"/composition/zones");
    std::set<std::string> zoneIds;
    for (const auto& z:zones) {
        only(z,{"id","rect","min","max"},"/composition/zones");
        if (!zoneIds.insert(string(z.at("id"),"/composition/zones/id")).second) throw Error("duplicate zone","/composition/zones/id");
        area(z.at("rect"));
        int least=integer(z.value("min",Json(0)),0,32,"/composition/zones/min");
        integer(z.at("max"),least,32,"/composition/zones/max");
    }
    auto sources=spec.value("lights",Json::array());
    list(sources,0,12,"/composition/lights");
    std::set<std::string> lightIds;
    for (const auto& s:sources) {
        only(s,{"id","purpose","at","radius","color","strength","materials","occlude"},"/composition/lights");
        Lamp light{string(s.at("id"),"/composition/lights/id"),string(s.at("purpose"),"/composition/lights/purpose"),
                   point(s.at("at"),"/composition/lights/at"),integer(s.at("radius"),1,180,"/composition/lights/radius"),
                   s.value("occlude",true),{},{}};
        if (light.purpose.empty() || !lightIds.insert(light.id).second) throw Error("light requires unique id and purpose","/composition/lights");
        auto tone=palette.colors[integer(s.at("color"),0,int(palette.colors.size())-1,"/composition/lights/color")];
        auto power=real(s.value("strength",Json(1)),0,1,"/composition/lights/strength");
        auto targets=s.at("materials");
        list(targets,1,32,"/composition/lights/materials");
        for (const auto& target:targets) {
            auto id=string(target,"/composition/lights/materials");
            if (!ids.contains(id)) throw Error("unknown light material","/composition/lights/materials",id);
            light.materials.push_back(ids.at(id));
        }
        for (int band=0;band<=32;++band) {
            std::vector<uint8_t> indices;
            for (size_t i=0;i<palette.colors.size();++i) {
                auto c=lightColor(rgb(palette.colors[i]),rgb(tone),power*band/32);
                indices.push_back(band?nearest(palette,c,i):i);
            }
            light.indices.push_back(std::move(indices));
        }
        lamps.push_back(std::move(light));
    }
}
Json Composition::place(const Json& authoredLayers,const Path& root,int seed,Json& dependencies) {
    if (!families.is_object() || families.size()>16) throw Error("expected family catalog","/composition/families");
    list(placements,0,32,"/composition/placements");
    for (const auto& [name,variants]:families.items()) {
        list(variants,2,8,"/composition/families/"+name);
        std::set<std::string> files;
        std::vector<Image> variantsArt;
        for (const auto& v:variants) {
            auto filename=string(v,"/composition/families");
            if (!files.insert(filename).second) throw Error("duplicate structural piece","/composition/families",name);
            auto asset=loadAsset(dependencyPath(root,filename));
            auto art=asset.composite(asset.frames().front());
            for (const auto& previous:variantsArt) if (silhouetteDistance(previous,art)<minimumVariantDistance)
                throw Error("pieces share the same structural silhouette","/composition/families",name);
            variantsArt.push_back(std::move(art));
            dependencies.push_back({{"kind","structural_piece"},{"file",filename},{"revision",asset.revision()}});
        }
    }
    Json layers=authoredLayers;
    std::set<std::string> seen;
    std::map<std::string,unsigned> occurrence;
    for (const auto& item:placements) {
        only(item,{"id","family","purpose","at","variant","order","sway","material"},"/composition/placements");
        auto id=string(item.at("id"),"/composition/placements/id");
        auto family=string(item.at("family"),"/composition/placements/family");
        auto purpose=string(item.at("purpose"),"/composition/placements/purpose");
        if (!seen.insert(id).second || purpose.empty() || !families.contains(family))
            throw Error("placement needs unique id, known family and purpose","/composition/placements",id);
        const auto& variants=families.at(family);
        const auto offset=std::stoul(hash(family).substr(0,8),nullptr,16);
        int index=item.contains("variant")?integer(item["variant"],0,int(variants.size())-1,"/composition/placements/variant")
            :int((offset+unsigned(seed)+occurrence[family]++)%variants.size());
        Json layer{{"asset",variants[index]},{"at",item.at("at")},{"order",item.value("order",-1)},{"sway",item.value("sway",0)}};
        if (item.contains("material")) layer["material"]=item["material"];
        layers.push_back(std::move(layer));
        placementReport.push_back({{"id",id},{"family",family},{"purpose",purpose},{"asset",variants[index]},{"at",item.at("at")}});
    }
    return layers;
}
void Composition::prepare(Point offset) {
    if (prepared && offset.x==camera.x && offset.y==camera.y) {owners=baseOwners;return;}
    prepared=true;
    camera=offset;
    std::ranges::fill(owners,0);
    std::ranges::fill(blockers,0);
    Mask stencil(width*height);
    for (size_t i=0;i<surfaces.size();++i) {
        std::ranges::fill(stencil,0);
        const auto& m=surfaces[i];
        for (const auto& f:m.polygons) polygon(stencil,size,translate(f,camera),1,true);
        for (const auto& h:m.holes) polygon(stencil,size,translate(h,camera),0,true);
        for (size_t p=0;p<stencil.size();++p) if (stencil[p]) {
            owners[p]=i+1;
            blockers[p]=m.occluder;
        }
    }
    baseOwners=owners;
}
int Composition::material(std::string_view name) const {
    const auto it=std::ranges::find(surfaces,name,&Surface::id);
    if (it==surfaces.end()) throw Error("unknown sprite material","/composition/materials",std::string(name));
    return int(it-surfaces.begin()+1);
}
void Composition::replayActors(const Mask& coverage,std::span<const int> materials) {
    for (size_t i=0;i<coverage.size();++i)
        if (auto index=coverage[i];index && materials[index-1]) owners[i]=materials[index-1];
}
void Composition::stamp(Canvas& canvas,const Canvas& art,int materialId) {
    for (size_t i=0;i<art.pixels.size();++i) if (art.pixels[i]!=255) {
        canvas.pixels[i]=art.pixels[i];
        if (materialId) owners[i]=materialId;
    }

}
void Composition::transition(Canvas& canvas,const Palette& palette) const {
    for (const auto& edge:edges) for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
        size_t i=size_t(y)*width+x;
        if (baseOwners[i]!=edge.from) continue;
        int closest=edge.depth+1;
        for (auto d:std::array<Point,4>{{{1,0},{-1,0},{0,1},{0,-1}}}) {
            for (int n=1;n<closest;++n) {
                Point p{x+d.x*n,y+d.y*n};
                if (p.x<0 || p.x>=width || p.y<0 || p.y>=height) break;
                if (baseOwners[size_t(p.y)*width+p.x]==edge.to) {closest=n;break;}
            }
        }
        if (closest<=edge.depth) canvas.pixels[i]=palette.tint(canvas.pixels[i],edge.tone,double(edge.depth-closest+1)/edge.depth);
    }
}
void Composition::contact(Canvas& canvas,Point at,const Palette& palette) const {
    if (!contacts) return;
    for (int y=-shadowSize.y;y<=shadowSize.y;++y) for (int x=-shadowSize.x;x<=shadowSize.x;++x) {
        Point p{at.x+x,at.y+y};
        if (p.x<0 || p.y<0 || p.x>=width || p.y>=height ||
            double(x*x)/(shadowSize.x*shadowSize.x)+double(y*y)/(shadowSize.y*shadowSize.y)>1) continue;
        size_t i=size_t(p.y)*width+p.x;
        if (owners[i]==baseOwners[i] && baseOwners[i] && (surfaces[baseOwners[i]-1].role=="ground" || surfaces[baseOwners[i]-1].role=="route"))
            canvas.pixels[i]=palette.shade(canvas.pixels[i],-1);
    }
}
Json Composition::apply(Canvas& canvas) {
    unlit=canvas;
    Json pass=Json::array();
    for (const auto& lamp:lamps) {
        Point o{lamp.at.x-camera.x,lamp.at.y-camera.y};
        int changed=0,blocked=0;
        if (lighting) for (int y=std::max(0,o.y-lamp.radius);y<std::min(height,o.y+lamp.radius+1);++y)
            for (int x=std::max(0,o.x-lamp.radius);x<std::min(width,o.x+lamp.radius+1);++x) {
                size_t i=size_t(y)*width+x;
                if (std::ranges::find(lamp.materials,owners[i])==lamp.materials.end()) continue;
                double distance=std::hypot(x-o.x,y-o.y);
                if (distance>=lamp.radius) continue;
                if (lamp.occlude && occluded(blockers,size,o,{x,y})) {++blocked;continue;}
                auto band=std::clamp(int(std::lround(32*(1-distance/lamp.radius))),0,32);
                uint8_t tone=lamp.indices[band][canvas.pixels[i]];
                changed+=tone!=canvas.pixels[i];
                canvas.pixels[i]=tone;
            }
        pass.push_back({{"id",lamp.id},{"purpose",lamp.purpose},{"changed_pixels",changed},{"blocked_pixels",blocked}});
    }
    lit=canvas;
    return {{"enabled",lighting},{"lights",pass}};
}
Json Composition::exportViews(const Path& root,const Palette& palette) const {
    writePng(root/"qa-stage-unlit.png",palette,unlit,1);
    writePng(root/"qa-stage-lit.png",palette,lit,1);
    Image silhouettes(width,height),materials(width,height),routes(width,height);
    int open=0,visible=0,blocked=0,compared=0,lowContrast=0;
    Json defects=Json::array(),density=Json::array();
    for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
        const auto i=size_t(y)*width+x;
        const auto id=owners[i];
        const bool mass=id && solid(surfaces[id-1].role);
        silhouettes.at(x,y)=mass?Pixel{255,255,255,255}:Pixel{0,0,0,255};
        materials.at(x,y)=id?Pixel{uint8_t(id*73),uint8_t(id*131),uint8_t(id*199),255}:Pixel{0,0,0,255};
        uint8_t value=luma(palette.colors[unlit.pixels[i]]);
        routes.at(x,y)={value,value,value,255};
    }
    auto sample=[&](Point world){
        Point p{world.x-camera.x,world.y-camera.y};
        if (p.x<0||p.x>=width||p.y<0||p.y>=height) return;
        ++visible;
        size_t i=size_t(p.y)*width+p.x;
        auto id=baseOwners[i];
        bool pass=id && (surfaces[id-1].role=="ground" || surfaces[id-1].role=="route");
        open+=pass;
        blocked+=!pass;
        if (!pass && defects.size()<64) defects.push_back({{"code","route_blocked"},{"at",{world.x,world.y}}});
        if (pass && routeContrast && surfaces[id-1].role=="route") {
            int contrast=0;
            bool boundary=false;
            auto tone=luma(palette.colors[terrain.pixels[i]]);
            for (auto d:std::array<Point,4>{{{1,0},{-1,0},{0,1},{0,-1}}}) for (int n=2;n<=14;n+=2) {
                Point q{p.x+d.x*n,p.y+d.y*n};
                if (q.x<0 || q.x>=width || q.y<0 || q.y>=height) break;
                auto j=size_t(q.y)*width+q.x;
                if (baseOwners[j]==id || (baseOwners[j] && solid(surfaces[baseOwners[j]-1].role))) continue;
                boundary=true;
                contrast=std::max(contrast,std::abs(tone-luma(palette.colors[terrain.pixels[j]])));
                break;
            }
            if (boundary) {
                ++compared;
                if (contrast<routeContrast) {
                    ++lowContrast;
                    if (defects.size()<64) defects.push_back({{"code","route_low_contrast"},{"at",{world.x,world.y}},{"luma_delta",contrast}});
                }
            }
        }
        routes.at(p.x,p.y)=pass?Pixel{99,231,157,255}:Pixel{249,95,86,255};
    };
    if (!route.empty()) sample(point(route[0],"/composition/route"));
    for (size_t i=1;i<route.size();++i) {
        auto a=point(route[i-1],"/composition/route"),b=point(route[i],"/composition/route");
        int n=std::max(std::abs(b.x-a.x),std::abs(b.y-a.y));
        for (int j=1;j<=n;++j) sample({a.x+(b.x-a.x)*j/n,a.y+(b.y-a.y)*j/n});
    }
    for (const auto& z:zones) {
        auto rect=area(z.at("rect"));
        int count=0;
        for (const auto& p:placementReport) count+=in(rect,point(p["at"],"/composition/placements/at"));
        bool pass=count>=z.value("min",0) && count<=z.at("max").get<int>();
        density.push_back({{"id",z.at("id")},{"placements",count},{"passed",pass}});
        if (!pass) defects.push_back({{"code","zone_density"},{"id",z.at("id")},{"at",{rect.x,rect.y}}});
    }
    rgbaPng(root/"qa-stage-silhouette.png",silhouettes);
    rgbaPng(root/"qa-stage-materials.png",materials);
    rgbaPng(root/"qa-stage-route.png",routes);
    return {{"unlit","qa-stage-unlit.png"},{"lit","qa-stage-lit.png"},{"silhouette","qa-stage-silhouette.png"},
            {"materials","qa-stage-materials.png"},{"route","qa-stage-route.png"},{"visible_samples",visible},
            {"walkable_samples",open},{"blocked_samples",blocked},{"contrast_checked_samples",compared},{"low_contrast_samples",lowContrast},{"density",density},
            {"placements",placementReport},{"defects",defects}};
}
}
