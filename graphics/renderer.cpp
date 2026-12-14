#include "graphics/graphics.hpp"
#include <algorithm>
#include <cstdlib>
#include <bit>
#include <cmath>
#include <stdexcept>

namespace pixel {
namespace {
double luma(Rgb c) { return (.299 * c.r + .587 * c.g + .114 * c.b) / 255; }
double hue(Rgb c) {
    double angle = std::atan2(std::sqrt(3.) * (c.g - c.b), 2. * c.r - c.g - c.b);
    return std::fmod(angle / (2 * std::acos(-1.)) + 1, 1.);
}
double saturation(Rgb c) {
    return (std::max({c.r, c.g, c.b}) - std::min({c.r, c.g, c.b})) / 255.;
}
double hueDistance(double a, double b) { return std::min(std::abs(a - b), 1 - std::abs(a - b)); }
double squared(double value) { return value * value; }
int bestColor(const std::vector<Rgb>& colors, double light, double h, double sat, int source, int level) {
    double best = 1e9;
    int result = source;
    for (int i = 0; i < int(colors.size()); ++i) {
        double direction = (luma(colors[i]) - luma(colors[source])) * level;
        if (direction <= .005) continue;
        double score = 5 * squared(luma(colors[i]) - light) +
                       2 * squared(hueDistance(h, hue(colors[i]))) * (.25 + sat) +
                       .7 * squared(saturation(colors[i]) - sat);
        if (score < best) { best = score; result = i; }
    }
    return result;
}

int swayAt(int y, int h, int strength) { return h > 1 ? strength * (h - 1 - y) / (h - 1) : 0; }

}

int colorIndex(char c) {
    auto pos = indices.find(c);
    return pos == std::string_view::npos ? -1 : static_cast<int>(pos);
}

void Palette::build() {
    for (int i = 0; i < int(colors.size()); ++i) {
        const auto c = colors[i];
        for (int level = -2; level <= 2; ++level) {
            double targetHue = level < 0 ? .69 : .12;
            double difference = std::fmod(targetHue - hue(c) + 1.5, 1.) - .5;
            double shifted = std::fmod(hue(c) + difference * (.35 * std::abs(level)) + 1, 1.);
            shades[level + 2][i] = level == 0 ? i :
                bestColor(colors, std::clamp(luma(c) + .14 * level, 0., 1.),
                          shifted, saturation(c), i, level);
        }
    }
}

uint8_t Palette::tint(int index, int target, double amount) const {
    const auto original = colors.at(index), fog = colors.at(target);
    double r = std::lerp(original.r, fog.r, amount);
    double g = std::lerp(original.g, fog.g, amount);
    double b = std::lerp(original.b, fog.b, amount);
    double best = 1e9;
    uint8_t result = index;
    for (size_t i = 0; i < colors.size(); ++i) {
        const auto c = colors[i];
        double score = .3 * squared(c.r - r) + .59 * squared(c.g - g) + .11 * squared(c.b - b);
        if (score < best) { best = score; result = static_cast<uint8_t>(i); }
    }
    return result;
}

void Canvas::put(int x, int y, int color) {
    if (x >= 0 && x < width && y >= 0 && y < height) pixels[y * width + x] = color;
}
void Canvas::rect(int x, int y, int w, int h, int color) {
    int left = std::clamp(x, 0, width), right = std::clamp(x + w, 0, width);
    for (int row = std::max(y, 0); row < std::min(y + h, height); ++row)
        std::fill(pixels.begin() + row * width + left, pixels.begin() + row * width + right, color);
}

Look makeLook(const Palette& palette, int light, int fog, double depth) {
    Look look;
    for (int i = 0; i < int(palette.colors.size()); ++i)
        look.remap[i] = depth == 0 ? palette.shade(i, light) : palette.tint(palette.shade(i, light), fog, depth);
    return look;
}

void drawSprite(Canvas& canvas, const Sprite& sprite, const Pose& pose, Point at, const Look& look,
                SpriteAudit* audit) {
    int baseH = static_cast<int>(pose.pixels.size()), baseW = static_cast<int>(pose.pixels.front().size());
    int h = std::max(1, baseH + look.deformation);
    int w = std::max(1, baseW - look.deformation);
    int pivot = (2 * sprite.pivot.x + 1) * w / (2 * baseW);
    int left = at.x - (look.flip ? w - 1 - pivot : pivot);
    int top = at.y - sprite.pivot.y + baseH - h;
    for (int rowIndex = 0; rowIndex < h; ++rowIndex) {
        const auto& row = pose.pixels[(2 * rowIndex + 1) * baseH / (2 * h)];
        int shift = swayAt(rowIndex, h, look.sway);
        int y = top + rowIndex;
        for (int column = 0; column < w; ++column) {
            int sample = (2 * column + 1) * baseW / (2 * w);
            int color = colorIndex(row[look.flip ? baseW - 1 - sample : sample]);
            if (color < 0) continue;
            int x = left + column + shift;
            if (x < 0 || x >= width || y < 0 || y >= height) {
                if (audit) ++audit->clipped;
                continue;
            }
            size_t offset = y * width + x;
            canvas.pixels[offset] = look.remap[color];
            if (audit) {
                if (!audit->owners.empty()) audit->owners[offset]=uint8_t(audit->index+1);
                auto& coverage = audit->coverage[offset];
                for (size_t i = 0; i < coverage.size(); ++i) {
                    for (uint64_t bits = coverage[i]; bits; bits &= bits - 1)
                        ++audit->overlap[64 * i + std::countr_zero(bits)];
                }
                coverage[audit->index / 64] |= uint64_t(1) << (audit->index % 64);
            }
        }
    }
}

const Pose& poseAt(const Sprite& sprite, int tick) {
    int cycle = 0;
    for (const Pose& pose : sprite.frames) cycle += pose.duration;
    tick %= cycle;
    for (const Pose& pose : sprite.frames) {
        if (tick < pose.duration) return pose;
        tick -= pose.duration;
    }
#if defined(__cpp_exceptions)
    throw std::logic_error("empty animation");
#else
    // A validated portable project cannot contain an empty animation.
    std::abort();
#endif
}

namespace {
enum Neighbor { N=1, E=2, S=4, W=8, NE=16, SE=32, SW=64, NW=128 };
constexpr int normalize(int mask) {
    if ((mask & (N | E)) != (N | E)) mask &= ~NE;
    if ((mask & (S | E)) != (S | E)) mask &= ~SE;
    if ((mask & (S | W)) != (S | W)) mask &= ~SW;
    if ((mask & (N | W)) != (N | W)) mask &= ~NW;
    return mask;
}
constexpr auto variants() {
    std::array<int, 256> result{};
    int next = 0;
    for (int mask = 0; mask < 256; ++mask)
        result[mask] = normalize(mask) == mask ? next++ : -1;
    return result;
}
constexpr auto variant = variants();
static_assert(variant.back() == 46);

uint32_t texture(uint32_t seed, int x, int y) {
    uint32_t hash = seed ^ (uint32_t(x) * 0x9e3779b1u) ^ (uint32_t(y) * 0x85ebca77u);
    hash ^= hash >> 16;
    hash *= 0x7feb352du;
    return hash ^ (hash >> 15);
}
}

uint8_t blobMask(const Map& map, int x, int y) {
    constexpr std::array<Point, 8> offsets{{{0,-1},{1,0},{0,1},{-1,0},{1,-1},{1,1},{-1,1},{-1,-1}}};
    auto same = [&](int tx, int ty) {
        tx = std::clamp(tx, 0, int(map.front().size()) - 1);
        ty = std::clamp(ty, 0, int(map.size()) - 1);
        return map[ty][tx] == map[y][x];
    };
    int mask = 0;
    for (int i = 0; i < 8; ++i) if (same(x + offsets[i].x, y + offsets[i].y)) mask |= 1 << i;
    return normalize(mask);
}

int blobIndex(uint8_t mask) { return variant[normalize(mask)]; }

void drawTile(Canvas& canvas, const Palette& palette, const Material& material, uint8_t mask,
              Point screen, Point world, int light, uint32_t seed, std::string_view overrideFrame) {
    int shape = blobIndex(mask);
    const Pose* authored = nullptr;
    if (!overrideFrame.empty()) authored = &material.atlas.at(std::string(overrideFrame));
    else {
        auto group = material.variants.find(shape);
        if (group == material.variants.end()) group = material.variants.find(-1);
        if (group != material.variants.end()) {
            int total = 0;
            for (const auto& item : group->second) total += item.weight;
            int choice = texture(seed,world.x,world.y) % total;
            for (const auto& item : group->second) {
                choice -= item.weight;
                if (choice < 0) { authored = &material.atlas.at(item.frame); break; }
            }
        }
    }
    auto shadeColor = [&](int color,int level) {
        level = std::clamp(level,-2,2);
        if (color == material.base && material.ramp[level+2] >= 0) return material.ramp[level+2];
        return palette.shade(color,level);
    };
    if (authored) {
        for (int y=0;y<tile;++y) for (int x=0;x<tile;++x) {
            int index=colorIndex(authored->pixels[y][x]);
            if (index>=0) canvas.put(screen.x+x,screen.y+y,light?shadeColor(index,light):index);
        }
        return;
    }
    for (int y = 0; y < tile; ++y) {
        for (int x = 0; x < tile; ++x) {
            if ((mask & 15) != 15) {
                if ((x + y < 2 && !(mask & N) && !(mask & W)) ||
                    (tile - 1 - x + y < 2 && !(mask & N) && !(mask & E)) ||
                    (x + tile - 1 - y < 2 && !(mask & S) && !(mask & W)) ||
                    (2 * (tile - 1) - x - y < 2 && !(mask & S) && !(mask & E))) continue;
            }
            uint32_t grain = texture(seed, world.x + x, world.y + y);
            uint32_t cluster = texture(seed + shape, (world.x + x) / 4, (world.y + y) / 3);
            bool top = !(mask & N);
            bool highlight = (top && y < 2) || (!(mask & W) && x == 0) ||
                             ((mask & (N | W | NW)) == (N | W) && x + y < 3) ||
                             ((mask & (N | E | NE)) == (N | E) && tile - 1 - x + y < 3);
            bool shade = (!(mask & S) && y >= tile - 2) || (!(mask & E) && x >= tile - 2) ||
                         ((mask & (S | W | SW)) == (S | W) && x + tile - 1 - y < 3) ||
                         ((mask & (S | E | SE)) == (S | E) && 2 * (tile - 1) - x - y < 3);
            int color = material.base;
            if (top && material.top >= 0 && y < 2 + int(cluster % 4)) color = material.top;
            const bool invert=material.lightDirection.x+material.lightDirection.y>0;
            bool textured = material.detail == 1 || (grain >> 24) < material.detail * 256;
            int level = highlight ? (invert?-1:1) : shade ? (invert?1:-1) :
                !textured ? 0 : grain % 17 == 0 ? 1 : cluster % 7 == 0 ? -1 : 0;
            canvas.put(screen.x + x, screen.y + y, shadeColor(color, level + light));
        }
    }
}
}
