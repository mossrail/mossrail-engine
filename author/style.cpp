#include "author/asset.hpp"
#include "author/font.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>

namespace pixel::author {
Json reviewStyle(const Path& file,const Path& out) {
    auto spec=readJson(file);
    only(spec,{"version","sample","font","icons","art","profile"},"");
    integer(required(spec,"version",""),1,1,"/version");
    auto root=file.parent_path();
    auto text=string(required(spec,"sample",""),"/sample");
    if (characterCount(text)>120) throw Error("style text too long","/sample");
    BitmapFont font(dependencyPath(root,string(required(spec,"font",""),"/font")));
    const auto& icons=required(spec,"icons","");
    const auto& art=required(spec,"art","");
    list(icons,1,12,"/icons");list(art,1,12,"/art");
    auto load=[&](const Json& path){return loadAsset(dependencyPath(root,string(path,"/asset")));};
    std::vector<Asset> collection;
    for (const auto& path:icons) collection.push_back(load(path));
    Json report{{"version",1},{"output",out.string()},{"sample",text},{"icons",Json::array()},
                {"art",Json::array()},{"profile",spec.value("profile",Json::object())},
                {"human_review",{{"composition","pending"},{"pixel_art","pending"},{"animation","pending"},{"small_screen","pending"}}}};
    bundle(out,[&](const Path& path){
        int sheetW=std::max(256,int(collection.size())*46+12);
        Image samples(sheetW,152);
        std::ranges::fill(samples.pixels,Pixel{26,34,43,255});
        for (int extent:{24,32,40}) {
            int top=extent==24?8:extent==32?43:88;
            Image family(int(collection.size())*(extent+4),extent);
            for (size_t i=0;i<collection.size();++i) {
                const auto& icon=collection[i];
                auto image=icon.composite(icon.doc.value("reduced_motion",icon.frames().front()));
                double factor=std::min({1.,double(extent)/image.w,double(extent)/image.h});
                int w=std::max(1,int(image.w*factor)),h=std::max(1,int(image.h*factor));
                for (int y=0;y<h;++y) for (int x=0;x<w;++x)
                    family.put(i*(extent+4)+(extent-w)/2+x,(extent-h)/2+y,image.at(x*image.w/w,y*image.h/h));
                if (extent==24) report["icons"].push_back({{"id",icon.doc["id"]},{"revision",icon.revision()}});
            }
            rgbaPng(path/("icons-"+std::to_string(extent)+".png"),family);
            blit(samples,family,8,top);
        }
        Canvas letters(0);
        report["fallback_glyphs"]=font.draw(letters,{6,5},text,1,240,27);
        for (int y=0;y<26;++y) for (int x=0;x<250;++x)
            if (letters.pixels[y*width+x]) samples.put(x+3,129+y,{255,239,206,255});
        rgbaPng(path/"style.png",samples);
        rgbaPng(path/"style-4x.png",samples,4);
        int y=2,number=0;
        Image artwork(288, int(art.size())*42+4);
        for (const auto& entry:art) {
            auto asset=load(entry);
            auto image=asset.composite(asset.frames().front());
            blit(artwork,image,3,y);
            auto name="art-"+std::to_string(number++)+".png";
            rgbaPng(path/name,image);
            report["art"].push_back({{"id",asset.doc["id"]},{"revision",asset.revision()},{"file",name}});
            y+=42;
        }
        rgbaPng(path/"art-1x.png",artwork);
        rgbaPng(path/"art-4x.png",artwork,4);
        writeText(path/"report.json",report.dump(2)+"\n");
    });
    return report;
}
}
