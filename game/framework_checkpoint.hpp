#pragma once
#include "parsers/data.hpp"

namespace pixel {
class Scene;

namespace game::framework {
// One replaceable gameplay snapshot for one headless Scene instance.
// Only physical state rewinds; the caller's outer clock and progress do not.
class Checkpoints {
public:
    explicit Checkpoints(Scene& scene);
    void capture(Scene& scene,int frame);
    void restore(Scene& scene);
    Json inspect() const;
private:
    const Scene* owner;
    Json saved;
    int nextFrame=1;
    unsigned captures=0,restores=0;
};
}
}
