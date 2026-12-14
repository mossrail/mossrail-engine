#pragma once
#include "parsers/data.hpp"
#include <cstdint>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>

namespace pixel::game::visual {
class Error : public std::runtime_error {
public:
    Error(std::string code, std::string location, std::string detail, Json extra=Json::object());
    const Json& diagnostic() const noexcept { return diagnostic_; }
private:
    Json diagnostic_;
};
class Graph {
public:
    explicit Graph(const Json& spec);
    [[nodiscard]] Json initial() const;
    [[nodiscard]] Json inspect() const;
    [[nodiscard]] Json run(const Json& inputs, const Json& state=nullptr,
                           int maxSteps=1024, int traceLimit=0) const;
private:
    struct Impl;
    std::shared_ptr<const Impl> impl_;
};
[[nodiscard]] Graph load(const std::filesystem::path& path);
class Session {
public:
    explicit Session(Graph graph, int maxSteps=1024);
    void observeFrame(const Json& report);
    void reset();
    [[nodiscard]] Json inspect() const;
private:
    Graph graph_;
    std::set<std::string> events_;
    int maxSteps_, lastFrame_=-1;
    std::uint64_t totalSignals_=0;
    Json state_, signals_=Json::array();
};
}
