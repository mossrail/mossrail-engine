#pragma once
#include "author/asset.hpp"
#include "author/lighting.hpp"

namespace pixel::author {
class Composition {
public:
    explicit Composition(const Json& spec,const Palette& palette);
    Json place(const Json& authoredLayers,const Path& root,int seed,Json& dependencies);
    void prepare(Point camera);
    int material(std::string_view id) const;
    void replayActors(const Mask& coverage,std::span<const int> materials);
    void sampleTerrain(const Canvas& canvas) {terrain=canvas;}
    void stamp(Canvas& canvas,const Canvas& art,int material);
    void transition(Canvas& canvas,const Palette& palette) const;
    void contact(Canvas& canvas,Point at,const Palette& palette) const;
    Json apply(Canvas& canvas);
    Json exportViews(const Path& root,const Palette& palette) const;
private:
    struct Surface {
        std::string id,role;
        Json polygons,holes;
        bool occluder;
    };
    struct Lamp {
        std::string id,purpose;
        Point at;
        int radius;
        bool occlude;
        std::vector<uint8_t> materials;
        std::vector<std::vector<uint8_t>> indices;
    };
    struct Edge {int from,to,depth,tone;};
    std::vector<Edge> edges;
    int routeContrast{};
    double minimumVariantDistance{};
    Json families, placements, placementReport, route, zones;
    std::vector<Surface> surfaces;
    std::vector<Lamp> lamps;
    Mask owners, blockers,baseOwners;
    Canvas unlit{0},lit{0},terrain{0};
    Point camera;
    bool lighting,contacts,prepared{};
    Point shadowSize;
};
}
