#include "author/quality.hpp"
#include "author/asset.hpp"
#include "author/rig.hpp"
#include "graphics/graphics.hpp"
#include <algorithm>
#include <cmath>
#include <set>
#include <tuple>

namespace pixel::author {
namespace {
Image image(const Path& root,const Json& file,std::string_view pointer) {
    auto path=dependencyPath(root,string(file,pointer));
    if (path.extension()==".json") {
        auto asset=loadAsset(path);
        return asset.composite(asset.frames().front());
    }
    return readPng(path);
}
Region bounds(const Image& img) {
    int x0=img.w,y0=img.h,x1=-1,y1=-1;
    for (int y=0;y<img.h;++y) for (int x=0;x<img.w;++x) if (img.at(x,y).a>=128) {
        x0=std::min(x0,x);y0=std::min(y0,y);x1=std::max(x1,x);y1=std::max(y1,y);
    }
    if (x1<0) throw Error("review image has no opaque silhouette");
    return {x0,y0,x1-x0+1,y1-y0+1};
}
}
double silhouetteDistance(const Image& a,const Image& b) {
    auto left=bounds(a),right=bounds(b);
    int total=0,different=0;
    for (int y=0;y<std::max(left.h,right.h);++y) for (int x=0;x<std::max(left.w,right.w);++x) {
        bool p=x<left.w && y<left.h && a.at(x+left.x,y+left.y).a>=128;
        bool q=x<right.w && y<right.h && b.at(x+right.x,y+right.y).a>=128;
        total+=p||q;
        different+=p!=q;
    }
    return double(different)/total;
}
namespace {
Image silhouette(Image source,Pixel color={245,242,223,255}) {
    for (auto& p:source.pixels) {
        auto alpha=p.a;
        p=color;
        p.a=alpha;
    }
    return source;
}
void note(const Json& body,std::string_view field,std::string_view pointer) {
    if (string(body.at(field),pointer).size()<8) throw Error("describe the authored decision",std::string(pointer));
}
}
Json reviewChoices(const Path& input,const Path& output) {
    const auto spec=readJson(input);
    only(spec,{"version","brief","variants","comparison_masks","minimum_distance"},"");
    integer(spec.at("version"),1,1,"/version");
    const auto& brief=spec.at("brief");
    only(brief,{"audience","intent","reference_notes"},"/brief");
    for (auto key:{"audience","intent","reference_notes"}) note(brief,key,"/brief");
    const auto& variants=spec.at("variants");
    list(variants,3,3,"/variants");
    auto floor=real(spec.value("minimum_distance",Json(.12)),.02,.80,"/minimum_distance");
    struct Choice {std::string id,key; Image art,mask;Json proof;};
    std::vector<Choice> choices;
    std::set<std::string> ids,decisions;
    for (auto& v:variants) {
        only(v,{"id","image","mask","decisions","provenance"},"/variants");
        auto id=string(v.at("id"),"/variants/id");
        if (id.empty() || !ids.insert(id).second) throw Error("duplicate or empty choice id","/variants/id");
        list(v.at("decisions"),2,2,"/variants/decisions");
        for (const auto& d:v["decisions"]) {
            auto decision=string(d,"/variants/decisions");
            if (decision.size()<8 || !decisions.insert(decision).second)
                throw Error("identify two unique structural decisions per alternative","/variants/decisions",id);
        }
        auto p=v.at("provenance");
        only(p,{"author","origin","license","source","reviewed_by"},"/variants/provenance");
        for (auto k:{"author","origin","license","source","reviewed_by"})
            if (string(p.at(k),"/variants/provenance").empty()) throw Error("missing provenance value","/variants/provenance",id);
        auto license=p.at("license").get<std::string>();
        static const std::set<std::string> licenses{"CC0-1.0","CC-BY-4.0","CC-BY-SA-4.0","MIT","BSD-2-Clause","BSD-3-Clause","OFL-1.1","LicenseRef-Project-Owned"};
        if (!licenses.contains(license)) throw Error("provenance policy rejects this asset license","/variants/provenance/license",id);
        auto art=image(input.parent_path(),v.at("image"),"/variants/image");
        auto mask=v.contains("mask")?image(input.parent_path(),v["mask"],"/variants/mask"):art;
        if (mask.w!=art.w || mask.h!=art.h) throw Error("art and mask must share a native canvas","/variants/mask",id);
        if (art.w>640||art.h>640) throw Error("review exceeds 640 × 640","/variants/image",id);
        auto key=hash(std::span<const uint8_t>(reinterpret_cast<const uint8_t*>(art.pixels.data()),art.pixels.size()*sizeof(Pixel)));
        choices.push_back({id,key,std::move(art),std::move(mask),v});
    }
    std::ranges::sort(choices,[](const Choice& a,const Choice& b){return std::tie(a.key,a.id)<std::tie(b.key,b.id);});
    auto comparisons=spec.value("comparison_masks",Json::array());
    list(comparisons,0,16,"/comparison_masks");
    Json report{{"version",1},{"status","passed"},{"pairs",Json::array()},{"defects",Json::array()}};
    Json sealed=Json::object();
    bundle(output,[&](const Path& dir){
        for (size_t i=0;i<choices.size();++i) {
            auto& a=choices[i];
            auto label=std::string(1,'A'+i);
            sealed[label]=a.proof;
            rgbaPng(dir/(label+".png"),a.art);
            rgbaPng(dir/(label+"-shape.png"),silhouette(a.mask));
            for (const auto& known:comparisons) {
                auto ref=image(input.parent_path(),known,"/comparison_masks");
                double dist=silhouetteDistance(a.mask,ref);
                if (dist<floor) report["defects"].push_back({{"code","reference_shape_too_close"},{"variant",label},{"frame",0},{"distance",dist}});
            }
            for (size_t j=i+1;j<choices.size();++j) {
                auto& b=choices[j];
                if (a.art.w!=b.art.w || a.art.h!=b.art.h) throw Error("A/B previews need identical native sizes","/variants/image");
                std::string pair{char('A'+i),char('A'+j)};
                const double dist=silhouetteDistance(a.mask,b.mask);
                Image diff(a.art.w,a.art.h);
                Json sites=Json::array();
                for (int y=0;y<a.art.h;++y) for (int x=0;x<a.art.w;++x) if (a.art.at(x,y)!=b.art.at(x,y)) {
                    diff.at(x,y)={253,112,81,255};
                    if (sites.size()<32) sites.push_back({x,y});
                }
                if (dist<floor) {
                    auto at=bounds(a.mask);
                    report["defects"].push_back({{"code","insufficient_structural_distance"},{"pair",pair},{"frame",0},{"at",{at.x,at.y}}});
                }
                rgbaPng(dir/(pair+"-diff.png"),diff);
                report["pairs"].push_back({{"pair",pair},{"silhouette_distance",dist},{"changed_sites",sites}});
            }
        }
        if (!report["defects"].empty()) report["status"]="failed";
        writeText(dir/"review.json",report.dump(2)+"\n");
        writeText(dir/"reveal-key.json",sealed.dump(2)+"\n");
    });
    return report;
}
Json reviewCharacter(const Path& input,const Path& output) {
    auto doc=readJson(input);
    only(doc,{"version","rig","clip","palette","views","marks","origin","travel","contacts","ticks"},"");
    integer(doc.at("version"),1,1,"/version");
    const auto root=input.parent_path();
    Rig rig(dependencyPath(root,string(doc.at("rig"),"/rig")));
    auto clip=string(doc.at("clip"),"/clip");
    auto duration=rig.clip(clip).at("ticks").get<int>();
    int ticks=integer(doc.value("ticks",Json(duration)),2,180,"/ticks");
    Palette palette;
    auto table=doc.at("palette");
    list(table,2,64,"/palette");
    for (const auto& entry:table) {
        auto c=color(string(entry,"/palette"));
        if (c.a!=255) throw Error("rig review palette colors must be opaque","/palette");
        palette.colors.push_back({c.r,c.g,c.b});
    }
    palette.build();
    auto origin=point(doc.at("origin"),"/origin");
    auto travel=point(doc.value("travel",Json({0,0})),"/travel");
    const auto& views=doc.at("views");
    only(views,{"front","side","back"},"/views");
    const auto& marks=doc.at("marks");
    list(marks,2,8,"/marks");
    for (auto& mark:marks) if (string(mark,"/marks").size()<8) throw Error("describe the silhouette or proportion mark","/marks");
    const auto& contacts=doc.at("contacts");
    list(contacts,1,16,"/contacts");
    Json report{{"version",1},{"status","passed"},{"defects",Json::array()},{"contacts",Json::array()},{"scale",Json::array()},{"marks",marks}};
    bundle(output,[&](const Path& dir){
        for (auto v:{"front","side","back"}) {
            auto img=image(root,views.at(v),"/views");
            auto shape=bounds(img);
            report["scale"].push_back({{"view",v},{"opaque_bounds",{shape.x,shape.y,shape.w,shape.h}},{"native",{img.w,img.h}}});
            rgbaPng(dir/(std::string(v)+".png"),img);
            rgbaPng(dir/(std::string(v)+"-shape.png"),silhouette(img));
        }
        std::vector<RigPose> poses;
        Image onion(width,height);
        for (int tick=0;tick<ticks;++tick) {
            auto t=double(tick)/(ticks-1);
            poses.push_back(rig.pose(clip,tick,{origin.x+t*travel.x,origin.y+t*travel.y}));
            Canvas canvas(255);
            rig.draw(canvas,palette,poses.back(),{},false);
            Image img(width,height);
            for (size_t i=0;i<canvas.pixels.size();++i) {
                if (auto p=canvas.pixels[i];p!=255) {
                    auto c=palette.colors[p];
                    img.pixels[i]={c.r,c.g,c.b,255};
                    if (tick==0 || tick==ticks/2 || tick==ticks-1)
                        onion.pixels[i]=sourceOver(tick==ticks/2?Pixel{250,229,158,210}:tick==0?Pixel{97,209,185,150}:Pixel{246,126,92,150},onion.pixels[i]);
                }
            }
            rgbaPng(dir/("pose-"+std::to_string(tick)+".png"),img);
        }
        for (const auto& lock:contacts) {
            only(lock,{"anchor","from","until","tolerance","support_travel"},"/contacts");
            auto anchor=string(lock.at("anchor"),"/contacts/anchor");
            int start=integer(lock.at("from"),0,ticks-2,"/contacts/from");
            int end=integer(lock.at("until"),start+1,ticks-1,"/contacts/until");
            auto tolerance=real(lock.value("tolerance",Json(1)),0,8,"/contacts/tolerance");
            auto support=point(lock.value("support_travel",Json({0,0})),"/contacts/support_travel");
            auto rest=rig.anchor(poses[start],anchor);
            double worst=0;
            for (int tick=start;tick<=end;++tick) {
                auto p=rig.anchor(poses[tick],anchor);
                double t=double(tick-start)/(end-start);
                auto slip=std::hypot(p.x-rest.x-t*support.x,p.y-rest.y-t*support.y);
                worst=std::max(worst,slip);
                if (slip>tolerance)
                    report["defects"].push_back({{"code","contact_sliding"},{"anchor",anchor},{"frame",tick},{"at",{p.x,p.y}},{"pixels",slip}});
            }
            report["contacts"].push_back({{"anchor",anchor},{"max_slip",worst},{"tolerance",tolerance}});
        }
        rgbaPng(dir/"onion.png",onion);
        if (!report["defects"].empty()) report["status"]="failed";
        writeText(dir/"review.json",report.dump(2)+"\n");
    });
    return report;
}
Json exportBrand(const Path& input,const Path& output) {
    auto doc=readJson(input);
    only(doc,{"version","logo","small","icons","light","dark","cover"},"");
    integer(doc.at("version"),1,1,"/version");
    const auto root=input.parent_path();
    auto logo=image(root,doc.at("logo"),"/logo");
    auto small=image(root,doc.at("small"),"/small");
    if (small.h!=24 || small.w>128 || logo.w>640 || logo.h>320)
        throw Error("provide a purpose-drawn 24 px mark and a logo up to 640 × 320","/small");
    bounds(logo);
    bounds(small);
    auto light=color(doc.value("light",std::string("#fff8e5"))),dark=color(doc.value("dark",std::string("#20271f")));
    auto icons=doc.at("icons");
    if (!icons.is_object() || icons.empty() || icons.size()>32) throw Error("1–32 icons expected","/icons");
    Image atlas(24*std::min<size_t>(icons.size(),8),24*((icons.size()+7)/8));
    Json report{{"native",{logo.w,logo.h}},{"mark_24",{small.w,small.h}},{"icons",Json::object()}};
    size_t n=0;
    for (const auto& [name,path]:icons.items()) {
        auto icon=image(root,path,"/icons");
        if (icon.w>24||icon.h>24) throw Error("icon exceeds 24 px cell","/icons",name);
        int x=(n%8)*24,y=(n/8)*24;
        int left=x+(24-icon.w)/2,top=y+(24-icon.h)/2;
        blit(atlas,icon,left,top);
        report["icons"][name]={left,top,icon.w,icon.h};
        ++n;
    }
    bundle(output,[&](const Path& out){
        if (doc.contains("cover")) {
            const auto& cover=doc["cover"];
            only(cover,{"image","at","scale"},"/cover");
            auto page=image(root,cover.at("image"),"/cover/image");
            auto at=point(cover.at("at"),"/cover/at");
            int factor=integer(cover.value("scale",Json(1)),1,4,"/cover/scale");
            if (at.x<0 || at.y<0 || at.x+logo.w*factor>page.w || at.y+logo.h*factor>page.h)
                throw Error("logo exceeds the authored cover safe area","/cover/at");
            for (int y=0;y<logo.h*factor;++y) for (int x=0;x<logo.w*factor;++x) {
                auto& under=page.at(at.x+x,at.y+y);
                under=sourceOver(logo.at(x/factor,y/factor),under);
            }
            rgbaPng(out/"cover.png",page);
            report["cover"]={{"file","cover.png"},{"size",{page.w,page.h}},{"logo_at",{at.x,at.y}},{"scale",factor}};
        }
        rgbaPng(out/"logo-1x.png",logo);
        rgbaPng(out/"logo-4x.png",logo,4);
        rgbaPng(out/"mark-24.png",small);
        rgbaPng(out/"icons.png",atlas);
        rgbaPng(out/"logo-mono.png",silhouette(logo,{0,0,0,255}));
        rgbaPng(out/"logo-mono-light.png",silhouette(logo,{255,255,255,255}));
        for (auto [name,tone]:std::array<std::pair<std::string_view,Pixel>,2>{{{"light",light},{"dark",dark}}}) {
            Image img(logo.w+12,logo.h+12);
            std::ranges::fill(img.pixels,tone);
            compositeOver(img,logo,6,6);
            rgbaPng(out/("logo-"+std::string(name)+".png"),img);
        }
        writeText(out/"brand.json",report.dump(2)+"\n");
    });
    return report;
}
}
