#pragma once
// Native ARM64 vector primitive, freestanding-compilable.
#if defined(__ARM_NEON)
#include <arm_neon.h>
namespace pixel::kernel::detail {
inline void saturating_add_neon8(const short* left,const short* right,short* out) noexcept {
    const auto a=vld1q_s16(left),b=vld1q_s16(right);
    vst1q_s16(out,vqaddq_s16(a,b));
}
}
#endif
