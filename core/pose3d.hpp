#pragma once
#include "parsers/data.hpp"
#include <array>
#include <optional>
#include <string>
#include <vector>

namespace pixel::pose3d {

// Right-handed; column vectors; quaternions are stored as [x,y,z,w].
// Mat4 is column-major: element (row, col) is value[col*4+row].
struct Vec3 { double x{}, y{}, z{}; };
struct Quat { double x{}, y{}, z{}, w{1}; };
struct Transform { Vec3 translation{}; Quat rotation{}; Vec3 scale{1,1,1}; };
struct Mat4 { std::array<double,16> value{1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1}; };

[[nodiscard]] Quat normalize(Quat);
[[nodiscard]] Quat slerp(Quat a, Quat b, double fraction);
[[nodiscard]] Mat4 fromLocal(const Transform&); // T * R * S
[[nodiscard]] Mat4 compose(const Mat4& parent, const Mat4& local);
[[nodiscard]] Vec3 transformPoint(const Mat4&, Vec3);

enum class Interpolation { step, linear };
// Times are seconds inside the clip: 0 <= time <= duration.
template<class T> struct Key { double time{}; T value{}; };
template<class T> struct Channel {
    Interpolation interpolation{Interpolation::linear};
    std::vector<Key<T>> keys;
};
struct Joint { std::string id; std::optional<std::string> parent; Transform rest; };
struct Track {
    std::string joint;
    std::optional<Channel<Vec3>> translation;
    std::optional<Channel<Quat>> rotation;
    std::optional<Channel<Vec3>> scale;
};
struct Pose {
    double time{}; // Clamped/wrapped local time.
    std::vector<Transform> local; // Source joint order.
    std::vector<Mat4> world; // Source joint order; retains any inherited shear.
};
class Clip {
public:
    Clip(double duration, bool loop, std::vector<Joint>, std::vector<Track>);
    [[nodiscard]] Pose sample(double seconds) const;
    [[nodiscard]] double duration() const noexcept { return duration_; }
    [[nodiscard]] bool loop() const noexcept { return loop_; }
    [[nodiscard]] const std::vector<Joint>& joints() const noexcept { return joints_; }
private:
    double duration_{};
    bool loop_{};
    std::vector<Joint> joints_;
    std::vector<Track> tracks_;
    std::vector<std::size_t> parents_, order_, trackJoints_;
};

[[nodiscard]] Clip parse(const Json&);
[[nodiscard]] Json sampleDocument(const Clip&, const std::vector<double>&);
int main(int argc, char** argv);
}
