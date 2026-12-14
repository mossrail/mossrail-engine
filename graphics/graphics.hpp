#pragma once
#include "core/types.hpp"
#include <array>
#include <filesystem>
#include <string_view>
#include <span>
#include <map>

namespace pixel {
inline constexpr std::string_view indices =
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/";
struct Palette {
    std::vector<Rgb> colors;
    std::array<std::array<uint8_t, 64>, 5> shades{};
    void build();
    uint8_t tint(int index, int target, double amount) const;
    int shade(int index, int level) const { return shades.at(level + 2).at(index); }
};
int colorIndex(char c);
struct Canvas {
    std::vector<uint8_t> pixels;
    Canvas(int color) : pixels(width * height, color) {}
    void put(int x, int y, int color);
    void rect(int x, int y, int w, int h, int color);
};
struct TileVariant { std::string frame; int weight; };
struct TileTransition { int target; Point offset; std::string frame; };
struct Material {
    int base{}, top{-1};
    double detail{1};
    std::array<int,5> ramp{-1,-1,-1,-1,-1};
    Point lightDirection{-1,-1};
    std::map<std::string,Pose> atlas;
    std::map<int,std::vector<TileVariant>> variants;
    std::vector<TileTransition> transitions;
};
enum class Effect { none, squash, sway };
struct Look {
    std::array<uint8_t, 64> remap{};
    int deformation{}, sway{};
    bool flip{};
};
Look makeLook(const Palette& palette, int light = 0, int fog = 0, double depth = 0);
using Coverage = std::array<uint64_t, 2>;
struct SpriteAudit {
    std::span<Coverage> coverage;
    size_t index;
    int clipped{};
    std::array<int, 65> overlap{};
    std::span<uint8_t> owners{};
};
void drawSprite(Canvas& canvas, const Sprite& sprite, const Pose& pose, Point at, const Look& look, SpriteAudit* audit = nullptr);
const Pose& poseAt(const Sprite& sprite, int tick);
uint8_t blobMask(const Map& map, int x, int y);
int blobIndex(uint8_t mask);
void drawTile(Canvas& canvas, const Palette& palette, const Material& material, uint8_t mask,
              Point screen, Point world, int light, uint32_t seed, std::string_view overrideFrame = {});
void drawText(Canvas& canvas, Point pos, std::string_view text, int color);
void writePng(const std::filesystem::path& path, const Palette& palette, const Canvas& canvas, int scale);
class Gif {
public:
    Gif(const std::filesystem::path& path, const Palette& palette, int scale);
    ~Gif();
    Gif(const Gif&) = delete;
    Gif& operator=(const Gif&) = delete;
    void add(const Canvas& canvas);
    void finish();
private:
    struct State;
    State* state;
};
}
