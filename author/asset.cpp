#include "author/asset.hpp"
#include <algorithm>
#include <set>

namespace pixel::author {
namespace {
const Json& named(const Json& array,std::string_view id,std::string_view path) {
    for (const auto& item:array) if (item.at("id")==id) return item;
    throw Error("unknown id: "+std::string(id),std::string(path),std::string(id));
}
void id(std::set<std::string>& ids,const Json& object,std::string_view path) {
    auto name=string(required(object,"id",path),path);
    if (name.size()>80 || name.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_.:")!=std::string::npos ||
        !ids.insert(name).second) throw Error("invalid or duplicate id: "+name,std::string(path),name);
}
void bitmap(const Json& value,Point size,std::string_view alphabet,std::string_view path) {
    list(value,size.y,size.y,path);
    for (int y=0;y<size.y;++y) {
        auto row=string(value[y],path);
        if (int(row.size())!=size.x || row.find_first_not_of(alphabet)!=std::string::npos)
            throw Error("invalid bitmap row",std::string(path)+"/"+std::to_string(y));
    }
}
bool allows(const Json& node,int x,int y) {
    return node.value("visible",true) && (!node.contains("mask") || node["mask"][y].get_ref<const std::string&>()[x]=='#');
}
}
Region region(const Json& value,int w,int h,std::string_view path) {
    list(value,4,4,path);
    Region r{integer(value[0],0,w-1,path),integer(value[1],0,h-1,path),
             integer(value[2],1,w,path),integer(value[3],1,h,path)};
    if (r.x+r.w>w || r.y+r.h>h) throw Error("region exceeds bounds",std::string(path));
    return r;
}
Asset::Asset(Json value) : doc(std::move(value)) {
    only(doc,{"version","id","kind","size","palette","layers","groups","cels","frames","dependencies","history",
              "safe_region","reduced_motion","provenance","rgba_cels"},"");
    const int version=integer(required(doc,"version",""),1,2,"/version");
    if (version==1 && doc.contains("rgba_cels")) throw Error("RGBA layers require v2","/version");
    std::set<std::string> assetNames;
    id(assetNames,doc,"/id");
    auto kind=doc.value("kind",std::string("sprite"));
    if (kind!="sprite" && kind!="icon" && kind!="logo") throw Error("unknown asset kind","/kind");
    size=point(required(doc,"size",""),"/size");
    if (size.x<1 || size.y<1 || size.x>(version==1?128:1024) || size.y>(version==1?128:1024)) throw Error("asset outside canvas size budget","/size");
    auto& colors=required(doc,"palette","");
    list(colors,version==1?1:0,64,"/palette");
    for (const auto& entry:colors) {
        auto c=color(string(entry,"/palette"));
        if (!c.a || std::ranges::find(palette,c)!=palette.end()) throw Error("duplicate or fully transparent palette entry","/palette");
        palette.push_back(c);
    }
    if (doc.contains("safe_region")) region(doc["safe_region"],size.x,size.y,"/safe_region");
    Json groups=doc.value("groups",Json::array());
    list(groups,0,32,"/groups");
    std::set<std::string> groupIds,layerIds,frameIds,rgbaLayers;
    for (const auto& group:groups) {
        only(group,{"id","visible","mask"},"/groups");
        id(groupIds,group,"/groups");
        group.value("visible",true);
        if (group.contains("mask")) bitmap(group["mask"],size,".#","/groups/mask");
    }
    const auto& layers=required(doc,"layers","");
    list(layers,1,32,"/layers");
    for (const auto& layer:layers) {
        only(layer,{"id","group","visible","mask","representation"},"/layers");
        auto representation=layer.value("representation",std::string("indexed"));
        if (representation=="rgba" && version==2) rgbaLayers.insert(layer.at("id").get<std::string>());
        else if (representation!="indexed") throw Error("layer format unavailable","/layers/representation");
        id(layerIds,layer,"/layers");
        layer.value("visible",true);
        if (layer.contains("group") && !groupIds.contains(string(layer["group"],"/layers/group")))
            throw Error("unknown group","/layers/group");
        if (layer.contains("mask")) bitmap(layer["mask"],size,".#","/layers/mask");
    }
    const auto& cels=required(doc,"cels","");
    if (!cels.is_object() || cels.size()>512 || cels.size()*size.x*size.y>4*1024*1024)
        throw Error("cel storage outside budget","/cels");
    auto allowed="."+std::string(indices.substr(0,palette.size()));
    for (const auto& [name,rows]:cels.items()) {
        if (name.empty() || name.size()>96 || name.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_.:")!=std::string::npos)
            throw Error("invalid cel id","/cels");
        bitmap(rows,size,allowed,"/cels/"+name);
    }
    static const Json noCels=Json::object();
    const auto& rgba=doc.contains("rgba_cels")?doc.at("rgba_cels"):noCels;
    if (!rgba.is_object() || rgba.size()*size.x*size.y>768*1024) throw Error("RGBA cels exceed storage budget","/rgba_cels");
    for (const auto& [name,rows]:rgba.items()) bitmap(rows,{size.x*8,size.y},"0123456789abcdefABCDEF","/rgba_cels/"+name);
    const auto& frames=required(doc,"frames","");
    list(frames,1,128,"/frames");
    for (const auto& f:frames) {
        only(f,{"id","cels","pivot","hitbox","duration","view","state","anchors","events","source_rect","variant"},"/frames");
        id(frameIds,f,"/frames");
        auto pivot=point(required(f,"pivot","/frames"),"/frames/pivot");
        if (pivot.x<0 || pivot.x>=size.x || pivot.y<0 || pivot.y>=size.y) throw Error("pivot outside frame","/frames/pivot");
        integer(required(f,"duration","/frames"),1,3600,"/frames/duration");
        if (f.contains("hitbox")) {
            const auto& h=f["hitbox"];
            list(h,4,4,"/frames/hitbox");
            for (int i=0;i<4;++i) integer(h[i],i<2?-128:1,128,"/frames/hitbox");
        }
        if (f.contains("anchors")) {
            if (!f["anchors"].is_object() || f["anchors"].size()>32) throw Error("invalid anchors","/frames/anchors");
            for (const auto& [name,coord]:f["anchors"].items()) point(coord,"/frames/anchors/"+name);
        }
        if (f.contains("events")) {
            list(f["events"],0,32,"/frames/events");
            for (const auto& event:f["events"]) {
                only(event,{"tick","type","data"},"/frames/events");
                integer(required(event,"tick","/frames/events"),0,f["duration"].get<int>()-1,"/frames/events/tick");
                string(required(event,"type","/frames/events"),"/frames/events/type");
            }
        }
        const auto& references=required(f,"cels","/frames");
        if (!references.is_object()) throw Error("expected layer/cel mapping","/frames/cels");
        for (const auto& [layer,entry]:references.items())
            if (!layerIds.contains(layer) || !(rgbaLayers.contains(layer)?rgba:cels).contains(string(entry,"/frames/cels")))
                throw Error("missing layer or cel","/frames/cels/"+layer);
    }
    if (doc.contains("reduced_motion")) named(frames,string(doc["reduced_motion"],"/reduced_motion"),"/frames");
    if (doc.contains("dependencies")) list(doc["dependencies"],0,64,"/dependencies");
    if (doc.contains("history")) list(doc["history"],0,128,"/history");
}
Asset loadAsset(const Path& path) { return Asset(readJson(path)); }
std::string Asset::revision() const { return hash(doc.dump()); }
const Json& Asset::frame(std::string_view name) const { return named(doc["frames"],name,"/frames"); }
const Json& Asset::layer(std::string_view name) const { return named(doc["layers"],name,"/layers"); }
Rows Asset::cel(std::string_view frameId,std::string_view layerId) const {
    layer(layerId);
    const auto& cells=frame(frameId)["cels"];
    if (!cells.contains(layerId)) return Rows(size.y,std::string(size.x,'.'));
    return doc["cels"][cells.at(layerId).get<std::string>()].get<Rows>();
}
std::vector<std::string> Asset::frames() const {
    std::vector<std::string> result;
    for (const auto& f:doc["frames"]) result.push_back(f["id"].get<std::string>());
    return result;
}
Image Asset::composite(std::string_view frameId) const {
    Image result(size.x,size.y);
    for (const auto& layer:doc["layers"]) {
        const Json* group=nullptr;
        if (layer.contains("group")) group=&named(doc["groups"],layer["group"].get<std::string>(),"/groups");
        auto name=layer["id"].get<std::string>();
        const auto& references=frame(frameId)["cels"];
        if (!references.contains(name)) continue;
        bool rich=layer.value("representation",std::string("indexed"))=="rgba";
        const auto& rows=doc.at(rich?"rgba_cels":"cels").at(references.at(name).get<std::string>());
        for (int y=0;y<size.y;++y) {
            auto& row=rows[y].get_ref<const std::string&>();
            for (int x=0;x<size.x;++x) {
                if (!allows(layer,x,y) || (group && !allows(*group,x,y))) continue;
                Pixel foreground;
                if (rich) foreground=color("#"+row.substr(x*8,8));
                else if (int index=colorIndex(row[x]); index>=0) foreground=palette[index];
                result.at(x,y)=sourceOver(foreground,result.at(x,y));
            }
        }
    }
    return result;
}
Json inspect(const Asset& a) {
    Json frames=Json::array();
    for (auto& f:a.doc["frames"]) {
        auto image=a.composite(f["id"].get<std::string>());
        Bytes rgba;
        for (auto c:image.pixels) rgba.insert(rgba.end(),{c.r,c.g,c.b,c.a});
        Json entry=f;
        entry["rgba_sha256"]=hash(rgba);
        frames.push_back(std::move(entry));
    }
    return {{"version",a.doc["version"]},{"id",a.doc["id"]},{"kind",a.doc.value("kind",std::string("sprite"))},
            {"revision",a.revision()},{"size",a.doc["size"]},{"palette",a.doc["palette"]},{"layers",a.doc["layers"]},
            {"frames",frames},{"dependencies",a.doc.value("dependencies",Json::array())},
            {"history",a.doc.value("history",Json::array())},{"provenance",a.doc.value("provenance",Json::object())}};
}
Sprite indexedSprite(const Asset& a,const Palette& target) {
    Sprite sprite;
    bool first=true;
    for (const auto& f:a.doc["frames"]) {
        auto at=point(f["pivot"],"/frames/pivot");
        const auto& hit=required(f,"hitbox","/frames");
        if (first) {
            sprite.pivot=at;
            sprite.hitbox={hit[0].get<double>(),hit[1].get<double>(),hit[2].get<double>(),hit[3].get<double>()};
            first=false;
        } else if (at.x!=sprite.pivot.x || at.y!=sprite.pivot.y || hit!=a.doc["frames"][0]["hitbox"])
            throw Error("runtime sprite poses require matching pivots and hitboxes","/frames");
        auto image=a.composite(f["id"].get<std::string>());
        Rows pixels(image.h,std::string(image.w,'.'));
        for (int y=0;y<image.h;++y) for (int x=0;x<image.w;++x) {
            auto c=image.at(x,y);
            if (!c.a) continue;
            auto match=std::ranges::find(target.colors,Rgb{c.r,c.g,c.b});
            if (c.a!=255 || match==target.colors.end())
                throw Error("composited pixel cannot be represented by game's active palette","/palette",a.doc["id"].get<std::string>());
            pixels[y][x]=indices[match-target.colors.begin()];
        }
        sprite.frames.push_back({std::move(pixels),f["duration"].get<int>()});
    }
    return sprite;
}
}
