#pragma once
#include <stdint.h>
namespace AsusCtx2 {
enum Result : unsigned { Guard, Unmapped, Different, Header, Changed, Target, Count };
static inline bool canonical(uint64_t p) {
    return (p >> 47) == 0x1ffffULL && !(p & 4095ULL) && p <= UINT64_MAX-8191ULL;
}
template<class Cpu, class Gpu, class Read, class Flush>
inline Result attempt(uint64_t base, uint32_t page, Cpu cpu, Gpu gpu, Read read, Flush flush) {
    if (!canonical(base) || page < 2 || page >= (1U<<20)) return Unmapped;
    const auto va=base+4096ULL;
    const uint64_t first=gpu(page);
    const auto ppn=cpu(va);
    if (!(first&1) || !ppn || first==UINT64_MAX) return Unmapped;
    if ((first & 0x0000fffffffff000ULL)!=(uint64_t(ppn)<<12)) return Different;
    if (gpu(page)!=first || cpu(va)!=ppn) return Changed;
    // Only take the short path for an existing LRI header. GEM fill and
    // unknown images continue through the original full writeback path.
    if ((read(va)&0x1f801000U)!=0x11001000U) return Header;
    if (gpu(page)!=first || cpu(va)!=ppn) return Changed;
    flush(va);
    if (gpu(page)!=first || cpu(va)!=ppn) return Changed;
    return Target;
}
}
