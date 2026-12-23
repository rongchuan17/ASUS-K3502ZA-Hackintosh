#ifndef ASUS_BCS_IMAGE_TRACE_HPP
#define ASUS_BCS_IMAGE_TRACE_HPP
#include <stdint.h>
#include <stddef.h>

// Bounded, CPU-memory-only snapshots. A committed record is a time window,
// not an atomic GPU/CPU snapshot. Never write to the source image.
namespace ASUSBcsImageTrace {
struct Record {
    uint32_t begin, phase;
    uint64_t startNs;
    uint32_t contextId, tag, descLo, descHi;
    uint32_t memoryOptions, bufferBytes, headBefore, tailBefore;
    uint32_t headAfter, tailAfter, reserved0[2];
    uint64_t endNs;
    uint32_t end, reserved1;
    uint32_t pphwsp[64];       // image + 0x0000 .. 0x00ff
    uint32_t context[256];     // image + 0x1000 .. 0x13ff
};
static_assert(offsetof(Record, pphwsp) == 80, "BCS image metadata ABI");
static_assert(sizeof(Record) == 1360, "BCS image record ABI");
struct Buffer {
    uint32_t magic = 0x35494342, version = 1, capacity = 16, next = 0;
    uint32_t recordBytes = sizeof(Record), pphwspBytes = 256,
             contextBytes = 1024, reserved = 0;
    Record records[16] = {};
    bool full() const { return __atomic_load_n(&next, __ATOMIC_RELAXED) >= 16u; }
    Record *reserve() {
        if (__atomic_load_n(&next, __ATOMIC_RELAXED) >= 16) return nullptr;
        uint32_t slot = __atomic_fetch_add(&next, 1, __ATOMIC_RELAXED);
        if (slot >= 16) return nullptr;
        auto &r = records[slot];
        r.begin = slot + 1;
        return &r;
    }
    static void commit(Record &r) {
        __atomic_store_n(&r.end, r.begin, __ATOMIC_RELEASE);
    }
};
static_assert(sizeof(Buffer) == 21792, "BCS image buffer ABI");
}
#endif
