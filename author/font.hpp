#pragma once
#include "author/io.hpp"
#include "graphics/graphics.hpp"
#include <map>

namespace pixel::author {
class BitmapFont {
public:
    explicit BitmapFont(const Path& file);
    int draw(Canvas& screen,Point at,std::string_view text,int ink,int maxWidth,int maxHeight) const;
    int measure(std::string_view text) const;
    int inkHeight(std::string_view line) const;
    int lineHeight() const {return spacing;}
private:
    struct Glyph {int x,y,w,h,advance;Point bearing;};
    Image atlas;
    int spacing{};
    char32_t fallback{};
    std::map<char32_t,Glyph> symbols;
    std::map<std::pair<char32_t,char32_t>,int> kerning;
};
}
