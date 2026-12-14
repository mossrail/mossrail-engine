#include "core/kernel_simd.hpp"
extern "C" void mossrail_kernel_add_i16(const short* a,const short* b,short* out) {
    pixel::kernel::detail::saturating_add_neon8(a,b,out);
}
