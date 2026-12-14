#include "parsers/data.hpp"
#include <tomlplusplus/toml.hpp>
#include <stdexcept>

namespace pixel {
namespace {
Json convert(const toml::node& node, int depth = 0) {
    if (depth > 64) throw std::runtime_error("TOML nesting exceeds 64 levels");
    switch (node.type()) {
    case toml::node_type::table: {
        Json result = Json::object();
        for (const auto& [key, entry] : *node.as_table()) result[std::string(key.str())] = convert(entry, depth + 1);
        return result;
    }
    case toml::node_type::array: {
        Json result = Json::array();
        for (const auto& entry : *node.as_array()) result.push_back(convert(entry, depth + 1));
        return result;
    }
    case toml::node_type::string: return node.as_string()->get();
    case toml::node_type::integer: return node.as_integer()->get();
    case toml::node_type::floating_point: return node.as_floating_point()->get();
    case toml::node_type::boolean: return node.as_boolean()->get();
    default: throw std::runtime_error("unsupported TOML type (use numeric/string/boolean/table/array values)");
    }
}
}
Json readData(const std::filesystem::path& path) {
    if (path.extension() == ".toml") return convert(toml::parse(readText(path), path.string()));
    return readJson(path);
}
}
