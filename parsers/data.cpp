#include "parsers/data.hpp"
#include <fstream>
#include <set>
#include <stdexcept>

namespace pixel {
std::string readText(const std::filesystem::path& path) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file) throw std::runtime_error("cannot open " + path.string());
    auto size = file.tellg();
    if (size < 0 || size > 8 * 1024 * 1024) throw std::runtime_error("invalid text size: " + path.string());
    std::string result(static_cast<size_t>(size), '\0');
    file.seekg(0);
    if (!file.read(result.data(), size)) throw std::runtime_error("cannot read " + path.string());
    return result;
}

Json readJson(const std::filesystem::path& path) {
    try {
        std::vector<std::set<std::string>> keys;
        return Json::parse(readText(path), [&](int depth, Json::parse_event_t event, Json& value) {
            size_t level = static_cast<size_t>(depth);
            if (level > 64) throw std::runtime_error("JSON nesting exceeds 64 levels");
            if (event == Json::parse_event_t::object_start) {
                keys.resize(level + 1);
                keys[level].clear();
            }
            if (event == Json::parse_event_t::key && !keys.at(level - 1).insert(value.get<std::string>()).second)
                throw std::runtime_error("duplicate key: " + value.get<std::string>());
            return true;
        });
    } catch (const std::exception& e) {
        throw std::runtime_error(path.string() + ": " + e.what());
    }
}

void writeText(const std::filesystem::path& path, std::string_view text) {
    std::ofstream file(path, std::ios::binary);
    file.write(text.data(), static_cast<std::streamsize>(text.size()));
    file.close();
    if (!file) throw std::runtime_error("cannot write " + path.string());
}
}
