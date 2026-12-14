#pragma once
#include "author/asset.hpp"
#include <map>
#include <optional>

namespace pixel::author {
struct Transform { Vec position; double angle{}; };
struct Bone {
    std::string id;
    int parent{-1};
    Vec offset;
    double minimum{-180},maximum{180};
};
struct MeshVertex { Vec uv; std::vector<std::pair<int,double>> weights; };
struct MeshAttachment {
    std::string frame, corrective;
    std::vector<MeshVertex> vertices;
    std::vector<std::array<int,3>> triangles;
};
struct RigPart {
    std::string id, asset, frame;
    int joint{}, order{};
    Vec offset;
    std::optional<MeshAttachment> mesh;
    int squash{};
};
struct RigPose {
    std::vector<Transform> joints;
    std::vector<RigPart> parts;
    Json contacts=Json::array();
    int cursor{};
};
class Rig {
public:
    explicit Rig(const Path& path);
    const Json& clip(std::string_view name) const;
    RigPose pose(std::string_view name,int localTick,Vec origin) const;
    RigPose blend(const std::vector<std::pair<RigPose,double>>& poses) const;
    RigPose layer(const RigPose& base,const RigPose& over,double weight,const std::vector<std::string>& mask,bool additive=false) const;
    RigPose retarget(const Rig& source,const RigPose& sample,const Json& boneMap,Vec origin) const;
    RigPose applyIk(const RigPose& sample,const Json& goals) const;
    Point anchor(const RigPose& pose,std::string_view name) const;
    Json report(const RigPose& pose) const;
    void draw(Canvas& target,const Palette& palette,const RigPose& pose,Point camera,bool debug) const;
    const Json& dependencies() const {return sources;}
private:
    std::vector<Bone> bones;
    std::vector<RigPart> parts;
    std::map<std::string,Asset> artwork;
    std::map<std::string,std::vector<Image>> images;
    std::map<std::string,std::vector<std::string>> poseNames;
    std::map<std::string,std::pair<int,Vec>> anchors;
    Json clips, boxes, sources;
    struct MeshGeometry {
        std::vector<Vec> vertices;
        bool corrective{};
    };
    std::vector<Vec> bind;
    MeshGeometry geometry(const RigPart& part,const RigPose& pose) const;
    int joint(std::string_view name) const;
};
Json interpolate(const Json& keys,int tick,std::string_view field,Json fallback);
}
