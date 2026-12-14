#include "author/asset.hpp"
#include <set>

namespace pixel::author {
Json importFaithful(const Path& input,const Path& settings,const Path& out) {
    const auto bytes=readBytes(input);
    const auto image=decodePng(bytes);
    const auto spec=readJson(settings);
    only(spec,{"version","id","kind","frames","palette","license","author","scale"},"");
    integer(required(spec,"version",""),2,2,"/version");
    int scale=integer(spec.value("scale",Json(1)),1,4,"/scale");
    const auto original=hash(bytes);
    Json frames=spec.value("frames",Json::array({{{"id","idle"},{"rect",{0,0,image.w,image.h}},
                                                 {"pivot",{0,0}},{"duration",1}}}));
    list(frames,1,128,"/frames");
    Json palette=spec.value("palette",Json::array());
    Json doc{{"version",2},{"id",required(spec,"id","")},{"kind",spec.value("kind",std::string("sprite"))},
             {"palette",palette},{"layers",Json::array({{{"id","source"},{"representation","rgba"}}})},
             {"frames",Json::array()},{"cels",Json::object()},{"rgba_cels",Json::object()},
             {"dependencies",Json::array({{{"path",original+".png"},{"sha256",original}}})},
             {"provenance",{{"decoded_color",pngColorMetadata(bytes)},{"author",spec.value("author",std::string("unknown"))},
                {"license",spec.value("license",std::string("unknown"))},{"source_name",input.filename().string()},
                {"logical_scale",scale}}}};
    if (!palette.empty()) doc["layers"].push_back({{"id","accessory"}});
    Point size{};
    std::set<uint32_t> visible;
    for (auto frame:frames) {
        const auto area=region(required(frame,"rect","/frames"),image.w,image.h,"/frames/rect");
        if (area.w%scale || area.h%scale) throw Error("region is not a whole logical grid","/frames/rect");
        if (!size.x) size={area.w/scale,area.h/scale};
        if (size.x!=area.w/scale || size.y!=area.h/scale || size.x>1024 || size.y>1024 ||
            size_t(size.x)*size.y*frames.size()>768*1024)
            throw Error("RGBA frames must share a bounded logical canvas","/frames/rect");
        Rows rows(size.y);
        for (int y=0;y<size.y;++y) {
            rows[y].reserve(size.x*8);
            for (int x=0;x<size.x;++x) {
                int sx=area.x+x*scale,sy=area.y+y*scale;
                auto c=image.at(sx,sy);
                for (int by=0;by<scale;++by) for (int bx=0;bx<scale;++bx)
                    if (auto pixel=image.at(sx+bx,sy+by); pixel!=c && (pixel.a || c.a))
                        throw Error("source pixels do not replicate at requested scale","/scale");
                rows[y]+=hex(c).substr(1);
                if (c.a) visible.insert((uint32_t(c.r)<<24)|(uint32_t(c.g)<<16)|(uint32_t(c.b)<<8)|c.a);
            }
        }
        auto cell="source:"+std::to_string(doc["frames"].size());
        frame["source_rect"]=frame["rect"];
        frame.erase("rect");
        frame["cels"]={{"source",cell}};
        doc["rgba_cels"][cell]=std::move(rows);
        doc["frames"].push_back(std::move(frame));
    }
    doc["size"]={size.x,size.y};
    Asset asset(std::move(doc));
    Json report{{"version",2},{"asset","asset.json"},{"revision",asset.revision()},
                {"original_sha256",original},{"original",original+".png"},{"visible_rgba_values",visible.size()},
                {"color",asset.doc["provenance"]["decoded_color"]},{"output",out.string()}};
    bundle(out,[&](const Path& tmp){
        writeText(tmp/(original+".png"),std::string_view(reinterpret_cast<const char*>(bytes.data()),bytes.size()));
        writeText(tmp/"asset.json",asset.doc.dump(2)+"\n");
        writeText(tmp/"manifest.json",report.dump(2)+"\n");
    });
    return report;
}
Json compositeAsset(const Asset& asset,const Path& background,const Path& output,Point at,std::string frame) {
    auto image=readPng(background);
    auto overlay=asset.composite(frame.empty()?asset.frames().front():frame);
    compositeOver(image,overlay,at.x,at.y);
    bundle(output,[&](const Path& tmp){rgbaPng(tmp/"composite.png",image);});
    return {{"revision",asset.revision()},{"background_sha256",hash(readBytes(background))},
            {"at",{at.x,at.y}},{"image",(output/"composite.png").string()}};
}
}
