// S4 prototype: hardware-worker admission only. No IOKit/MMIO in this class.
// One atomic word makes closing admission and counting admitted workers indivisible.
// The framework must serialize systemWillSleep/systemDidWake for this accelerator.
#pragma once
#include <stdint.h>

struct ASUSPMWorkerGate {
    static constexpr uint64_t Closed = 1ULL << 63;
    static constexpr uint64_t Readers = 0xffffffffULL;
    static constexpr uint64_t EpochMask = 0x7fffffffULL;
    uint64_t word = 0;       // closed:1, epoch:31, admitted workers:32
    uint64_t ready = 0;      // epoch:32, wake-returned:bit0, engine-ready:bit1
    uint64_t phase = 0;      // epoch:32, 1=draining,2=sleep-returned,3=waking

    uint64_t state() const { return __atomic_load_n(&word, __ATOMIC_ACQUIRE); }
    uint32_t epoch() const { return static_cast<uint32_t>((state() >> 32) & EpochMask); }
    uint32_t active() const { return static_cast<uint32_t>(state() & Readers); }
    bool closed() const { return (state() & Closed) != 0; }
    bool enter() {
        uint64_t old = state();
        while (!(old & Closed) && (old & Readers) != Readers) {
            if (__atomic_compare_exchange_n(&word, &old, old + 1, false,
                                            __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) return true;
        }
        return false;
    }
    void leave() { __atomic_fetch_sub(&word, 1, __ATOMIC_RELEASE); }
    uint32_t beginSleep() {
        uint64_t old = state(), next;
        do {
            uint64_t e = (((old >> 32) & EpochMask) + 1) & EpochMask;
            next = Closed | (e << 32) | (old & Readers);
        } while (!__atomic_compare_exchange_n(&word, &old, next, false,
                                              __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE));
        uint32_t e = static_cast<uint32_t>((next >> 32) & EpochMask);
        __atomic_store_n(&ready, static_cast<uint64_t>(e) << 32, __ATOMIC_RELEASE);
        __atomic_store_n(&phase, (static_cast<uint64_t>(e) << 32) | 1, __ATOMIC_RELEASE);
        return e;
    }
    void sleepReturned(uint32_t e) {
        __atomic_store_n(&phase, (static_cast<uint64_t>(e) << 32) | 2, __ATOMIC_RELEASE);
    }
    void wakeEntered(uint32_t e) {
        __atomic_store_n(&phase, (static_cast<uint64_t>(e) << 32) | 3, __ATOMIC_RELEASE);
    }
    bool markReady(uint32_t e, uint32_t bit) {
        uint64_t p = __atomic_load_n(&phase, __ATOMIC_ACQUIRE);
        if (static_cast<uint32_t>(p >> 32) != e || (p & Readers) < 2) return false;
        uint64_t r = __atomic_load_n(&ready, __ATOMIC_ACQUIRE);
        do {
            if (static_cast<uint32_t>(r >> 32) != e) return false;
        } while (!__atomic_compare_exchange_n(&ready, &r, r | bit, false,
                                              __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE));
        if (((r | bit) & 3) != 3) return false;
        // Never reopen a newer generation, or reopen with an admitted worker.
        uint64_t expected = Closed | (static_cast<uint64_t>(e) << 32);
        bool opened = __atomic_compare_exchange_n(&word, &expected,
                           static_cast<uint64_t>(e) << 32, false,
                           __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
        return opened;
    }
};

// Verifies only the two frozen, separately disassembled entry prefixes.
// This does not decode x86 or relocate arbitrary instructions.
namespace ASUSPMGateAudit {
static inline bool jumpBack(uintptr_t at, uintptr_t expected) {
    const auto *p = reinterpret_cast<const uint8_t *>(at);
    if (p[0] == 0xe9) {
        int32_t disp = 0; __builtin_memcpy(&disp, p + 1, sizeof(disp));
        return static_cast<int64_t>(at + 5) + disp == static_cast<int64_t>(expected);
    }
    if (p[0] == 0xff && p[1] == 0x25 && !p[2] && !p[3] && !p[4] && !p[5]) {
        uint64_t target = 0; __builtin_memcpy(&target, p + 6, sizeof(target));
        return target == expected;
    }
    return false;
}
static inline uint32_t verify(uintptr_t original, uintptr_t native,
                              const uint8_t *prefix, uint32_t longBytes) {
    if (!original) return 0;
    const auto *p = reinterpret_cast<const uint8_t *>(original);
    const uint32_t lengths[] = {5, 6, longBytes};
    for (auto n : lengths) {
        bool equal = true;
        for (uint32_t i = 0; i < n; ++i) {
            if (p[i] != prefix[i]) { equal = false; break; }
        }
        if (equal && jumpBack(original + n, native + n)) return n;
    }
    return 0;
}
}
