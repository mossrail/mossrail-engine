#pragma once
#include "core/pose3d.hpp"

namespace pixel::pose3d {

// Skin meshes are authored in skeleton space at the joint rest pose.
// Pure deterministic CPU linear-blend skinning. No renderer or file I/O.
class Skin {
public:
    static Skin parse(const Json&);
    [[nodiscard]] std::vector<Vec3> deform(double seconds) const;
    [[nodiscard]] Json sampleDocument(const std::vector<double>& seconds) const;
private:
    struct Influence { std::size_t joint{}; double weight{}; };
    struct Vertex {
        Vec3 position;
        std::array<Influence,4> influences{};
        std::size_t count{};
    };
    explicit Skin(Clip clip): clip_(std::move(clip)) {}
    Clip clip_;
    std::vector<Vertex> vertices_;
    std::vector<std::array<std::size_t,3>> triangles_;
    // Unused joints need not have an invertible rest transform.
    std::vector<std::optional<Mat4>> inverseBind_;
};

}
