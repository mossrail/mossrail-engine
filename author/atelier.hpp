#pragma once
#include "author/io.hpp"

namespace pixel::author {
Json atelier(const Path& input,const Path& output,bool execute,const Path& cache={});
}
