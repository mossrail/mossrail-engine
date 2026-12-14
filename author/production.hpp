#pragma once
#include "author/io.hpp"

namespace pixel::author {
void liveScene(const Path& input,const Path& log,const Path& saves={});
Json renderScene(const Path& input,const Path& output,int seek,bool debug);
Json renderTrailer(const Path& input,const Path& output,bool mp4);
Json verifyLegacy(const Path& path);
Json explainBuild(const Path& file,const Path& cache);
}
