#pragma once
#include "core/types.hpp"
#include "parsers/data.hpp"

namespace pixel {
struct Canvas;
struct Palette;
class Mixer;

// Optional recipe exported by the 2D editor. No mutable emitter state is saved.
struct SceneEffects2D {
    Vec origin{};
    Rgb color{};
    double radius{}, power{}, level{};
    int rate{}, midi{}, loopTicks{};
    bool light{}, particles{}, audio{};
    bool active() const noexcept { return light || particles || audio; }
};
SceneEffects2D parseSceneEffects2D(const Json& doc);
void renderSceneEffects2D(const SceneEffects2D& fx, Canvas& canvas, const Palette& palette,
                          Point camera, int tick, bool neutralLighting);
void playSceneEffects2D(const SceneEffects2D& fx, int tick, Mixer& mixer);
}
