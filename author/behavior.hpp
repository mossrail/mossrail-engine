#pragma once
#include "author/rig.hpp"
#include <map>

namespace pixel::author {
class Behavior {
public:
    explicit Behavior(Json definition);
    Json step(int tick,const Json& direct);
    std::string clip() const;
    int entered() const { return since; }
private:
    Json states, blackboard;
    std::map<std::string,int> last;
    std::string state;
    int since{};
};
class PilotBoard {
public:
    explicit PilotBoard(Json config);
    Json tick(int tick);
    Json report() const;
    void draw(Canvas& out,int background,int highlight,int ink) const;
private:
    Json moves;
    size_t next{};
    std::array<int,9> cells{};
    std::array<int,2> health{9,9};
    int side=1,ties=0,round=1,rail=-1,wonAt=-1000,flash{},now{};
    bool token=false,done=false;
};
}
