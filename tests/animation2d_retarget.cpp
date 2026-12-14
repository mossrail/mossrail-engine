#include "author/rig.hpp"

#include <cmath>
#include <iostream>
#include <stdexcept>

using pixel::Json;
using pixel::author::Error;
using pixel::author::Rig;

void prove(bool ok, const char* evidence) {
    if (!ok) throw std::runtime_error(evidence);
}

int main() try {
    const Rig source("fixtures/workshop/lino-walk.rig.json");
    const Rig target("demos/studio/harpia.rig.json");
    const auto sampled = source.pose("walk", 3, {24, 48});
    const Json mapping = {{"root","root"},{"right-hip","near-hip"},
                          {"right-knee","near-knee"},{"right-toe","near-toe"}};
    const auto retargeted = target.retarget(source, sampled, mapping, {100, 90});
    const auto a = source.report(sampled).at("bones");
    const auto b = target.report(retargeted).at("bones");
    auto local = [](const Json& bones, const char* joint, const char* parent) {
        return bones.at(joint).at("angle").get<double>() - bones.at(parent).at("angle").get<double>();
    };
    auto length = [](const Json& first, const Json& second) {
        return std::hypot(first.at(0).get<double>() - second.at(0).get<double>(),
                          first.at(1).get<double>() - second.at(1).get<double>());
    };
    prove(retargeted.cursor == sampled.cursor && retargeted.contacts.empty(), "stale source contacts leaked");
    prove(b.at("root").at("at") == Json::array({100, 90}), "target origin was not used");
    prove(std::abs(local(a, "near-knee", "near-hip") - local(b, "right-knee", "right-hip")) < 1e-9,
          "source local rotation was not mapped");
    prove(std::abs(length(b.at("right-hip").at("at"), b.at("right-knee").at("at")) - 9.) < 1e-9,
          "target bind length was not kept");
    const auto hip = b.at("right-hip").at("at");
    const Json intended = {hip[0].get<double>() + 6, hip[1].get<double>() + 7};
    Json goal = Json::array({{{"id","contact"},{"bones",{"right-hip","right-knee","right-toe"}},
                             {"target",intended},{"bend",1}}});
    auto final = target.applyIk(retargeted, goal);
    prove(final.contacts.size() == 1 && final.contacts[0]["within_one_pixel"] == true
          && final.contacts[0]["error"].get<double>() < 1e-8, "reachable goal not achieved");
    prove(target.report(final)["bones"]["right-toe"]["at"] == final.contacts[0]["actual"], "stale IK receipt");
    goal[0]["bend"] = -1;
    const auto opposite = target.applyIk(retargeted, goal);
    prove(opposite.contacts[0]["within_one_pixel"] == true
          && target.report(opposite)["bones"]["right-knee"]["at"] != target.report(final)["bones"]["right-knee"]["at"],
          "authored bend did not change the solved elbow");
    goal[0]["target"] = {500, 500};
    auto miss = target.applyIk(retargeted, goal);
    prove(miss.contacts[0]["within_one_pixel"] == false && miss.contacts[0]["error"].get<double>() > 100,
          "unreachable goal reported as achieved");
    prove(target.report(target.applyIk(final, Json::array())) == target.report(final), "empty goals changed the pose");
    try {
        const auto invalid = target.retarget(source, sampled, {{"right-knee","near-knee"}}, {100, 90});
        (void)invalid;
        throw std::runtime_error("orphan mapped bone was accepted");
    } catch (const Error&) {}
    goal[0]["bones"] = {"root", "right-knee", "right-toe"};
    try {
        const auto invalid = target.applyIk(retargeted, goal);
        (void)invalid;
        throw std::runtime_error("non-adjacent IK chain was accepted");
    } catch (const Error&) {}
    std::cout << "Retarget: preserved unequal bind lengths, compatible local rotations; procedural IK actual target/bend and fallback.\n";
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
