#pragma once

#include "core/ecs_entity.hpp"
#include <algorithm>
#include <cstdlib>
#include <limits>
#include <optional>
#include <tuple>
#include <utility>
#include <vector>

namespace pixel::ecs {
// Closed set of native component types, indexed by entity slot. No JSON,
// per-tick allocations, RTTI, exceptions or host-specific services on reads.
template<class... Components> class RuntimeWorld {
    static constexpr std::uint32_t none=std::numeric_limits<std::uint32_t>::max();
    struct Slot { std::uint32_t generation=1, next=none; bool live=false; };
    std::vector<Slot> slots;
    std::uint32_t freeHead=none;
    std::tuple<std::vector<std::optional<Components>>...> stores;

    template<class T> auto& store() noexcept { return std::get<std::vector<std::optional<T>>>(stores); }
    template<class T> const auto& store() const noexcept { return std::get<std::vector<std::optional<T>>>(stores); }
public:
    Entity spawn() {
        if(freeHead!=none){
            const auto i=freeHead;
            auto& slot=slots[i];
            freeHead=std::exchange(slot.next,none);
            slot.live=true;
            return {i,slot.generation};
        }
        if(slots.size()>=none) return {};
        const auto i=static_cast<std::uint32_t>(slots.size());
        slots.push_back({1,none,true});
        return {i,1};
    }

    bool alive(Entity e) const noexcept {
        return e.slot<slots.size()&&slots[e.slot].live&&slots[e.slot].generation==e.generation;
    }

    bool destroy(Entity e) noexcept {
        if(!alive(e))return false;
        std::apply([i=e.slot](auto&... rows){((i<rows.size()?rows[i].reset():void()),...);},stores);
        auto& old=slots[e.slot];
        old.live=false;
        if(old.generation==none)old.generation=0; // permanently retired
        else{
            ++old.generation;
            old.next=freeHead;
            freeHead=e.slot;
        }
        return true;
    }

    template<class T, class... Args> T* emplace(Entity e, Args&&... args) {
        if(!alive(e))return nullptr;
        auto& rows=store<T>();
        if(rows.size()<=e.slot)rows.resize(static_cast<std::size_t>(e.slot)+1);
        return &rows[e.slot].emplace(std::forward<Args>(args)...);
    }

    template<class T> const T* get(Entity e) const noexcept {
        const auto& rows=store<T>();
        return alive(e)&&e.slot<rows.size()&&rows[e.slot]? &*rows[e.slot]:nullptr;
    }
    template<class T> T* get(Entity e) noexcept {
        return const_cast<T*>(std::as_const(*this).template get<T>(e));
    }
    template<class T> const T& require(Entity e) const noexcept {
        if(const auto* value=get<T>(e))return *value;
        std::abort(); // internal invariant, not a JSON/public input path
    }
    template<class T> T& require(Entity e) noexcept {
        if(auto* value=get<T>(e))return *value;
        std::abort();
    }
    template<class T> bool remove(Entity e) noexcept {
        auto& rows=store<T>();
        if(!alive(e)||e.slot>=rows.size()||!rows[e.slot])return false;
        rows[e.slot].reset();
        return true;
    }
    // Deterministic slot order. Callback may modify values, not structure.
    template<class First,class... Rest,class F> void each(F&& function) {
        const auto n=std::min(slots.size(),store<First>().size());
        for(std::size_t i=0;i<n;++i){
            Entity e{static_cast<std::uint32_t>(i),slots[i].generation};
            if(get<First>(e)&&(get<Rest>(e)&&...))
                function(e,require<First>(e),require<Rest>(e)...);
        }
    }
};
}
