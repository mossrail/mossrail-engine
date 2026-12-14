#pragma once
#include "author/io.hpp"

namespace pixel::author {
double silhouetteDistance(const Image& a,const Image& b);
Json reviewChoices(const Path& input,const Path& output);
Json reviewCharacter(const Path& input,const Path& output);
Json exportBrand(const Path& input,const Path& output);
}
