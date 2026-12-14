#include "author/asset.hpp"
#include <algorithm>
#include <cmath>
#include <map>
#include <set>

namespace pixel::author {
namespace {
double srgb(uint8_t c) {
    double n=c/255.;
    return n<=.04045?n/12.92:std::pow((n+.055)/1.055,2.4);
}
double luminance(Pixel c) {return .2126*srgb(c.r)+.7152*srgb(c.g)+.0722*srgb(c.b);}
double contrast(Pixel a,Pixel b) {
    double la=luminance(a),lb=luminance(b);
    return (std::max(la,lb)+.05)/(std::min(la,lb)+.05);
}
double hue(Pixel p) {
    double max=std::max({p.r,p.g,p.b}),min=std::min({p.r,p.g,p.b}),span=max-min;
    if (span<max*.17 || span<10) return -1;
    double h=max==p.r?(p.g-p.b)/span:max==p.g?2+(p.b-p.r)/span:4+(p.r-p.g)/span;
    return std::fmod(h*60+360,360.);
}
Json repetitions(const Image& image,Region sample) {
    int busy=0,repeated=0;
    std::map<std::string,int> counts;
    for (int y=sample.y;y+16<=sample.y+sample.h;y+=16) for (int x=sample.x;x+16<=sample.x+sample.w;x+=16) {
        Bytes bytes;
        std::set<Pixel> inks;
        for (int py=y;py<y+16;++py) for (int px=x;px<x+16;++px) {
            auto c=image.at(px,py);
            inks.insert(c);
            bytes.insert(bytes.end(),{c.r,c.g,c.b,c.a});
        }
        if (inks.size()<4) continue;
        ++busy;
        if (++counts[hash(bytes)]>1) ++repeated;
    }
    return {{"busy_blocks",busy},{"extra_copies",repeated},{"fraction",busy?double(repeated)/busy:0.}};
}
}
Json checkDirection(const Path& input) {
    auto doc=readJson(input);
    only(doc,{"version","project","identity","references","checks","scenes"},"");
    integer(required(doc,"version",""),1,1,"/version");
    auto id=string(required(doc,"project",""),"/project");
    auto identity=required(doc,"identity","");
    only(identity,{"setting","motifs","avoid","readability"},"/identity");
    string(required(identity,"setting","/identity"),"/identity/setting");
    string(required(identity,"readability","/identity"),"/identity/readability");
    list(required(identity,"motifs","/identity"),3,12,"/identity/motifs");
    list(required(identity,"avoid","/identity"),1,12,"/identity/avoid");
    auto refs=required(doc,"references","");
    list(refs,3,32,"/references");
    for (auto& ref:refs) {
        only(ref,{"source","takeaway"},"/references");
        string(ref.at("takeaway"),"/references/takeaway");
        if (!string(ref.at("source"),"/references/source").starts_with("https://")) throw Error("source link must be HTTPS","/references/source");
    }
    Json result{{"version",1},{"project",id},{"contract",hash(doc.dump())},{"status","ready_for_review"},
                {"identity",identity},{"screens",Json::array()},{"diagnostics",Json::array()}};
    auto fail=[&](std::string code,std::string scene,std::string field,double value,double limit,std::string remedy) {
        result["status"]="failed";
        result["diagnostics"].push_back({{"code",code},{"severity","error"},{"scene",scene},{"field",field},
                                         {"value",value},{"limit",limit},{"action",remedy}});
    };
    const auto& checks=required(doc,"checks","");
    only(checks,{"ui_contrast"},"/checks");
    const auto& labels=required(checks,"ui_contrast","/checks");
    list(labels,1,16,"/checks/ui_contrast");
    result["contrast"]=Json::array();
    for (const auto& label:labels) {
        only(label,{"name","ink","paper","minimum"},"/checks/ui_contrast");
        double pass=real(label.at("minimum"),1,21,"/checks/ui_contrast/minimum");
        double measured=contrast(color(label.at("ink").get<std::string>()),color(label.at("paper").get<std::string>()));
        auto name=string(label.at("name"),"/checks/ui_contrast/name");
        result["contrast"].push_back({{"name",name},{"ratio",measured},{"minimum",pass}});
        if (measured<pass) fail("ui_contrast",name,"/checks/ui_contrast",measured,pass,"Increase ink/paper luminance separation.");
    }
    const auto& scenes=required(doc,"scenes","");
    list(scenes,2,16,"/scenes");
    std::set<std::string> landmarks,ids;
    std::set<std::vector<std::string>> priorPalettes;
    for (const auto& scene:scenes) {
        only(scene,{"id","frame","landmark","materials","focus","quiet","quiet_max_edges","scan","max_repeat","avoid_hue"},"/scenes");
        auto name=string(scene.at("id"),"/scenes/id");
        if (!ids.insert(name).second) throw Error("duplicate scene contract","/scenes/id",name);
        auto root=input.parent_path();
        auto png=dependencyPath(root,scene.at("frame").get<std::string>());
        auto bytes=readBytes(png);
        auto image=decodePng(bytes);
        auto landmark=hash(readBytes(dependencyPath(root,scene.at("landmark").get<std::string>())));
        if (!landmarks.insert(landmark).second)
            fail("shared_landmark",name,"/scenes/landmark",1,0,"Author a distinct focal prop for this scene.");
        const auto& materials=required(scene,"materials","/scenes");
        only(materials,{"ground","foliage","structure","accent"},"/scenes/materials");
        std::vector<std::string> tokens;
        for (auto key:{"ground","foliage","structure","accent"}) tokens.push_back(hex(color(string(materials.at(key),"/scenes/materials"))));
        if (std::set(tokens.begin(),tokens.end()).size()!=4 || !priorPalettes.insert(tokens).second)
            fail("material_roles",name,"/scenes/materials",1,0,"Assign distinct swatches to material roles and this scene.");
        auto focus=string(scene.at("focus"),"/scenes/focus");
        auto quiet=region(scene.at("quiet"),image.w,image.h,"/scenes/quiet");
        auto scan=region(scene.at("scan"),image.w,image.h,"/scenes/scan");
        std::set<Pixel> swatches;
        for (int y=quiet.y;y<quiet.y+quiet.h;++y) for (int x=quiet.x;x<quiet.x+quiet.w;++x) swatches.insert(image.at(x,y));
        auto light=[](Pixel p){return .2126*p.r+.7152*p.g+.0722*p.b;};
        int edges=0,adjacent=0;
        for (int y=quiet.y+1;y<quiet.y+quiet.h;++y) for (int x=quiet.x+1;x<quiet.x+quiet.w;++x) {
            edges+=std::abs(light(image.at(x,y))-light(image.at(x-1,y)))>12;
            edges+=std::abs(light(image.at(x,y))-light(image.at(x,y-1)))>12;
            adjacent+=2;
        }
        double edgeFraction=adjacent?double(edges)/adjacent:0;
        double edgeLimit=real(scene.at("quiet_max_edges"),0,1,"/scenes/quiet_max_edges");
        if (edgeFraction>edgeLimit)
            fail("rest_area_too_busy",name,"/scenes/quiet",edgeFraction,edgeLimit,"Reduce high-frequency edges in the authored rest area.");
        double maxRepeat=real(scene.at("max_repeat"),0,1,"/scenes/max_repeat");
        auto audit=repetitions(image,scan);
        if (audit["fraction"].get<double>()>maxRepeat)
            fail("busy_tile_repeat",name,"/scenes/scan",audit["fraction"],maxRepeat,"Vary occupied clusters or leave quiet terrain between details.");
        const auto& hueRule=scene.at("avoid_hue");
        list(hueRule,3,3,"/scenes/avoid_hue");
        double start=real(hueRule[0],0,360,"/scenes/avoid_hue"),end=real(hueRule[1],start,360,"/scenes/avoid_hue"),
               limit=real(hueRule[2],0,1,"/scenes/avoid_hue");
        size_t count=0,visible=0;
        for (auto px:image.pixels) if (px.a) {++visible;auto h=hue(px);count+=h>=start&&h<end;}
        if (!visible) throw Error("scene has no visible pixels","/scenes/frame",name);
        double fraction=double(count)/visible;
        if (fraction>limit) fail("out_of_brief_hue",name,"/scenes/avoid_hue",fraction,limit,"Replace large background patches outside the scene color script.");
        result["screens"].push_back({{"id",name},{"frame_sha256",hash(bytes)},{"landmark_sha256",landmark},
                                     {"focus",focus},{"quiet_rect",scene["quiet"]},{"quiet_swatches",swatches.size()},{"quiet_edge_fraction",edgeFraction},
                                     {"repeated_details",audit},{"hue_fraction",fraction}});
    }
    return result;
}
}
