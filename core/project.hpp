#pragma once
#include "audio/audio.hpp"
#include "core/scene_effects.hpp"
#include "graphics/graphics.hpp"
#include <map>

namespace pixel {
enum class Genre { platformer, topdown, rogue };
enum class Preset { sunset, dungeonTorch, cyberpunkRain };
struct Layer {
    std::string sprite;
    Point at;
    Vec scroll;
    double fog{};
    bool repeatX{}, repeatY{};
    Effect effect{};
    int amplitude{};
};
struct Actor {
    std::string id, sprite;
    Point at;
    std::string dialogue;
    Effect effect{};
    int amplitude{};
};
struct Platform {
    std::string id;
    Box bounds;
    Point travel;
    int period{};
    int color{};
};
struct StaticCollider2D {
    std::string id;
    Box bounds;
    uint32_t layer{1},mask{0xffffffffu};
};
struct AreaVolume2D {
    std::string id, label;
    Box bounds;
};
struct Rules {
    double speed{}, gravity{}, jump{}, terminal{};
    int coyote{}, buffer{}, lookAhead{}, fov{};
};
struct Loot {
    std::string id;
    int weight{}, color{};
};
struct Project {
    Genre genre{};
    Preset preset{};
    uint32_t seed{};
    Palette palette;
    int background{}, fog{}, ink{};
    Map map;
    Map visualMap;
    std::map<std::pair<int,int>,std::string> tileOverrides;
    std::vector<Material> materials;
    std::map<std::string, Sprite> sprites;
    Actor player;
    std::vector<Actor> actors;
    std::vector<Layer> layers;
    std::vector<Platform> platforms;
    std::vector<StaticCollider2D> staticColliders;
    std::vector<AreaVolume2D> areaVolumes;
    SceneEffects2D sceneEffects;
    uint32_t playerLayer{1},playerMask{0xffffffffu};
    Point destination{-1,-1};
    std::vector<Point> lootAt;
    std::vector<Loot> loot;
    Rules rules;
    std::map<std::string, Sfx> sounds;
    Song song;
    bool musicLoop{};
};
struct Options {
    int frames = 120, capture = 60, scale = 3, screenshots = 0;
    std::filesystem::path output = "renders";
    bool exportEcs = false, headless = false;
    int ecsFrame = -1, visualFrame = -1;
    std::filesystem::path saveRoot;
    std::string saveSlot;
    bool resumeSave = false;
    int autosave = 0;
    std::filesystem::path reloadSprites;
    int reloadAt = -1;
};
Project loadProject(const std::filesystem::path& path);
std::vector<Input> loadInput(const std::filesystem::path& path, int frames);
void scaffold(const std::filesystem::path& path, std::string_view genre);
void run(const Project& project, const Options& options, const std::vector<Input>& input);
}
