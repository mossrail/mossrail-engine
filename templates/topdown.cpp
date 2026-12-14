#include "templates/template.hpp"

namespace pixel {
void topdown(const Path& root, Json& p) {
    p["preset"] = "cyberpunk_rain";
    p["background"] = 2;
    p["fog"] = 28;
    p["player"]["at"] = {80,120};
    p["player"]["effect"] = "none";
    p["actors"] = {{{"id","keeper"},{"sprite","keeper"},{"at",{131,120}},{"effect","sway"},{"amplitude",1},
                    {"dialogue","THE EAST GATE IS OPEN.\nFOLLOW THE LIGHTS TO THE EXIT."}}};
    p["goal"] = {245,90};
    std::vector<std::string> rows(15,std::string(24,'0'));
    for (int y = 0; y < int(rows.size()); ++y) {
        for (int x = 0; x < int(rows[y].size()); ++x) {
            if (y == 0 || y == 14 || x == 0 || x == 23) rows[y][x] = '2';
            if (((x >= 2 && x <= 6) || (x >= 9 && x <= 13) || (x >= 16 && x <= 21)) && (y >= 2 && y <= 4))
                rows[y][x] = '2';
            if ((x >= 4 && x <= 9 && y >= 10 && y <= 12) || (x >= 13 && x <= 18 && y >= 9 && y <= 12))
                rows[y][x] = '1';
        }
    }
    rows[8][17] = rows[8][18] = '2';
    p["map"] = rows;
    p["materials"] = {{{"base",20},{"top",22}},{{"base",4},{"top",6}}};
    p["sprites"]["keeper"] = "sprites/keeper.json";
    art(root,"keeper",{5,12},{-4,-5,8,5},{{{
        "...DDD.....","..DTTTD....",".DTTUUTD...",".DUTTTUD...",".DUDDDUD...",".DUDCDUD...",
        "..DTCTD....","..DKKKKD...",".DKLLKLKD..",".DKLMMLKD..","..DKKKKD...","...DKDKD...","...DD.DD..."},60}});
    p["sprites"]["street"] = "sprites/street.json";
    art(root,"street",{0,0},{0,0,1,1},{{{
        "2222222222222222","2222222222222222","2222222222222222","2222222222222222",
        "2222222222222222","2222222222222222","2222222222222222","2222222222222222",
        "2222222222222222","2222222222222222","2222222222222222","2222222222222222",
        "2222222222222222","2222222222222222","2222222222222822","3333333333333333"},60}});
    p["layers"] = {{{"sprite","street"},{"at",{0,0}},{"repeat_x",true},{"repeat_y",true}}};
    inputScript(root,Json::array({
        {{"frame",0},{"keys",{"right"}}},{{"frame",19},{"keys",{"interact"}}},
        {{"frame",20},{"keys",Json::array()}},{{"frame",84},{"keys",{"interact"}}},
        {{"frame",85},{"keys",Json::array()}},{{"frame",88},{"keys",{"interact"}}},
        {{"frame",89},{"keys",{"right","up"}}},{{"frame",120},{"keys",{"right"}}},
        {{"frame",184},{"keys",Json::array()}}
    }));
    music(root,p,{"t128 o5 l8 a c e g e c e r8 f a e g d f e r8",
                  "t128 o4 l8 e r8 c r8 e r8 c r8 e r8 a r8 f r8 d r8",
                  "t128 o2 l4 a a f e a a f e",
                  "t128 l8 C2 r8 C4 C3 C2 r8 C4 C3 C2 r8 C4 C3 C2 C3 C4 r8"},"A minor");
}
}
