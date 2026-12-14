#include "core/kernel_memory.hpp"
#include <array>
#include <cassert>
#include <cstdint>
#include <memory>

using namespace pixel::kernel;
struct alignas(32) Tracked {
    int* live;
    explicit Tracked(int* counter,bool reject=false):live(counter) {
        if (reject) throw 1;
        ++*live;
    }
    ~Tracked() noexcept { --*live; }
};

int main() {
    Arena<128> arena;
    assert(arena.allocate(3,1));
    const auto mark=arena.mark();
    auto* aligned=arena.allocate(32,64);
    assert(aligned && reinterpret_cast<std::uintptr_t>(aligned)%64==0);
    assert(!arena.allocate(64,64) && !arena.allocate(1,3) && !arena.allocate(0));
    assert(arena.stats().peak==96 && arena.stats().failed==3);
    assert(!arena.rewind(97) && arena.rewind(mark) && arena.allocate(32,64)==aligned);
    arena.reset();
    assert(arena.stats().used==0 && arena.stats().peak==96 && arena.stats().allocations==3);

    int live=0;
    {
        Pool<Tracked,2> pool,foreign;
        try { static_cast<void>(pool.create(&live,true)); assert(false); } catch (int) {}
        auto a=pool.create(&live), b=pool.create(&live);
        assert(a && b && live==2 && !pool.create(&live));
        assert(reinterpret_cast<std::uintptr_t>(pool.get(*a))%32==0);
        assert(!foreign.get(*a) && pool.release(*a) && !pool.release(*a));
        auto c=pool.create(&live);
        assert(c && c->index==a->index && c->generation!=a->generation && !pool.get(*a));
        const auto stat=pool.stats();
        assert(stat.live==2 && stat.peak==2 && stat.created==3 && stat.released==1 && stat.rejected==2);
    }
    assert(live==0);

    constexpr std::array<std::int16_t,19> a={-32768,32767,3,-5,511,-99,123,110,8,2,3,4,5,6,7,8,9,10,-32768};
    constexpr std::array<std::int16_t,19> b={-1,1,-3,8,4,1,-123,0,-1,4,7,-9,1,-17,3,2,1,0,32767};
    std::array<std::int16_t,19> vector{},scalar{};
    const auto actual=saturating_add(a,b,vector);
    const auto ref=saturating_add(a,b,scalar,true);
    assert(vector==scalar && vector[0]==-32768 && vector[1]==32767 && vector.back()==-1);
    assert(ref.vector_elements==0 && actual.elements==19);
#if defined(__SSE2__)
    assert(actual.vector_elements==16 && actual.backend=="sse2");
#else
    assert(actual.vector_elements==0 && actual.backend=="scalar");
#endif
    auto in_place=a;
    saturating_add(in_place,b,in_place);
    assert(in_place==scalar);
    bool rejected=false;
    try {
        saturating_add(std::span(in_place).first(10),std::span(b).first(10),std::span(in_place).subspan(1,10));
    } catch (const std::invalid_argument&) { rejected=true; }
    assert(rejected);
}
