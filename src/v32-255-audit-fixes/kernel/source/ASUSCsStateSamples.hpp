#ifndef ASUS_CS_STATE_SAMPLES_HPP
#define ASUS_CS_STATE_SAMPLES_HPP

#include <stdint.h>

namespace ASUSCsStateSamples {
// Zero disables sampling. Each slot captures at most once per observation period.
// A busy slot drops the observation; display and submission callbacks never wait.
template <class Snapshot> struct Slot {
    uint32_t busy {};
    uint32_t period {};
    Snapshot values {};

    template <class Read> void observe(const uint32_t &requested, Read read) {
        const uint32_t target = __atomic_load_n(&requested, __ATOMIC_RELAXED);
        if (!target || target == __atomic_load_n(&period, __ATOMIC_RELAXED))
            return;
        if (__atomic_exchange_n(&busy, 1u, __ATOMIC_ACQUIRE))
            return;
        if (target == __atomic_load_n(&requested, __ATOMIC_RELAXED) &&
            target != __atomic_load_n(&period, __ATOMIC_RELAXED)) {
            values = read();
            __atomic_store_n(&period, target, __ATOMIC_RELAXED);
        }
        __atomic_store_n(&busy, 0u, __ATOMIC_RELEASE);
    }

    bool copy(Snapshot &out, uint32_t &observed) {
        if (__atomic_exchange_n(&busy, 1u, __ATOMIC_ACQUIRE))
            return false;
        observed = __atomic_load_n(&period, __ATOMIC_RELAXED);
        if (observed)
            out = values;
        __atomic_store_n(&busy, 0u, __ATOMIC_RELEASE);
        return observed != 0;
    }
};

struct Streamer {
    uint32_t current, port0, port1, port2, port3, flags, state, status;
};
struct Display {
    uint32_t dpsm, config, rc;
};

template<class T> static inline T field(const uint8_t *object, unsigned offset) {
    return *reinterpret_cast<const volatile T *>(object + offset);
}
static inline Display readDisplay(const uint8_t *object) {
    return {field<uint32_t>(object, 0x1458), field<uint32_t>(object, 0x1190),
            field<uint8_t>(object, 0x1474)};
}
static inline Streamer readStreamer(const uint8_t *object) {
    return {field<uint32_t>(object, 0x50), field<uintptr_t>(object, 0x30) != 0,
            field<uintptr_t>(object, 0x38) != 0, field<uintptr_t>(object, 0x40) != 0,
            field<uintptr_t>(object, 0x48) != 0, field<uint8_t>(object, 0x1c00),
            field<uint32_t>(object, 0x1c38), field<uint8_t>(object, 0x1c3c)};
}
}
#endif
