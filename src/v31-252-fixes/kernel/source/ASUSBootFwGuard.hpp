#ifndef ASUS_BOOT_FW_GUARD_HPP
#define ASUS_BOOT_FW_GUARD_HPP

#include <stdint.h>

namespace ASUSBootFwGuard {

// Unified ForceWake ACK sample validity: 0xFFFFFFFF indicates an unpowered,
// unmapped, or bus-faulted MMIO read and must never satisfy any ACK bit check.
static inline bool isValidAckSample(uint32_t sample) {
    return sample != UINT32_MAX;
}

static inline bool isValidAckMatch(uint32_t sample, uint32_t mask, uint32_t expected) {
    return sample != UINT32_MAX && (sample & mask) == expected;
}

// Polls a dedicated ForceWake ACK bit (e.g. requester bit 5) up to maxIters times,
// plus one final sample after the last delay. Rejects 0xFFFFFFFF samples and tracks
// invalid samples separately from timeouts.
template <class ReadAckFn, class DelayFn>
static inline bool waitAckBit(ReadAckFn readAck, DelayFn delayUs, uint32_t ackMask, int maxIters,
                              uint32_t delayStepUs, uint32_t *timeoutCounter,
                              uint32_t *invalidCounter = nullptr) {
    for (int i = 0; i < maxIters; ++i) {
        const uint32_t sample = readAck();
        if (!isValidAckSample(sample)) {
            if (invalidCounter) {
                __atomic_fetch_add(invalidCounter, 1u, __ATOMIC_RELAXED);
            }
        } else if ((sample & ackMask) != 0u) {
            return true;
        }
        delayUs(delayStepUs);
    }
    const uint32_t sample = readAck();
    if (!isValidAckSample(sample)) {
        if (invalidCounter) {
            __atomic_fetch_add(invalidCounter, 1u, __ATOMIC_RELAXED);
        }
    } else if ((sample & ackMask) != 0u) {
        return true;
    }
    if (timeoutCounter) {
        __atomic_fetch_add(timeoutCounter, 1u, __ATOMIC_RELAXED);
    }
    return false;
}

// Bit 31 is reserved for ACK telemetry, independently of the raw register.
static inline uint32_t encodePostWriteAck(uint32_t raw, uint32_t ack, uint32_t ackMask) {
    constexpr uint32_t marker = 1u << 31;
    const bool validAck = isValidAckSample(raw) && isValidAckSample(ack) && (ack & ackMask) != 0u;
    return (raw & ~marker) | (validAck ? marker : 0u);
}

// Guarded non-masked RMW (e.g. GEN11_SUBSLICE_UNIT_LEVEL_CLKGATE 0x9524):
// Refuses to write back when pre-read returns 0xFFFFFFFF (unpowered / unmapped well),
// preventing catastrophic all-ones overwrite of clock-gating bits.
template <class ReadFn, class WriteFn>
static inline bool safeNonMaskedRmwSet(ReadFn rd, WriteFn wr, uint32_t setBits, uint32_t &outPost) {
    const uint32_t pre = rd();
    if (pre == 0xFFFFFFFFu) {
        outPost = pre;
        return false;
    }
    wr(pre | setBits);
    outPost = rd();
    return true;
}

} // namespace ASUSBootFwGuard
#endif
