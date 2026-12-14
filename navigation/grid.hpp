#pragma once
#include "core/types.hpp"
namespace pixel::navigation {
enum class Diagonal { never, noCornerCut };
// Same optimal cost. PreferGoal can choose a different equal-cost path.
enum class TieBreak { legacy, preferGoal };
struct Path { std::vector<Point> cells; int cost{}; };
Path findPath(const Map& map, Point start, Point goal, Diagonal diagonal, TieBreak tie = TieBreak::legacy);
int main(int argc, char** argv);
}
