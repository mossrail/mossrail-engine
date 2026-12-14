#pragma once
#include "author/font.hpp"

namespace pixel::author {
class Interface {
public:
    explicit Interface(const Path& file);
    Json layout(std::string_view view,Point viewport,const Json& tokens) const;
    Json interact(std::string_view view,Point viewport,Json tokens,std::string_view input,Point touch) const;
    bool safe(const Json& nodes,Point viewport) const;
    void draw(Image& dest,std::string_view view,const Json& tokens) const;
private:
    struct Skin { Image atlas; int left,top,right,bottom; };
    BitmapFont font;
    std::map<std::string,Pixel> colors;
    std::map<std::string,Skin> skins;
    std::map<std::string,Image> art;
    Json views;
    std::array<int,4> margins{};
};
}
