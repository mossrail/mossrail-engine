#pragma once

#include "physics/rigid_shape2d.hpp"

namespace pixel::rigid_shape2d {

struct ExtendedContact { Vec normal; double depth; Vec point; };

// Shapes must have passed validateExtended before entering the hot narrow phase.
std::optional<ExtendedContact> extendedCollision(const Body&,const Body&);
double extendedRadius(const Shape&);
double extendedInertia(const Shape&,double mass);
void validateExtended(const Shape&);

}
