#include "author/rig.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <set>

namespace pixel::author {
namespace {
constexpr double rad = std::numbers::pi / 180.;

Vec add(Vec a, Vec b) { return {a.x + b.x, a.y + b.y}; }
Vec subtract(Vec a, Vec b) { return {a.x - b.x, a.y - b.y}; }
Vec rotate(Vec v, double angle) {
    const double cosine = std::cos(angle * rad), sine = std::sin(angle * rad);
    return {cosine * v.x - sine * v.y, sine * v.x + cosine * v.y};
}
bool bounded(Vec point, double limit) {
    return std::isfinite(point.x) && std::isfinite(point.y)
        && std::abs(point.x) <= limit && std::abs(point.y) <= limit;
}

void verifyPose(const std::vector<Bone>& bones, const RigPose& pose, std::string_view label) {
    if (pose.joints.size() != bones.size()) throw Error("pose does not match its rig", std::string(label));
    for (const auto& joint : pose.joints)
        if (!bounded(joint.position, 1e7) || !std::isfinite(joint.angle) || std::abs(joint.angle) > 1e7)
            throw Error("pose contains an unbounded transform", std::string(label));
}

double local(const std::vector<Bone>& bones, const RigPose& pose, size_t i) {
    const auto parent = bones[i].parent;
    return pose.joints[i].angle - (parent < 0 ? 0. : pose.joints.at(parent).angle);
}

void forward(const std::vector<Bone>& bones, const std::vector<double>& angles, Vec root, RigPose& pose) {
    for (size_t i = 0; i < bones.size(); ++i) {
        const auto& bone = bones[i];
        if (bone.parent < 0) {
            pose.joints[i] = {root, angles[i]};
        } else {
            const auto& parent = pose.joints.at(bone.parent);
            pose.joints[i] = {add(parent.position, rotate(bone.offset, parent.angle)), parent.angle + angles[i]};
        }
    }
}

double closestLocal(double target, const Bone& bone, double previous) {
    target = std::remainder(target, 360.);
    double chosen = bone.minimum;
    double error = 720., motion = 720.;
    for (int turns = -2; turns <= 2; ++turns) {
        const double boundedAngle = std::clamp(target + turns * 360., bone.minimum, bone.maximum);
        const double deviation = std::abs(std::remainder(target - boundedAngle, 360.));
        const double change = std::abs(previous - boundedAngle);
        if (deviation < error || (deviation == error && change < motion)) {
            chosen = boundedAngle;
            error = deviation;
            motion = change;
        }
    }
    return chosen;
}

struct Goal {
    std::string id;
    int shoulder{}, elbow{}, tip{}, bend{};
    Vec target;
};
}

RigPose Rig::retarget(const Rig& source, const RigPose& sample, const Json& boneMap, Vec origin) const {
    verifyPose(source.bones, sample, "/retarget/source");
    if (!bounded(origin, 8192)) throw Error("retarget origin is outside bounds", "/retarget/origin");
    if (!boneMap.is_object() || boneMap.empty() || boneMap.size() > bones.size())
        throw Error("retarget requires a nonempty, bounded target-to-source bone map", "/retarget/bone_map");
    std::vector<int> mapping(bones.size(), -1);
    std::set<int> used;
    for (const auto& [to, raw] : boneMap.items()) {
        const int targetJoint = joint(to), sourceJoint = source.joint(string(raw, "/retarget/bone_map"));
        if (!used.insert(sourceJoint).second)
            throw Error("source bone may only be mapped once", "/retarget/bone_map");
        mapping[targetJoint] = sourceJoint;
    }
    std::vector<double> angles(bones.size());
    for (size_t i = 0; i < bones.size(); ++i) {
        const auto& bone = bones[i];
        double angle = 0.;
        if (mapping[i] >= 0) {
            const int sourceParent = source.bones.at(mapping[i]).parent;
            const bool compatible = bone.parent < 0 ? sourceParent < 0 :
                                    mapping.at(bone.parent) >= 0 && mapping.at(bone.parent) == sourceParent;
            if (!compatible) throw Error("mapped parent chains must correspond exactly", "/retarget/bone_map");
            angle = local(source.bones, sample, static_cast<size_t>(mapping[i]));
        }
        angles[i] = std::clamp(angle, bone.minimum, bone.maximum);
    }
    RigPose result{std::vector<Transform>(bones.size()), parts, Json::array(), sample.cursor};
    forward(bones, angles, add(origin, bones.front().offset), result);
    std::ranges::stable_sort(result.parts, {}, &RigPart::order);
    return result;
}

RigPose Rig::applyIk(const RigPose& sample, const Json& goals) const {
    verifyPose(bones, sample, "/ik/sample");
    list(goals, 0, 8, "/ik");
    if (goals.empty()) return sample;
    std::vector<Goal> validated;
    std::set<std::string> ids;
    for (const auto& raw : goals) {
        only(raw, {"id", "bones", "target", "bend"}, "/ik/goals");
        const auto label = string(required(raw, "id", "/ik/goals"), "/ik/goals/id");
        if (label.empty() || label.size() > 64 || !ids.insert(label).second)
            throw Error("expected a distinct bounded IK goal ID", "/ik/goals/id");
        const auto& chain = required(raw, "bones", "/ik/goals");
        list(chain, 3, 3, "/ik/goals/bones");
        const int a = joint(string(chain[0], "/ik/goals/bones"));
        const int b = joint(string(chain[1], "/ik/goals/bones"));
        const int tip = joint(string(chain[2], "/ik/goals/bones"));
        if (bones[b].parent != a || bones[tip].parent != b ||
            std::hypot(bones[b].offset.x, bones[b].offset.y) < .001 ||
            std::hypot(bones[tip].offset.x, bones[tip].offset.y) < .001)
            throw Error("IK requires two nonzero adjacent links", "/ik/goals/bones");
        const auto& target = required(raw, "target", "/ik/goals");
        list(target, 2, 2, "/ik/goals/target");
        Vec p{real(target[0], -8192, 8192, "/ik/goals/target"), real(target[1], -8192, 8192, "/ik/goals/target")};
        const int bend = integer(required(raw, "bend", "/ik/goals"), -1, 1, "/ik/goals/bend");
        if (!bend) throw Error("IK bend must be -1 or 1", "/ik/goals/bend");
        validated.push_back({label, a, b, tip, bend, p});
    }

    RigPose result = sample;
    const Vec root = sample.joints.front().position;
    std::vector<double> angles(bones.size());
    for (size_t i = 0; i < bones.size(); ++i)
        angles[i] = std::clamp(local(bones, sample, i), bones[i].minimum, bones[i].maximum);
    forward(bones, angles, root, result);
    for (const auto& goal : validated) {
        const int shoulder = goal.shoulder, elbow = goal.elbow;
        const Vec u = bones[elbow].offset, v = bones[goal.tip].offset;
        const Vec delta = subtract(goal.target, result.joints[shoulder].position);
        const double l1 = std::hypot(u.x, u.y), l2 = std::hypot(v.x, v.y);
        const double distance = std::clamp(std::hypot(delta.x, delta.y), std::max(.00001, std::abs(l1 - l2)), l1 + l2);
        const double cosine = std::clamp((distance * distance - l1 * l1 - l2 * l2) / (2 * l1 * l2), -1., 1.);
        const double bend = std::acos(cosine) * goal.bend;
        const double shoulderWorld = std::atan2(delta.y, delta.x)
            - std::atan2(l2 * std::sin(bend), l1 + l2 * std::cos(bend));
        const int parent = bones[shoulder].parent;
        const double parentAngle = parent < 0 ? 0. : result.joints[parent].angle;
        angles[shoulder] = closestLocal((shoulderWorld - std::atan2(u.y, u.x)) / rad - parentAngle,
                                        bones[shoulder], angles[shoulder]);
        angles[elbow] = closestLocal((bend + std::atan2(u.y, u.x) - std::atan2(v.y, v.x)) / rad,
                                     bones[elbow], angles[elbow]);
        forward(bones, angles, root, result);
    }
    result.contacts = Json::array();
    for (const auto& goal : validated) {
        const auto actual = result.joints.at(goal.tip).position;
        const auto error = std::hypot(actual.x - goal.target.x, actual.y - goal.target.y);
        const auto dx = std::abs(std::lround(actual.x) - std::lround(goal.target.x));
        const auto dy = std::abs(std::lround(actual.y) - std::lround(goal.target.y));
        result.contacts.push_back({{"id", goal.id}, {"target", {goal.target.x, goal.target.y}},
                                   {"actual", {actual.x, actual.y}}, {"error", error},
                                   {"within_one_pixel", std::max(dx, dy) <= 1}});
    }
    return result;
}
}
