#pragma once
#include "author/io.hpp"
#include "graphics/graphics.hpp"

namespace pixel::author {
struct Region { int x{},y{},w{},h{}; };
Region region(const Json& value,int width,int height,std::string_view path);
using Rows = std::vector<std::string>;
struct Asset {
    Json doc;
    std::vector<Pixel> palette;
    Point size;
    explicit Asset(Json value);
    std::string revision() const;
    const Json& frame(std::string_view id) const;
    const Json& layer(std::string_view id) const;
    Rows cel(std::string_view frameId,std::string_view layerId) const;
    std::vector<std::string> frames() const;
    Image composite(std::string_view frameId) const;
};
Asset loadAsset(const Path& path);
Json inspect(const Asset& asset);
Json importAsset(const Path& image,const Path& settings,const Path& out,bool preview);
Json importFaithful(const Path& input,const Path& settings,const Path& out);
Json compositeAsset(const Asset& asset,const Path& background,const Path& output,Point at,std::string frame);
Json patchAsset(const Asset& asset,const Json& patch,const Path& out,bool dryRun);
Json renderAsset(const Asset& asset,const Path& out,bool reducedMotion = false);
Json diffAsset(const Asset& before,const Asset& after,const Path& out);
Json reviewAsset(const Asset& asset,const Path& out);
Json reviewStyle(const Path& file,const Path& out);
Json checkDirection(const Path& input);
Sprite indexedSprite(const Asset& asset,const Palette& target);
}
