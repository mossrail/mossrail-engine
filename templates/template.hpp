#pragma once
#include "core/project.hpp"
#include "parsers/data.hpp"

namespace pixel {
using Path = std::filesystem::path;
void platformer(const Path& root, Json& project);
void topdown(const Path& root, Json& project);
void roguelike(const Path& root, Json& project);
void music(const Path& root, Json& project, const std::array<std::string_view, 4>& tracks,
           std::string_view scale);
void inputScript(const Path& root, Json events);
void art(const Path& root, std::string_view name, Point pivot, std::array<int,4> hitbox,
         const std::vector<Pose>& poses);
}
