#pragma once
#include "core/kernel_simd.hpp"
// Fixed-capacity native primitives. Callers own thread synchronization.
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <limits>
#include <optional>
#include <span>
#include <stdexcept>
#include <string_view>
#include <type_traits>
#include <utility>
#if defined(__SSE2__)
#include <emmintrin.h>
#endif

namespace pixel::kernel {

template<std::size_t Bytes, std::size_t Alignment = 64>
class Arena {
    static_assert(Bytes > 0 && Bytes <= 16 * 1024 * 1024);
    static_assert(Alignment >= alignof(std::max_align_t) && Alignment <= 4096
                  && (Alignment & (Alignment-1)) == 0);
    alignas(Alignment) std::array<std::byte, Bytes> storage_{};
public:
    struct Stats { std::size_t used{}, peak{}, allocations{}, failed{}; };
private:
    Stats stats_{};
public:
    Arena() = default;
    Arena(const Arena&) = delete;
    Arena& operator=(const Arena&) = delete;

    [[nodiscard]] void* allocate(std::size_t size, std::size_t alignment=alignof(std::max_align_t)) noexcept {
        const auto reject = [&]() noexcept -> void* { ++stats_.failed; return nullptr; };
        if (!size || !alignment || alignment > Alignment || (alignment & (alignment-1)))
            return reject();
        const auto start = (stats_.used + alignment-1) & ~(alignment-1);
        if (start > Bytes || size > Bytes-start) return reject();
        stats_.used=start+size;
        stats_.peak=std::max(stats_.used,stats_.peak);
        ++stats_.allocations;
        return storage_.data()+start;
    }

    [[nodiscard]] std::size_t mark() const noexcept { return stats_.used; }
    // Only marks obtained from this arena in its current allocation scope are
    // valid inputs. Callers destroy placed nontrivial objects before rewind.
    bool rewind(std::size_t mark) noexcept {
        if (mark > stats_.used) return false;
        stats_.used=mark;
        return true;
    }
    void reset() noexcept { stats_.used=0; }
    [[nodiscard]] Stats stats() const noexcept { return stats_; }
};

template<class T, std::size_t N>
class Pool {
    static_assert(N>0 && N<=65536 && std::is_nothrow_destructible_v<T>);
    struct Slot { std::optional<T> object; std::uint32_t generation{1}; };
    std::array<Slot,N> slots_{};
    std::array<std::uint32_t,N> free_{};
    std::size_t available_{N};
public:
    struct Handle {
        std::uint32_t index{}, generation{};
        const Pool* owner{};
        friend bool operator==(const Handle&,const Handle&) = default;
    };
    struct Stats { std::size_t live{}, peak{}, created{}, released{}, rejected{}, retired{}; };
private:
    Stats stats_{};
public:
    Pool() {
        for (std::size_t i=0;i<N;++i)
            free_[i]=static_cast<std::uint32_t>(N-1-i);
    }
    Pool(const Pool&) = delete;
    Pool& operator=(const Pool&) = delete;

    template<class... Args>
    [[nodiscard]] std::optional<Handle> create(Args&&... args) {
        if (!available_) { ++stats_.rejected; return std::nullopt; }
        const auto index=free_[available_-1];
        auto& slot=slots_[index];
        // Do not consume the free slot if the caller's constructor throws.
        slot.object.emplace(std::forward<Args>(args)...);
        --available_;
        ++stats_.live; ++stats_.created;
        stats_.peak=std::max(stats_.live,stats_.peak);
        return Handle{index,slot.generation,this};
    }
    [[nodiscard]] const T* get(Handle h) const noexcept {
        if (h.owner!=this || h.index>=N) return nullptr;
        const auto& slot=slots_[h.index];
        return h.generation==slot.generation && slot.object ? &*slot.object : nullptr;
    }
    [[nodiscard]] T* get(Handle h) noexcept {
        return const_cast<T*>(std::as_const(*this).get(h));
    }
    bool release(Handle h) noexcept {
        if (!get(h)) { ++stats_.rejected; return false; }
        auto& slot=slots_[h.index];
        slot.object.reset();
        --stats_.live; ++stats_.released;
        if (slot.generation==std::numeric_limits<std::uint32_t>::max()) {
            ++stats_.retired;
        } else {
            ++slot.generation;
            free_[available_++]=h.index;
        }
        return true;
    }
    [[nodiscard]] Stats stats() const noexcept { return stats_; }
};

struct SimdReport { std::size_t elements{},vector_elements{}; std::string_view backend; };

inline SimdReport saturating_add(std::span<const std::int16_t> a,std::span<const std::int16_t> b,
                                 std::span<std::int16_t> output,bool force_scalar=false) {
    if (a.size()!=b.size() || a.size()!=output.size())
        throw std::invalid_argument("kernel spans must have equal length");
    const auto overlaps=[&](auto input) {
        if (input.empty() || input.data()==output.data()) return false;
        const std::less<const std::int16_t*> before;
        return before(input.data(),output.data()+output.size())
            && before(output.data(),input.data()+input.size());
    };
    if (overlaps(a) || overlaps(b)) throw std::invalid_argument("kernel spans must not partly overlap");
    std::size_t i=0;
#if defined(__SSE2__)
    if (!force_scalar) {
        for (;a.size()-i >= 8;i+=8) {
            const auto x=_mm_loadu_si128(reinterpret_cast<const __m128i*>(a.data()+i));
            const auto y=_mm_loadu_si128(reinterpret_cast<const __m128i*>(b.data()+i));
            _mm_storeu_si128(reinterpret_cast<__m128i*>(output.data()+i),_mm_adds_epi16(x,y));
        }
    }
#elif defined(__ARM_NEON)
    if (!force_scalar) {
        for (;a.size()-i>=8;i+=8)
            detail::saturating_add_neon8(a.data()+i,b.data()+i,output.data()+i);
    }
#else
    static_cast<void>(force_scalar);
#endif
    const auto vector_elements=i;
    for (;i<a.size();++i) {
        const auto wide=std::int32_t(a[i])+std::int32_t(b[i]);
        output[i]=static_cast<std::int16_t>(std::clamp(wide,std::int32_t(-32768),std::int32_t(32767)));
    }
#if defined(__SSE2__)
    constexpr std::string_view vector_backend="sse2";
#elif defined(__ARM_NEON)
    constexpr std::string_view vector_backend="neon";
#else
    constexpr std::string_view vector_backend="scalar";
#endif
    return {a.size(),vector_elements,vector_elements ? vector_backend : "scalar"};
}
} // namespace pixel::kernel
