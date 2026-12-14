#pragma once
#include "author/io.hpp"

namespace pixel::author {
using Mask = std::vector<uint8_t>;
void polygon(Mask& result,Point size,const Json& vertices,uint8_t value,bool worldCoordinates=false);
Pixel lightColor(Pixel base,Pixel lamp,double strength);
bool occluded(const Mask& shadow,Point size,Point from,Point to);
}
