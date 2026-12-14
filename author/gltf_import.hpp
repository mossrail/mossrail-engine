#pragma once
#include "author/io.hpp"
namespace pixel::author {
// Import the selected scene of a bounded static glTF 2.0/GLB as a new editable
// maquette document. No GL, network, or texture decoding is required.
Json importGltf(const Path& input, const Path& output);
}
