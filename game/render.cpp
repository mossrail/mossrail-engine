#include "game/campaign.hpp"
#include "graphics/utf8.hpp"
#include <algorithm>
#include <cmath>

namespace pixel::game {
namespace {
constexpr Pixel milk{255,249,199,255}, gold{255,226,111,255},
                jade{243,254,172,255}, muted{134,161,94,255}, bark{103,93,66,255};
void fill(Image& image,int x,int y,int w,int h,Pixel c) {
    for (int row=std::max(0,y);row<std::min(y+h,image.h);++row)
        for (int col=std::max(0,x);col<std::min(x+w,image.w);++col) image.at(col,row)=c;
}
void row(Image& image,int x,int y,int length,Pixel color) {fill(image,x,y,length,1,color);}
void box(Image& image,int x,int y,int w,int h,Pixel color) {
    row(image,x+1,y,w-2,color);
    row(image,x+1,y+h-1,w-2,color);
    fill(image,x,y+1,1,h-2,color);fill(image,x+w-1,y+1,1,h-2,color);
}
void lightTile(Image& image,int cx,int cy,int radius,int strength) {
    for (int y=cy-radius;y<=cy+radius;++y) for (int x=cx-radius;x<=cx+radius;++x) {
        int d=std::abs(x-cx)+std::abs(y-cy);
        if (d>=radius || x<0 || y<0 || x>=image.w || y>=image.h) continue;
        auto glow=Pixel{255,166,84,uint8_t(strength*(radius-d)/radius)};
        image.at(x,y)=sourceOver(glow,image.at(x,y));
    }
}
void gleam(Image& image,Point at,Pixel shade) {
    image.put(at.x,at.y,shade);image.put(at.x-1,at.y,shade);image.put(at.x+1,at.y,shade);
    image.put(at.x,at.y-1,shade);image.put(at.x,at.y+1,shade);
}
}
Image draw(const State& s,bool portrait,int clock,int phase) {
    const auto& c=s.campaign.chapters.at(s.chapter);
    Json tokens{{"chapter",c.title},{"subtitle",c.subtitle},{"story",s.notice},
                      {"signal",s.ray().lit?"LAMPARINA ACESA":"ENCONTRE A LUZ"},
                      {"credits",s.campaign.document["credits"]}};
    if (s.campaign.dialogue) {
        tokens["speaker"]=s.speaker;
        tokens["dialogue"]=!s.speaker.empty();
        tokens["skip"]=s.skipDialogue;
        tokens["clock"]=clock;
        tokens["visible"]=std::clamp(1+(clock-s.revealTurn*8)/2,1,16384);
    }
    auto picture=[&](std::string_view key)->const Image& {return s.campaign.art.at(std::string(key));};
    auto terrain=[&](std::string_view key)->const Image& {return picture(c.theme+"-"+std::string(key));};
    clock%=18000;
    Image image(portrait?240:320,portrait?320:180);
    auto& sky=terrain("sky");
    for (int y=0;y<image.h;++y) for (int x=0;x<image.w;++x) {
        int offset=(sky.w-image.w)/2;
        int sy=portrait?y*sky.h/image.h:y;
        image.at(x,y)=sky.at(x+offset,sy);
    }
    const Point origin{(image.w-208)/2,portrait?94:33};
    if (s.mode=="title" || s.mode=="ending" || s.mode=="credits") {
        auto& vista=terrain("vista");
        compositeOver(image,vista,portrait?4:11,image.h-vista.h-18);
        compositeOver(image,terrain("tree"),image.w-39,image.h-57);
        compositeOver(image,terrain("tree"),-12,image.h-69);
        for (Point scatter:std::array<Point,6>{{{7,7},{29,26},{64,13},{88,28},{120,21},{157,10}}})
            compositeOver(image,terrain("flowers"),scatter.x+(portrait?25:86),image.h-32+scatter.y/2);
        for (int i=0;i<12;++i) {
            int x=(i*31+clock/6)%image.w,y=(17+i*39-clock/14)%image.h;
            if (y<0) y+=image.h;
            image.put(x,y,i%3?bark:gold);
        }
        s.campaign.interface->draw(image,s.mode,tokens);
        return image;
    }

    auto verdure=terrain("meadow").at(0,0);
    for (int x=0;x<image.w;++x) {
        int ridge=origin.y-4+int(std::sin(x*.025)*6)+int(std::cos(x*.077)*3);
        for (int y=ridge;y<image.h;++y) {
            auto old=image.at(x,y);
            if (old==verdure && y>origin.y+7) continue;
            image.put(x,y,verdure);
        }
    }
    const auto& vista=terrain("vista");
    int landmarkX=s.chapter==1?(portrait?-17:5):image.w-vista.w+(portrait?11:-5);
    int landmarkY=portrait?(s.chapter==1?43:33):(s.chapter==1?35:9);
    compositeOver(image,vista,landmarkX,landmarkY);
    std::array<Pixel,3> rim{{{190,153,100,255},{157,155,123,255},{153,151,119,255}}};
    auto tileAt=[&](int x,int y)->char {
        return x<0||x>=13||y<0||y>=8 ? ',' : c.map[y][x];
    };
    for (int ty=0;ty<8;++ty) for (int tx=0;tx<13;++tx) {
        int x=origin.x+tx*16,y=origin.y+ty*16;
        char cell=c.map[ty][tx];
        uint32_t h=uint32_t((tx*193)^(ty*77)^(s.chapter*129));
        h=(h*0x9e3779b1u)^(h>>3);
        auto grass=terrain("meadow").at(0,0);
        auto dirt=terrain("ground").at(0,0);
        if (cell=='.') {
            for (int yy=0;yy<16;++yy) for (int xx=0;xx<16;++xx) {
                int d=9;
                if (tileAt(tx-1,ty)!='.') d=std::min(d,xx);
                if (tileAt(tx+1,ty)!='.') d=std::min(d,15-xx);
                if (tileAt(tx,ty-1)!='.') d=std::min(d,yy);
                if (tileAt(tx,ty+1)!='.') d=std::min(d,15-yy);
                unsigned jitter=(h+uint32_t((xx+yy)*732))%7;
                image.put(x+xx,y+yy,d<int(jitter%2)?grass:d<2?rim[s.chapter]:dirt);
            }
            if (h%11<4) {
                int ox=3+int(h%7),oy=3+int((h>>7)%9);
                row(image,x+ox,y+oy,2,rim[s.chapter]);
                image.put(x+ox+3,y+oy-2,milk);
            }
        } else if (cell=='~') {
            compositeOver(image,terrain("water"),x,y);
            int wave=(clock/6+ty*7+tx)%13;
            row(image,x+wave,y+8,3,{172,222,204,255});
            if (wave<4) image.put(x+wave+5,y+6,milk);
        } else if (cell=='=') compositeOver(image,terrain("bridge"),x,y);
        else if (cell=='#' && (h%5<2 || (ty>1 && ty<7 && tx>1 && tx<11))) compositeOver(image,terrain("wall"),x,y);
        else if (h%13<3 && !(tx>=4&&tx<=8&&ty>=3&&ty<=5))
            compositeOver(image,terrain("flowers"),x+int(h%5)-2,y-2);
    }
    auto at=[&](Point cell){return Point{origin.x+16*cell.x+8,origin.y+16*cell.y+8};};
    // Light is evaluated in world cells. Drawing never advances the puzzle.
    auto ray=s.ray();
    for (size_t i=1;i<ray.points.size();++i) {
        auto a=at(ray.points[i-1]),b=at(ray.points[i]);
        int dx=(b.x-a.x)/16,dy=(b.y-a.y)/16;
        for (int n=0;n<=16;++n) {
            Point p{a.x+dx*n,a.y+dy*n};
            if (n%4==0) lightTile(image,p.x,p.y,5,47);
            Pixel hue=((clock/3+128-int(i)*16-n)%12==0)?milk:gold;
            image.put(p.x,p.y,hue);
            if (dx) image.put(p.x,p.y+1,{120,104,65,255});
            else image.put(p.x+1,p.y,{120,104,65,255});
        }
    }
    std::vector<std::pair<Point,const Image*>> items;
    auto item=[&](Point cell,std::string_view name,int lift=0) {
        auto p=at(cell);p.y+=lift;
        items.emplace_back(p,&picture(name));
    };
    auto emitter=at(c.lamp), target=at(c.target);
    lightTile(image,emitter.x,emitter.y,16,82);
    if (ray.lit) lightTile(image,target.x,target.y,20,112);
    item(c.lamp,"emitter");item(c.target,ray.lit?"target-on":"target-off");item(c.gate,ray.lit?"door-on":"door-off");
    for (const auto& m:s.mirrors) {
        auto p=at(m.at);
        if (std::abs(m.at.x-s.position.x)+std::abs(m.at.y-s.position.y)==1) {
            box(image,p.x-8,p.y-8,16,16,jade);
            image.put(p.x,p.y-9,milk);
        }
        item(m.at,m.slash?"mirror-slash":"mirror-back");
    }
    for (size_t i=0;i<c.memories.size();++i) if (!s.memories[s.chapter][i])
        item(c.memories[i].at,"memory",2-((clock/10+int(i))%3));
    items.emplace_back(at(c.friendNpc.at),&terrain("friend"));
    auto p=at(s.position),last=at(s.prior);
    auto progress=std::clamp(phase,0,6);
    Point actor{(p.x*progress+last.x*(6-progress))/6,(p.y*progress+last.y*(6-progress))/6};
    std::string key="hero-";
    key+="nesw"[s.facing];
    key+=(s.lastEvent=="walk" && progress<5) || (clock/18)%3==1?'1':'0';
    items.emplace_back(actor,&picture(key));
    std::ranges::stable_sort(items,[](const auto& a,const auto& b){return a.first.y<b.first.y;});
    for (auto& [where,sprite]:items) {
        if (sprite->h>16) {
            fill(image,where.x-6,where.y+4,12,2,{35,36,48,255});
        }
        compositeOver(image,*sprite,where.x-sprite->w/2,where.y+5-sprite->h);
        if (sprite==&picture(key) && s.facing!=0 && s.campaign.art.contains("hero-charm"))
            compositeOver(image,picture("hero-charm"),where.x+(s.facing==3?-8:1),where.y-3);
    }
    constexpr std::array trees{std::array{Point{0,2},Point{0,6},Point{12,6}},
        std::array{Point{12,3},Point{0,7},Point{12,7}},std::array{Point{0,3},Point{12,5},Point{0,6}}};
    for (Point cell:trees[s.chapter%trees.size()]) {
        auto where=at(cell);
        compositeOver(image,terrain("tree"),where.x-(cell.x==0?26:4),where.y-35);
    }
    for (int i=0;i<15;++i) {
        int x=origin.x+((i*49+clock/5)%206),y=origin.y+((i*29+clock/8)%126);
        if ((clock/9+i)%5==0) gleam(image,{x,y},{244,202,132,255});
        else if (s.chapter==2 && i%2==0) image.put(x,y,{169,165,141,255});
    }

    s.campaign.interface->draw(image,"play",tokens);
    if (s.mode=="failed") s.campaign.interface->draw(image,"failed",tokens);
    if (!s.speaker.empty()) s.campaign.interface->draw(image,"dialogue",tokens);
    if (s.mode=="chapter") s.campaign.interface->draw(image,"chapter",tokens);
    return image;
}
}
