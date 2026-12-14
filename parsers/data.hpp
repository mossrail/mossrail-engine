#pragma once
#include <filesystem>
#include <nlohmann/json.hpp>
#include <string_view>

namespace pixel {
using Json = nlohmann::json;
std::string readText(const std::filesystem::path& path);
Json readJson(const std::filesystem::path& path);
Json readData(const std::filesystem::path& path);
void writeText(const std::filesystem::path& path, std::string_view text);
}
