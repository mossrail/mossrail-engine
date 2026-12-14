#pragma once

#include "parsers/data.hpp"
#include "core/ecs_entity.hpp"
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <string_view>
#include <vector>

namespace pixel::ecs {

enum class Field { boolean, integer, number, string };

// Field types are runtime-reflected; components are finite flat records.
// Mutations and queries are single-threaded (synchronize externally).
class World {
public:
    using Schema = std::map<std::string, Field, std::less<>>;

    void define(std::string type, Schema schema);
    Entity spawn();
    void destroy(Entity entity);
    bool alive(Entity entity) const noexcept;
    void set(Entity entity, std::string_view type, Json data);
    bool remove(Entity entity, std::string_view type);
    bool defined(std::string_view type) const noexcept;
    std::size_t queryCost(const std::vector<std::string>& all, std::size_t filterSize) const;
    const Json* get(Entity entity, std::string_view type) const;
    std::vector<Entity> query(const std::vector<std::string>& all,
                              const std::vector<std::string>& none,
                              std::uint32_t offset,
                              std::uint32_t limit,
                              std::uint32_t& total) const;
    std::size_t resolveTransforms2D();
    Json snapshot() const;
    static World restore(const Json& snapshot);
private:
    struct Slot { std::uint32_t generation{1}; bool alive{}; };
    struct Type { Schema schema; std::map<std::uint32_t, Json> rows; };
    std::vector<Slot> slots_;
    std::set<std::uint32_t> live_, free_;
    std::map<std::string, Type, std::less<>> types_;
    std::size_t rowCount_{};
    void require(Entity entity) const;
    Type& type(std::string_view);
    const Type& type(std::string_view) const;
};

// Import a validated editor scene graph as ECS rows; source is not modified.
World sceneWorld(const Json& scene);
int main(int argc, char** argv);
}  // namespace pixel::ecs
