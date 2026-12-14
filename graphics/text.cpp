#include "graphics/graphics.hpp"
#include "graphics/utf8.hpp"

namespace pixel {
void drawText(Canvas& canvas, Point pos, std::string_view text, int color) {
    constexpr std::string_view alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,!?:-/";
    // Each octal digit is one row of a 3x5 bitmap.
    constexpr int glyph[] = {
        025755,065656,034443,065556,074647,074644,034553,055755,072227,011156,055655,044447,057755,
        057775,025552,065644,025573,065655,034216,072222,055557,055552,055775,055255,055222,071247,
        025552,026227,061247,061616,055711,074616,034652,071222,025252,025316,
        000000,000002,000024,022202,061202,002020,000700,011244
    };
    static_assert(std::size(glyph) == alphabet.size());
    const int start = pos.x;
    for (char32_t c : utf8(text)) {
        if (c == '\n' || pos.x + 3 >= width - 5) { pos.x = start; pos.y += 7; }
        if (c == '\n') continue;
        constexpr std::u32string_view accented=U"ÀÁÂÃÄÉÊËÍÎÏÓÔÕÖÚÛÜÇàáâãäéêëíîïóôõöúûüç";
        constexpr std::string_view base="AAAAAEEEIIIOOOOUUUC";
        auto accentedIndex=accented.find(c);
        auto upper=c >= 'a' && c <= 'z' ? c-'a'+'A' : c;
        if (accentedIndex!=std::u32string_view::npos) {
            size_t i=accentedIndex%base.size();
            upper=base[i];
            if (i==18) canvas.put(pos.x+1,pos.y+5,color);
            else if (i==3 || i==13) {
                canvas.put(pos.x,pos.y-1,color); canvas.put(pos.x+1,pos.y-2,color); canvas.put(pos.x+2,pos.y-1,color);
            } else {
                canvas.put(pos.x+1,pos.y-1,color);
                canvas.put(pos.x+(i==0?0:2),pos.y-2,color);
                if (i==2 || i==6 || i==9 || i==12 || i==16) canvas.put(pos.x,pos.y-2,color);
            }
        } else if (c==U'·') {
            canvas.put(pos.x+1,pos.y+2,color);
            pos.x+=4;
            continue;
        }
        auto index = upper<128?alphabet.find(static_cast<char>(upper)):std::string_view::npos;
        int mask = glyph[index == std::string_view::npos ? alphabet.find('?') : index];
        for (int y = 0; y < 5; ++y)
            for (int x = 0; x < 3; ++x)
                if (mask & (1 << ((4 - y) * 3 + (2 - x)))) canvas.put(pos.x + x, pos.y + y, color);
        pos.x += 4;
    }
}
}
