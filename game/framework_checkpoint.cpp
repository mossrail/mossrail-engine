#include "game/framework_checkpoint.hpp"
#include "core/scene.hpp"
#include <limits>
#include <stdexcept>

namespace pixel::game::framework {
namespace {
constexpr int maxNativeFrame=1000000000;
void check(bool valid,const char* explanation) {
    if(!valid)throw std::runtime_error(explanation);
}
}

Checkpoints::Checkpoints(Scene& scene):owner(&scene),saved(scene.checkpoint(1)){}

void Checkpoints::capture(Scene& scene,int frame) {
    check(&scene==owner,"MR_FRAMEWORK_CHECKPOINT: capture requires the original scene");
    check(frame>=0&&frame<maxNativeFrame,"MR_FRAMEWORK_CHECKPOINT: capture frame is out of range");
    check(captures<std::numeric_limits<unsigned>::max(),"MR_FRAMEWORK_CHECKPOINT: capture count exhausted");
    auto replacement=scene.checkpoint(frame+1);
    saved.swap(replacement);
    nextFrame=frame+1;
    ++captures;
}

void Checkpoints::restore(Scene& scene) {
    check(&scene==owner,"MR_FRAMEWORK_CHECKPOINT: restore requires the original scene");
    check(restores<std::numeric_limits<unsigned>::max(),"MR_FRAMEWORK_CHECKPOINT: restore count exhausted");
    // nextFrame is a marker for where the snapshot came from. Do not
    // replace the caller's current absolute tick with this historical value.
    const auto snapshotFrame=scene.restoreCheckpoint(saved);
    check(snapshotFrame==nextFrame,"MR_FRAMEWORK_CHECKPOINT: restored frame marker mismatch");
    ++restores;
}

Json Checkpoints::inspect() const {
    return {{"captures",captures},{"restores",restores},{"next_frame",nextFrame}};
}
}
