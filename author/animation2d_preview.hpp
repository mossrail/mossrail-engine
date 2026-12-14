#pragma once
#include "author/rig.hpp"

namespace pixel::author::animation2d {
// Write native-resolution poses and optional adjacent-frame onion previews
// under the caller's freshly created bundle stage.
Json writePreview(const Path& dir,const Rig& rig,const Palette& palette,
                  const std::vector<RigPose>& poses,const std::vector<int>& requested,bool onion);
}
