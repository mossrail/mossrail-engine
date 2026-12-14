#pragma once
#include <cstdint>

namespace pixel::ecs {
struct Entity {
    std::uint32_t slot{};
    std::uint32_t generation{};
    friend bool operator==(Entity, Entity) = default;
};
}
