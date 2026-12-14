#include "author/font.hpp"
#include "author/asset.hpp"
#include "graphics/utf8.hpp"

namespace pixel::author {
namespace {
char32_t scalar(std::string_view val) {
    auto code=utf8(val);
    if (code.size()!=1) throw Error("font key must contain a Unicode scalar","/glyphs");
    return code.front();
}
}
BitmapFont::BitmapFont(const Path& file):atlas(1,1) {
    auto doc=readJson(file);
    only(doc,{"version","atlas","line_height","fallback","glyphs","kerning"},"/font");
    integer(required(doc,"version","/font"),1,1,"/font/version");
    atlas=readPng(dependencyPath(file.parent_path(),string(required(doc,"atlas","/font"),"/font/atlas")));
    spacing=integer(required(doc,"line_height","/font"),3,128,"/font/line_height");
    fallback=scalar(string(required(doc,"fallback","/font"),"/font/fallback"));
    const auto& glyphs=required(doc,"glyphs","/font");
    if (!glyphs.is_object() || glyphs.empty() || glyphs.size()>2048) throw Error("invalid glyph map","/font/glyphs");
    for (const auto& [key,glyph]:glyphs.items()) {
        only(glyph,{"rect","advance","bearing"},"/font/glyphs");
        auto r=region(required(glyph,"rect","/font/glyphs"),atlas.w,atlas.h,"/font/glyphs/rect");
        auto bearing=point(glyph.value("bearing",Json::array({0,0})),"/font/glyphs/bearing");
        symbols.emplace(scalar(key),Glyph{r.x,r.y,r.w,r.h,integer(required(glyph,"advance","/font/glyphs"),1,128,
                        "/font/glyphs/advance"),bearing});
    }
    if (!symbols.contains(fallback)) throw Error("missing fallback glyph","/font/fallback");
    auto pairs=doc.value("kerning",Json::array());
    list(pairs,0,2048,"/font/kerning");
    for (const auto& pair:pairs) {
        list(pair,3,3,"/font/kerning");
        if (!kerning.emplace(std::pair(scalar(pair[0].get<std::string>()),scalar(pair[1].get<std::string>())),
                             integer(pair[2],-32,32,"/font/kerning")).second)
            throw Error("duplicate kerning pair","/font/kerning");
    }
}

int BitmapFont::measure(std::string_view text) const {
    int width=0, best=0;
    char32_t previous=0;
    for (auto c:utf8(text)) {
        if (c=='\n') {best=std::max(best,width);width=0;previous=0;continue;}
        if (!symbols.contains(c)) c=fallback;
        auto pair=kerning.find({previous,c});
        if (pair!=kerning.end()) width+=pair->second;
        width+=symbols.at(c).advance;
        previous=c;
    }
    return std::max(best,width);
}

int BitmapFont::inkHeight(std::string_view line) const {
    int bottom=0;
    for (auto c:utf8(line)) {
        auto it=symbols.find(c);
        const auto& glyph=it==symbols.end()?symbols.at(fallback):it->second;
        bottom=std::max(bottom,glyph.bearing.y+glyph.h);
    }
    return bottom;
}

int BitmapFont::draw(Canvas& canvas,Point at,std::string_view text,int ink,int maxWidth,int maxHeight) const {
    int cursor=0,line=0,missing=0;
    char32_t previous=0;
    for (auto c:utf8(text)) {
        if (c=='\n') {cursor=0;line+=spacing;previous=0;continue;}
        if (!symbols.contains(c)) {++missing;c=fallback;}
        auto& glyph=symbols.at(c);
        auto kern=kerning.find({previous,c});
        int offset=kern==kerning.end()?0:kern->second;
        if (cursor>0 && cursor+offset+std::max(glyph.advance,glyph.bearing.x+glyph.w)>maxWidth) {
            cursor=0;line+=spacing;offset=0;
        }
        cursor+=offset;
        for (int y=0;y<glyph.h;++y) for (int x=0;x<glyph.w;++x) {
            int u=cursor+glyph.bearing.x+x,v=line+glyph.bearing.y+y;
            if (u>=0 && v>=0 && u<maxWidth && v<maxHeight && atlas.at(glyph.x+x,glyph.y+y).a>=128)
                canvas.put(at.x+u,at.y+v,ink);
        }
        cursor+=glyph.advance;
        previous=c;
    }
    return missing;
}
}
