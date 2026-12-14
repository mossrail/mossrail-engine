#pragma once
#include "parsers/data.hpp"
#include <map>
#include <set>
#include <string>
#include <vector>

namespace pixel::author::animation2d {

struct MotionSample {
    std::string clip;
    int tick;
    double weight;
};

class MotionPlan {
public:
    explicit MotionPlan(const Json& config);
    [[nodiscard]] std::vector<MotionSample> step(int frame, const Json& parameters);
    [[nodiscard]] Json inspect() const;
    [[nodiscard]] std::set<std::string> clips() const;

private:
    struct Point {
        double at;
        std::string clip;
    };
    struct State {
        std::string parameter;
        std::vector<Point> points;
    };
    struct Transition {
        std::string from, to, parameter, op;
        Json value;
        int ticks;
    };
    struct Fade {
        std::string from;
        int entered = 0;
        int start = 0;
        int ticks = 0;
    };

    void parameter(const std::string&, bool numeric);
    void append(std::vector<MotionSample>&, const State&, int, double, const Json&) const;

    std::map<std::string,State> states_;
    std::map<std::string,bool> parameters_;
    std::set<std::string> clips_;
    std::vector<Transition> transitions_;
    std::string current_;
    int frame_=-1, entered_=0;
    Fade fade_;
    Json lastFade_=nullptr, lastSamples_=Json::array();
};
}
