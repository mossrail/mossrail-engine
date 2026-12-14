#pragma once
#include "core/project.hpp"
#include "parsers/data.hpp"
#include <optional>

namespace pixel::checkpoint {
struct Restore {
    Json state;
    bool backup;
};
std::string projectSignature(const Project& project);
struct Slot {
    explicit Slot(const std::filesystem::path& root,const std::string& name,const Project& project);
    ~Slot();
    Slot(const Slot&)=delete;
    Slot& operator=(const Slot&)=delete;
    void requireVacant() const;
    Restore load();
    void save(const Json& state);
private:
    std::string name, signature;
    std::optional<std::string> previous;
    int directory{-1}, lock{-1};
};
}
