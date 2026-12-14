#include "author/studio.hpp"
#include "author/lighting.hpp"
#include "author/asset.hpp"
#include "author/rig.hpp"
#include "author/ui.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <set>

namespace pixel::author {
namespace {
struct Material {
    std::string id, role;
    Pixel debug;
    Mask mask;
};
void overlay(Image& dest,const Image& artwork,Point at,int scale,const Image* stencil) {
    int x0=std::max(0,at.x),x1=std::min(dest.w,at.x+artwork.w*scale);
    int y0=std::max(0,at.y),y1=std::min(dest.h,at.y+artwork.h*scale);
    for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
        Pixel p=artwork.at((x-at.x)/scale,(y-at.y)/scale);
        if (stencil) p.a=uint8_t((int(p.a)*stencil->at(x,y).a+127)/255);
        dest.at(x,y)=sourceOver(p,dest.at(x,y));
    }
}
}
Json renderStudio(const Path& input,const Path& output,int tick) {
    auto doc=readJson(input);
    only(doc,{"version","id","size","base","base_rect","layers","materials","lights","reflections","studies","interface"},"");
    integer(required(doc,"version",""),1,1,"/version");
    auto size=point(required(doc,"size",""),"/size");
    if (size.x<1||size.y<1||size.x>2048||size.y>2048||size.x*size.y>3*1024*1024)
        throw Error("native canvas exceeds bounds","/size");
    auto id=string(required(doc,"id",""),"/id");
    auto root=input.parent_path();
    Json receipts=Json::array(), studies=Json::array();
    Json manifest{{"version",1},{"id",id},{"tick",tick},{"size",{size.x,size.y}},{"role","art_study"},
                  {"source_revision",hash(doc.dump())},{"review","ready_for_review"}};
    auto asset=[&](const Json& name){
        auto ref=string(name,"/asset");
        auto path=dependencyPath(root,ref);
        auto bytes=readBytes(path);
        receipts.push_back({{"path",ref},{"sha256",hash(bytes)}});
        return decodePng(bytes);
    };
    auto materialData=doc.value("materials",Json::array());
    list(materialData,1,24,"/materials");
    std::vector<Material> materials;
    std::map<std::string,int> indices;
    std::vector<int8_t> owners(size_t(size.x)*size.y,-1);
    for (auto& m:materialData) {
        only(m,{"id","role","color","polygons","holes"},"/materials");
        auto name=string(m.at("id"),"/materials/id");
        if (!indices.emplace(name,materials.size()).second) throw Error("duplicate material id","/materials/id",name);
        Material material{name,string(m.at("role"),"/materials/role"),color(m.at("color").get<std::string>()),Mask(owners.size())};
        const auto& faces=required(m,"polygons","/materials");
        list(faces,1,24,"/materials/polygons");
        for (const auto& face:faces) polygon(material.mask,size,face,1);
        auto holes=m.value("holes",Json::array());
        list(holes,0,24,"/materials/holes");
        for (const auto& hole:holes) polygon(material.mask,size,hole,0);
        int n=materials.size();
        for (size_t i=0;i<owners.size();++i) if (material.mask[i]) owners[i]=n;
        materials.push_back(std::move(material));
    }
    auto lookup=[&](const Json& m) {
        auto name=string(m,"/material");
        auto found=indices.find(name);
        if (found==indices.end()) throw Error("unknown material in pass","/material",name);
        return found->second;
    };
    Image scene(size.x,size.y), map(size.x,size.y), reflection(size.x,size.y), lightPass(size.x,size.y), shadowPass(size.x,size.y);
    auto base=asset(required(doc,"base",""));
    if (doc.contains("base_rect")) {
        auto r=region(doc.at("base_rect"),base.w,base.h,"/base_rect");
        base=crop(base,r.x,r.y,r.w,r.h);
    }
    if (base.w!=size.x||base.h!=size.y) throw Error("base source must match canvas (resampling is explicit)","/base");
    scene.pixels=base.pixels;
    const auto layerData=doc.value("layers",Json::array());
    list(layerData,0,32,"/layers");
    std::set<std::string> layerIds;
    for (const auto& layer:layerData) {
        only(layer,{"id","file","asset","frame","at","scale","stencil","track","plane"},"/layers");
        auto name=string(layer.at("id"),"/layers/id");
        if (!layerIds.insert(name).second || layer.contains("file")==layer.contains("asset"))
            throw Error("unique layer id and exactly one source required","/layers",name);
        auto paint=[&]{
            if (layer.contains("file")) return asset(layer["file"]);
            auto local=string(layer["asset"],"/layers/asset");
            auto sprite=loadAsset(dependencyPath(root,local));
            receipts.push_back({{"path",local},{"revision",sprite.revision()}});
            return sprite.composite(layer.value("frame",sprite.frames().front()));
        }();
        auto keys=layer.value("track",Json::array());
        list(keys,0,512,"/layers/track");
        int previous=-1;
        for (const auto& key:keys) {
            only(key,{"tick","at","curve"},"/layers/track");
            int now=integer(key.at("tick"),0,3599,"/layers/track/tick");
            if (now<=previous) throw Error("animation keys must be strictly ordered","/layers/track/tick");
            previous=now;
            point(key.at("at"),"/layers/track/at");
            auto curve=key.value("curve",std::string("linear"));
            if (curve!="linear" && curve!="step" && curve!="ease") throw Error("unknown layer curve","/layers/track/curve");
        }
        auto value=interpolate(keys,tick,"at",layer.at("at"));
        list(value,2,2,"/layers/track/at");
        Point at{int(std::lround(real(value[0],-8192,8192,"/layers/at"))),int(std::lround(real(value[1],-8192,8192,"/layers/at")))};
        std::optional<Image> stencil;
        if (layer.contains("stencil")) {
            stencil=asset(layer["stencil"]);
            if (stencil->w!=size.x||stencil->h!=size.y) throw Error("stencil must match canvas","/layers/stencil",name);
        }
        overlay(scene,paint,at,integer(layer.value("scale",Json(1)),1,4,"/layers/scale"),stencil?&*stencil:nullptr);
    }
    for (size_t i=0;i<owners.size();++i)
        if (owners[i]>=0) map.pixels[i]=materials[owners[i]].debug;
    Json counters=Json::array();
    auto pools=doc.value("reflections",Json::array());
    list(pools,0,8,"/reflections");
    if (!pools.empty()) {
        const Image before=scene;
        for (auto& pool:pools) {
            only(pool,{"target","axis","opacity","ripple","max_depth","phase"},"/reflections");
            int index=lookup(pool.at("target"));
            int axis=integer(pool.at("axis"),1,size.y-1,"/reflections/axis");
            int ripple=integer(pool.at("ripple"),0,18,"/reflections/ripple");
            int depth=integer(pool.at("max_depth"),1,size.y-axis,"/reflections/max_depth");
            int phase=integer(pool.value("phase",Json(0)),0,360,"/reflections/phase");
            double opacity=real(pool.at("opacity"),0,1,"/reflections/opacity");
            size_t written=0;
            for (int y=axis;y<axis+depth;++y) {
                int row=axis-(y-axis)-1;
                if (row<0) break;
                int offset=std::lround(std::sin((y*3+phase+tick*5)*std::numbers::pi/180)*ripple);
                for (int x=0;x<size.x;++x) {
                    size_t pixel=size_t(y)*size.x+x;
                    if (owners[pixel]!=index) continue;
                    auto c=before.at(std::clamp(x+offset,0,size.x-1),row);
                    c.a=std::lround(c.a*opacity*(1-double(y-axis)/depth));
                    if (!c.a) continue;
                    ++written;
                    reflection.at(x,y)=c;
                    scene.at(x,y)=sourceOver(c,scene.at(x,y));
                }
            }
            counters.push_back({{"pass","reflection"},{"target",materials[index].id},{"written_pixels",written}});
        }
    }
    auto lights=doc.value("lights",Json::array());
    list(lights,0,8,"/lights");
    uint64_t rayBudget=0;
    for (auto& lamp:lights) {
        only(lamp,{"id","at","color","radius","strength","steps","targets","occluders","flicker"},"/lights");
        auto name=string(lamp.at("id"),"/lights/id");
        auto at=point(lamp.at("at"),"/lights/at");
        if (at.x<0||at.y<0||at.x>=size.x||at.y>=size.y) throw Error("light outside canvas","/lights/at",name);
        int radius=integer(lamp.at("radius"),1,300,"/lights/radius");
        auto lampColor=color(lamp.at("color").get<std::string>());
        int steps=integer(lamp.value("steps",Json(8)),1,64,"/lights/steps");
        auto target=lamp.at("targets");
        list(target,1,24,"/lights/targets");
        std::set<int> allowed;for (auto& m:target) allowed.insert(lookup(m));
        auto blacklists=lamp.value("occluders",Json::array());
        list(blacklists,0,24,"/lights/occluders");
        std::set<int> solid;for (auto& m:blacklists) solid.insert(lookup(m));
        Mask blocked;
        if (!solid.empty()) {
            rayBudget+=uint64_t(radius)*radius*radius*4;
            if (rayBudget>180000000) throw Error("total light ray budget exceeded","/lights/radius");
            blocked.resize(owners.size());
            for (size_t i=0;i<blocked.size();++i) blocked[i]=solid.contains(owners[i]);
        }
        double weight=real(lamp.at("strength"),0,1,"/lights/strength");
        double flicker=real(lamp.value("flicker",Json(0)),0,.5,"/lights/flicker");
        weight*=1+flicker*std::sin(tick*.168);
        size_t shaded=0,occludedCount=0;
        for (int y=std::max(0,at.y-radius);y<std::min(size.y,at.y+radius+1);++y)
            for (int x=std::max(0,at.x-radius);x<std::min(size.x,at.x+radius+1);++x) {
                auto owner=owners[size_t(y)*size.x+x];
                if (!allowed.contains(owner)) continue;
                double opacity=1-std::hypot(x-at.x,y-at.y)/radius;
                if (opacity<=0) continue;
                opacity=std::round(opacity*steps)/steps*weight;
                if (opacity<=0) continue;
                if (occluded(blocked,size,at,{x,y})) {
                    ++occludedCount;
                    shadowPass.at(x,y)={47,97,140,210};
                    continue;
                }
                ++shaded;
                scene.at(x,y)=lightColor(scene.at(x,y),lampColor,opacity);
                auto ink=lampColor;ink.a=std::lround(std::min(opacity,1.)*255);
                lightPass.at(x,y)=sourceOver(ink,lightPass.at(x,y));
            }
        counters.push_back({{"pass","light"},{"id",name},{"written_pixels",shaded},{"blocked_pixels",occludedCount}});
    }
    if (doc.contains("interface")) {
        auto& ui=doc["interface"];
        only(ui,{"file","view","tokens"},"/interface");
        auto path=dependencyPath(root,string(ui.at("file"),"/interface/file"));
        auto view=string(ui.at("view"),"/interface/view");
        Interface layout(path);
        auto tokens=ui.value("tokens",Json::object());
        layout.draw(scene,view,tokens);
        manifest["ui"]=layout.layout(view,size,tokens);
        receipts.push_back({{"path",ui["file"]},{"sha256",hash(readBytes(path))}});
    }
    bundle(output,[&](const Path& out){
        rgbaPng(out/"source.png",base);
        rgbaPng(out/"scene.png",scene);
        rgbaPng(out/"materials.png",map);
        rgbaPng(out/"reflections.png",reflection);
        rgbaPng(out/"light.png",lightPass);
        rgbaPng(out/"shadow.png",shadowPass);
        // QA: silhouette and luminance at native size for readability review (Celeste-style).
        Image silhouette(size.x, size.y), luminance(size.x, size.y);
        for (int y = 0; y < size.y; ++y) for (int x = 0; x < size.x; ++x) {
            Pixel p = scene.at(x, y);
            bool foreground = p.a > 16 && (int(p.r) + int(p.g) + int(p.b)) > 24;
            silhouette.at(x, y) = foreground ? Pixel{255, 255, 255, 255} : Pixel{0, 0, 0, 255};
            uint8_t yv = uint8_t(std::lround(0.2126 * p.r + 0.7152 * p.g + 0.0722 * p.b));
            luminance.at(x, y) = Pixel{yv, yv, yv, p.a ? uint8_t(255) : uint8_t(0)};
        }
        rgbaPng(out/"qa-silhouette.png", silhouette);
        rgbaPng(out/"qa-luminance.png", luminance);
        counters.push_back({{"pass","qa"},{"silhouette","qa-silhouette.png"},{"luminance","qa-luminance.png"}});
        auto crops=doc.value("studies",Json::array());
        list(crops,0,16,"/studies");
        for (size_t i=0;i<crops.size();++i) {
            const auto& study=crops[i];
            only(study,{"label","rect"},"/studies");
            auto box=region(study.at("rect"),size.x,size.y,"/studies/rect");
            auto sample=crop(scene,box.x,box.y,box.w,box.h);
            auto basename="study-"+std::to_string(i);
            rgbaPng(out/(basename+"-1x.png"),sample);
            rgbaPng(out/(basename+"-4x.png"),sample,4);
            studies.push_back({{"label",string(study.at("label"),"/studies/label")},{"rect",study["rect"]},
                               {"native",basename+"-1x.png"},{"nearest",basename+"-4x.png"}});
        }
        manifest["sources"]=receipts;
        manifest["passes"]=counters;
        manifest["studies"]=studies;
        manifest["material_roles"]=Json::array();
        for (auto& material:materials)
            manifest["material_roles"].push_back({{"id",material.id},{"role",material.role},{"debug_color",hex(material.debug)}});
        writeText(out/"scene.json",manifest.dump(2)+"\n");
    });
    return manifest;
}
}
