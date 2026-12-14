#pragma once
#include <filesystem>
#include <string_view>

namespace pixel::project_manifest {
struct SourceRoot {
    std::filesystem::path path;
    bool manifestMode = false;
};
struct Source {
    SourceRoot root;
    std::filesystem::path entry;
};
Source resolve(const std::filesystem::path& input);
std::filesystem::path strictFile(const std::filesystem::path& root,std::string_view relative);
}
