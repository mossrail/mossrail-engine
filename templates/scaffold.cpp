#include "templates/template.hpp"
#include <stdexcept>

namespace pixel {
void art(const Path& root, std::string_view name, Point pivot, std::array<int,4> hitbox,
         const std::vector<Pose>& poses) {
    auto frames = Json::array();
    for (const auto& pose : poses) frames.push_back({{"pixels",pose.pixels},{"frame_duration",pose.duration}});
    Json value{{"pivot_point",{pivot.x,pivot.y}},{"hitbox",hitbox},{"frames",frames}};
    writeText(root / "sprites" / (std::string(name) + ".json"), value.dump(2) + "\n");
}
void inputScript(const Path& root, Json events) {
    writeText(root / "input.json", Json{{"events",std::move(events)}}.dump(2) + "\n");
}
void music(const Path& root, Json& project, const std::array<std::string_view, 4>& tracks,
           std::string_view scale) {
    constexpr std::array names{"pulse1.mml","pulse2.mml","bass.mml","drums.mml"};
    Json files = Json::array();
    for (size_t i = 0; i < tracks.size(); ++i) {
        auto relative = Path("music") / names[i];
        writeText(root / relative, std::string(tracks[i]) + "\n");
        files.push_back(relative.generic_string());
    }
    project["music"] = {{"tracks",files},{"scale",scale},{"loop",true}};
}

void scaffold(const Path& root, std::string_view genre) {
    if (genre != "platformer" && genre != "topdown-rpg" && genre != "roguelike")
        throw std::runtime_error("template must be platformer, topdown-rpg or roguelike");
    if (!std::filesystem::create_directory(root)) throw std::runtime_error("destination already exists: " + root.string());
    try {
        for (auto name : {"sprites","music","sfx"}) std::filesystem::create_directory(root / name);
        Json project{{"version",1},{"genre",genre},{"seed",73},{"background",1},{"fog",7},{"ink",12}};
        project["palette"] = {"#101222","#191936","#252345","#37325C","#55416C","#765078","#9C5E83","#C07083",
            "#E68979","#FBA46F","#FFD086","#FFE8B0","#FFF5D9","#25233A","#39344C","#53435B","#715361",
            "#91646D","#B88079","#D69C83","#18334B","#225268","#2B7280","#378D82","#5EAA85","#92C785",
            "#C3DF9B","#2B3153","#405482","#5C76AC","#88A3D2","#F26091"};
        project["materials"] = {{{"base",15},{"top",24}},{{"base",4}}};
        project["sprites"] = {{"wanderer","sprites/wanderer.json"}};
        project["player"] = {{"id","player"},{"sprite","wanderer"},{"effect","squash"},{"amplitude",2}};
        art(root,"wanderer",{6,13},{-4,-7,8,7},{
            {{"....DDD.....","...D888D....","..D8999AD...","..D89ABBD...","..D8ADDDD...",
              "..D8DCCD.D..","...DD88DD...","...D89DLD...","..D89DMLLD..","..D8DMMDLD..",
              ".D7DMLDD....",".DDDLLD.....","...DLDLD....","...DD.DD...."},8},
            {{"....DDD.....","...D888D....","..D8999AD...","..D89ABBD...","..D8ADDDD...",
              "..D8DCCD....","...DD88DD...","...D89DLD...","..D89DMLLD..","..D8DMMDLD..",
              "...DMLDD....","...DLLD.....","..DLD.DLD...","..DD...DD..."},8}
        });
        Json sounds{
            {"jump",{{"wave","square"},{"freq_start",220},{"freq_end",730},{"attack",.005},{"decay",.12},{"duty",.26},{"gain",.29}}},
            {"land",{{"wave","pink"},{"decay",.07},{"gain",.30},{"sustain",.15}}},
            {"coin",{{"wave","triangle"},{"freq_start",710},{"freq_end",1560},{"decay",.14},{"gain",.33}}},
            {"step",{{"wave","pink"},{"decay",.035},{"release",.02},{"gain",.20},{"sustain",.16}}},
            {"interact",{{"wave","square"},{"freq_start",330},{"freq_end",510},{"decay",.08},{"gain",.22}}},
            {"goal",{{"wave","triangle"},{"freq_start",440},{"freq_end",880},{"decay",.28},{"gain",.36}}},
            {"explosion",{{"wave","pink"},{"attack",.004},{"decay",.24},{"sustain",.32},{"release",.26},{"gain",.72}}},
            {"laser",{{"wave","saw"},{"freq_start",1520},{"freq_end",95},{"attack",.003},{"decay",.19},{"gain",.45}}}
        };
        for (const auto& [name,sound] : sounds.items()) {
            Path path = Path("sfx") / (name + ".json");
            writeText(root / path,sound.dump(2) + "\n");
            project["sfx"][name] = path.generic_string();
        }
        if (genre == "platformer") platformer(root,project);
        else if (genre == "topdown-rpg") topdown(root,project);
        else roguelike(root,project);
        writeText(root / "project.json",project.dump(2) + "\n");
        loadProject(root);
    } catch (...) {
        std::error_code ignored;
        std::filesystem::remove_all(root, ignored);
        throw;
    }
}
}
