#pragma once
#include <stdint.h>
#include <stddef.h>

// Same 96-DW copy and V509 repair rules as B366. No allocation, logging, native
// calls, page table mutation, physical mapping or GPU power-state inference.
namespace ASUSDirectLrca {
static constexpr size_t Words=96, PageOffset=0x1000, SlotOffset=0x19000;
static constexpr size_t PageBytes=0x1000;
enum CopyResult { Invalid, AlreadyValid, SourceInvalid, Copied };
inline bool headerValid(uint32_t word) { return (word & 0x1f801000U)==0x11001000U; }
inline bool window(uintptr_t base, uint64_t bytes, uint64_t offset, uint64_t need,
                   uintptr_t &address) {
    address=0;
    if (!base || (base&3) || offset>bytes || need>bytes-offset ||
        offset>UINTPTR_MAX-base || need>UINTPTR_MAX-(base+offset)) return false;
    address=base+static_cast<uintptr_t>(offset); return true;
}
inline volatile uint32_t *source(uintptr_t cpu, uint64_t bytes) {
    uintptr_t address=0;
    return window(cpu,bytes,PageOffset,Words*sizeof(uint32_t),address)
        ? reinterpret_cast<volatile uint32_t *>(address) : nullptr;
}
inline volatile uint32_t *target(uintptr_t aperture, uint64_t bytes) {
    uintptr_t address=0;
    // Require the entire destination page to lie inside the existing BAR map.
    return window(aperture,bytes,SlotOffset,PageBytes,address)
        ? reinterpret_cast<volatile uint32_t *>(address) : nullptr;
}
inline bool repair(volatile uint32_t *page, uint32_t rcsStart, uint32_t rcsCtl) {
    if (!page || page[1]!=0x00ffffffU) return false;
    if (!rcsStart) rcsStart=0x402eb000U; // unchanged B366 compatibility rule
    for (size_t i=0;i<80;++i) page[i]=0;
    page[1]=0x11001005U; page[2]=0x2090; page[3]=0xffff0001U;
    page[4]=0x2034; page[5]=0; page[6]=0x2030; page[7]=0;
    page[8]=0x11001003U; page[9]=0x2038; page[10]=rcsStart;
    page[11]=0x2040; page[12]=rcsCtl|1U; page[80]=0x05000001U;
    return true;
}
inline CopyResult copy(volatile uint32_t *from, volatile uint32_t *to) {
    if (!from || !to) return Invalid;
    uint32_t image[Words];
    for (size_t i=0;i<Words;++i) image[i]=from[i];
    if (headerValid(to[1])) return AlreadyValid;
    if (!headerValid(image[1])) return SourceInvalid;
    for (size_t i=0;i<Words;++i) to[i]=image[i];
    return Copied;
}
}
