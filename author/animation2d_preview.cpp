#include "author/animation2d_preview.hpp"
#include "graphics/graphics.hpp"
#include <set>

namespace pixel::author::animation2d {
namespace {
constexpr uint8_t transparent=255;
constexpr Pixel pastTint{92,205,198,104},futureTint{247,139,109,104};
constexpr size_t maxRequested=32;
constexpr size_t maxPreviewPng=512*1024;

Canvas drawPose(const Rig& rig,const Palette& palette,const RigPose& pose) {
    Canvas canvas(transparent);
    rig.draw(canvas,palette,pose,{},false);
    return canvas;
}

void compositeGhost(Image& result,const Canvas& pose,Pixel tint) {
    for(size_t i=0;i<pose.pixels.size();++i)
        if(pose.pixels[i]!=transparent)result.pixels[i]=sourceOver(tint,result.pixels[i]);
}

void compositeCurrent(Image& result,const Canvas& pose,const Palette& palette) {
    for(size_t i=0;i<pose.pixels.size();++i)if(const auto index=pose.pixels[i];index!=transparent) {
        const auto pixel=palette.colors.at(index);
        result.pixels[i]={pixel.r,pixel.g,pixel.b,255};
    }
}

std::string save(const Path& dir,const std::string& file,const Image& pixels) {
    const auto path=dir/file;
    rgbaPng(path,pixels);
    return hash(readBytes(path,maxPreviewPng));
}
}

Json writePreview(const Path& dir,const Rig& rig,const Palette& palette,
                  const std::vector<RigPose>& poses,const std::vector<int>& requested,bool onion) {
    if(requested.size()>maxRequested)
        throw Error("2D preview sample budget exceeded","/preview/frames");
    if(palette.colors.empty()||palette.colors.size()>64)
        throw Error("2D preview requires a native indexed palette","/palette");
    std::set<int> unique;
    for(const int index:requested)
        if(index<0||size_t(index)>=poses.size()||!unique.insert(index).second)
            throw Error("2D preview frame must be an in-range unique index","/preview/frames");

    Json rows=Json::array();
    for(const int index:requested) {
        const auto current=drawPose(rig,palette,poses[index]);
        Image image(width,height);
        compositeCurrent(image,current,palette);
        const auto suffix=std::to_string(index)+".png";
        const auto filename="frame-"+suffix;
        Json row{{"index",index},{"cursor",poses[index].cursor},{"file",filename},
                 {"sha256",save(dir,filename,image)}};
        if(onion) {
            Image ghosts(width,height);
            if(index>0) {
                compositeGhost(ghosts,drawPose(rig,palette,poses[index-1]),pastTint);
                row["previous"]=index-1;
            } else row["previous"]=nullptr;
            if(size_t(index)+1<poses.size()) {
                compositeGhost(ghosts,drawPose(rig,palette,poses[index+1]),futureTint);
                row["next"]=index+1;
            } else row["next"]=nullptr;
            compositeCurrent(ghosts,current,palette);
            const auto onionFile="onion-"+suffix;
            row["onion_file"]=onionFile;
            row["onion_sha256"]=save(dir,onionFile,ghosts);
        }
        rows.push_back(std::move(row));
    }
    return {{"size",{width,height}},{"onion",onion},{"frames",std::move(rows)}};
}
}
