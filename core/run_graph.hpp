#pragma once
#include "core/project.hpp"

namespace pixel {
// Like run(), with an optional read-only observer of each reported native frame.
void runWithGraph(const Project& project, const Options& options, const std::vector<Input>& input,
                  const std::filesystem::path& graphPath, bool neutralLighting = false);
}
