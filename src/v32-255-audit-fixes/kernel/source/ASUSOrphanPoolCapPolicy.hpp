#pragma once
#include <stdint.h>

namespace ASUSOrphanPoolCapPolicy {

static constexpr uint64_t kUnlimitedMaxBytes = ~0ULL;
static constexpr uint64_t kCappedSysMemMaxBytes = 0ULL;     // XE-NOORPHAN forces getMemory()->nullptr; prune all completed dead entries on 60s sweep
static constexpr uint32_t kCappedSysMemTimeoutTicks = 120U; // 120 * 250ms = 30s (vs Apple default 0x12c0 = 4800 ticks = 20 min)

struct Decision {
    bool applied;
    uint64_t outMaxBytes;
    uint32_t outTimeoutTicks;
};

static inline Decision evaluate(bool noOrphanActive,
                                bool capDisabledByArg,
                                uint64_t inMaxBytes,
                                uint32_t inTimeoutTicks) {
    // Only cap the reusable SysMemory pool (VidMemory pool initializes with maxBytes=~0ULL, timeout=0).
    if (!noOrphanActive || capDisabledByArg || inMaxBytes == kUnlimitedMaxBytes || inTimeoutTicks == 0U) {
        return {false, inMaxBytes, inTimeoutTicks};
    }
    const uint64_t outMax = (inMaxBytes < kCappedSysMemMaxBytes) ? inMaxBytes : kCappedSysMemMaxBytes;
    const uint32_t outTo  = (inTimeoutTicks < kCappedSysMemTimeoutTicks) ? inTimeoutTicks : kCappedSysMemTimeoutTicks;
    return {true, outMax, outTo};
}

} // namespace ASUSOrphanPoolCapPolicy
