static_assert(sizeof(void*) == 4 && sizeof(unsigned) == 4);
extern "C" unsigned mossrail_build_probe(unsigned tick) noexcept {
    return (tick * 1664525u + 1013904223u) >> 24;
}
