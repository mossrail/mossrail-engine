#pragma once
#include "core/types.hpp"
#include <optional>
#include <span>
#include <utility>
#include <vector>

namespace pixel::rigid_shape2d {
using Id=std::uint32_t;
enum class Kind { circle, box, polygon, compound };
struct ShapePart {
    Kind kind{Kind::box};
    double radius{1};
    Vec half{1,1};
    Vec offset{};
    double angle{};
    std::vector<Vec> vertices;
};
struct Shape {
    Kind kind{Kind::circle};
    double radius{1};
    Vec half{1,1};
    std::vector<Vec> vertices;
    std::vector<ShapePart> parts;
};

struct Body {
    Id id{};
    Shape shape{};
    Vec center{}, velocity{};
    double angle{}, angularVelocity{};
    double mass{1}, restitution{}, friction{.4}; // mass=0 static; angles are radians.
    std::uint32_t layer{1},mask{~std::uint32_t{}};
    bool kinematic{},sensor{},oneWay{};
};
enum class JointMode { distance, spring, rope };
struct DistanceJoint {
    Id a{},b{};
    Vec anchorA{},anchorB{}; // Body-local pixel coordinates.
    double length{1},stiffness{.18},maxForce{0}; // Max force=0 means uncapped.
    bool collideConnected{false};
    JointMode mode{JointMode::distance};
    double damping{};
};
struct Config {
    Vec gravity{0,980};
    unsigned hz{60},substeps{4},iterations{12};
    double speedLimit{8000},angularSpeedLimit{100},bounceThreshold{18};
    bool sweepBroadphase{true};
};
struct Contact { Id a{},b{}; Vec point{},normal{}; double impulse{}; };
struct SensorEvent {Id a{},b{};bool entered{};};
struct StepStats { std::uint64_t testedPairs{},shapeTests{}; };
class World {
    Config config_;
    std::vector<Body> bodies_;
    std::vector<double> inverseMass_,inverseInertia_;
    struct Link {DistanceJoint joint;std::size_t a,b;};
    std::vector<Link> links_;
    std::vector<Contact> contacts_;
    std::vector<double> radii_;
    std::vector<Vec> forces_;
    std::vector<std::pair<Id,Id>> previousSensors_;
    std::vector<SensorEvent> sensorEvents_;
    StepStats stepStats_{};
    std::uint64_t tick_{};
public:
    World(Config,std::vector<Body>,std::vector<DistanceJoint> joints={});
    bool applyImpulse(Id,Vec,std::optional<Vec> worldPoint={});
    bool applyAngularImpulse(Id,double);
    bool applyForce(Id,Vec);
    void step();
    StepStats stepStats() const noexcept {return stepStats_;}
    std::uint64_t tick() const noexcept {return tick_;}
    std::span<const Body> bodies() const noexcept {return bodies_;}
    // Current contacts from the last substep (pre-correction world points).
    std::span<const Contact> contacts() const noexcept {return contacts_;}
    std::span<const SensorEvent> sensorEvents() const noexcept {return sensorEvents_;}
};
int main(int argc,char** argv);
} // namespace pixel::rigid_shape2d
