#include "templates/template.hpp"
#include <cmath>

namespace pixel {
namespace {
void skyline(const Path& root, const char* name, bool near) {
    int w = 128, h = near ? 65 : 72;
    std::vector<std::string> pixels(h,std::string(w,'.'));
    for (int x = 0; x < w; ++x) {
        constexpr double turn = 6.283185307179586;
        double u = turn * x / w;
        int ridge = near ? 24 + int(9 * std::sin(2*u) + 7 * std::cos(3*u)) :
                           23 + int(12 * std::cos(u) - 8 * std::sin(2*u));
        for (int y = ridge; y < h; ++y) {
            char color = near ? (y < ridge + 2 ? '5' : y < ridge + 8 ? '4' : '3') :
                                (y < ridge + 2 ? '8' : y < ridge + 10 ? '7' : '6');
            if ((x + y * 3) % 17 == 0 && y < ridge + 17) color = near ? '5' : '8';
            pixels[y][x] = color;
        }
        if (near && x > 2 && x < w - 5 && x % 9 == 3) {
            int trunk = 7 + x % 8;
            for (int row = 0; row < trunk && ridge - row >= 0; ++row) {
                int span = (trunk - row) / 4;
                for (int i = -span; i <= span; ++i) pixels[ridge-row][x+i] = '3';
            }
        }
    }
    art(root,name,{0,0},{0,0,1,1},{{std::move(pixels),60}});
}
}

void platformer(const Path& root, Json& p) {
    p["preset"] = "sunset";
    p["player"]["at"] = {34,144};
    p["goal"] = {277,138};
    p["rules"] = {{"speed",2.25},{"gravity",.39},{"jump_speed",6.5},{"coyote_frames",6},
                  {"buffer_frames",6},{"terminal_velocity",8},{"look_ahead",44}};
    p["platforms"] = {{{"id","lift"},{"box",{140,120,27,5}},{"travel",{28,-20}},{"period",120},{"color",24}}};
    std::vector<std::string> map(13,std::string(40,'0'));
    for (int y = 9; y < int(map.size()); ++y)
        for (int x = 0; x < 40; ++x)
            if (x < 6 || x > 8) map[y][x] = y == 9 ? '1' : '2';
    map[8][12] = map[8][13] = map[8][14] = '1';
    map[7][25] = map[7][26] = map[7][27] = '2';
    std::string grid;
    for (const auto& row : map) grid += row + "\n";
    writeText(root / "map.txt",grid);
    p["map"] = "map.txt";

    skyline(root,"ridge_far",false);
    skyline(root,"ridge_near",true);
    std::vector<std::string> sun(45,std::string(45,'.'));
    for (int y = 0; y < 45; ++y)
        for (int x = 0; x < 45; ++x)
            if ((x-22)*(x-22) + (y-22)*(y-22) < 22*22 && (y < 25 || y % 4 != 0))
                sun[y][x] = y < 21 ? 'B' : y < 30 ? 'A' : '9';
    art(root,"sun",{22,22},{0,0,1,1},{{std::move(sun),60}});
    art(root,"reed",{3,10},{0,0,1,1},{{{"...Q...","...P.P.","...POP.",".P.OO..",
             ".POOO.P","..OO.OP","...OOO.","...OO..","...MO..","...M...","...M..."},60}});
    for (auto name : {"sun","ridge_far","ridge_near","reed"}) p["sprites"][name] = "sprites/" + std::string(name) + ".json";
    p["layers"] = {
        {{"sprite","sun"},{"at",{226,50}},{"scroll",{.12,.05}}},
        {{"sprite","ridge_far"},{"at",{0,73}},{"scroll",{.22,.12}},{"fog",.26},{"repeat_x",true}},
        {{"sprite","ridge_near"},{"at",{0,92}},{"scroll",{.45,.3}},{"fog",.06},{"repeat_x",true}}
    };
    for (int x : {13,62,87,150,180,248,305,359})
        p["layers"].push_back({{"sprite","reed"},{"at",{x,144}},{"effect","sway"},{"amplitude",2}});
    for (int x : {196,223})
        p["layers"].push_back({{"sprite","reed"},{"at",{x,128}},{"effect","sway"},{"amplitude",2}});
    inputScript(root,Json::array({
        {{"frame",0},{"keys",{"right"}}},{{"frame",24},{"keys",{"right","jump"}}},
        {{"frame",27},{"keys",{"right"}}},{{"frame",61},{"keys",{"right","jump"}}},
        {{"frame",63},{"keys",{"right"}}},{{"frame",108},{"keys",Json::array()}}
    }));
    music(root,p,{"t144 o5 l8 e g a r8 g e d r8 e g C6 r8 a g e r8",
                  "t144 o4 l4 c r4 e r4 f r4 g r4",
                  "t144 o2 l8 c r8 c g f r8 f g a r8 a e g r8 g g",
                  "t144 l16 C2 r16 r16 r16 C4 r16 C3 r16 C2 r16 r16 C3 C4 r16 C3 r16 C2 r16 r16 r16 C4 r16 C3 r16 C2 r16 r16 C3 C4 r16 C3 r16"},"C major");
}
}
