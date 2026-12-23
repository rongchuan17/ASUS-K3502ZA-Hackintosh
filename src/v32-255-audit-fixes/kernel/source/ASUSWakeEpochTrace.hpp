#pragma once
#include <stdint.h>
#include <stddef.h>

// Observe-only monotonic wake-epoch correlation across display wake (5000/5001),
// plane hold/release decisions, first post-wake BCS batch, first/fault/latest BCS CSB,
// and all-channel IOAccel timeout + pending BCS capture.
// v3 ABI (v9aw): epoch-isolated entry snapshots (Scenarios A-C, F), multi-channel
// pending BCS mask (Scenario D), busy-path preservation (Scenario E), and
// non-overwriting first + last fault summaries per epoch (Scenario G).
namespace ASUSWakeEpochTrace {

static constexpr uint32_t Magic = 0x50454b57u; // 'WKEP'
static constexpr uint32_t Version = 3u;
static constexpr uint32_t Capacity = 16u;

enum PlaneSkipBits : uint32_t {
    SkipNoTimer        = 1u << 0,
    SkipSurfaceNonZero = 1u << 1,
    SkipNoFbMatch      = 1u << 2,
    SkipNoSavedSurface = 1u << 3,
    SkipCtrlDisabled   = 1u << 4,
    SkipLiveMismatch   = 1u << 5,
    SkipProgMismatch   = 1u << 6,
    SkipNoHbr2         = 1u << 7,
    SkipNoTraining     = 1u << 8,
    SkipWakeInactive   = 1u << 9,
};

struct TimeoutEntrySnapshot {
    uint32_t entryEpoch = 0u;
    uint32_t seq = 0u;
    uint64_t entryEpochStartNs = 0u;
    uint64_t entryNs = 0u;
    uint32_t csbEpoch = 0u;
    uint32_t csbIdx = 0xffffffffu;
    uint32_t csbLo = 0u;
    uint32_t csbTipo = 0u;
    uint64_t csbNs = 0u;
};

struct EpochRecord {
    uint32_t begin;
    uint32_t epoch;
    uint64_t wakeStartNs;
    uint64_t wakeEndNs;
    uint32_t prevState;
    uint32_t targetState;
    uint32_t wakeResult;
    uint32_t planeReleaseReason; // 0=none, 1=native-fresh-surface, 2=timer, 3=deferred-await-fresh
    uint64_t planeReleaseNs;
    uint32_t planeSurface;
    uint32_t planeHoldArmed;
    uint32_t planeHoldSkipReason;
    uint32_t firstBcsIdx;
    uint64_t firstBcsNs;
    uint32_t firstBcsStamp;
    uint32_t firstBcsCsbIdx;
    uint32_t firstBcsCsbLo;
    uint32_t firstBcsCsbTipo;
    uint64_t firstBcsCsbNs;
    // Latched once on the first timeout attributed to this wake epoch (Scenario G).
    uint32_t firstFaultBcsCsbIdx;
    uint32_t firstFaultBcsCsbLo;
    uint32_t firstFaultBcsCsbTipo;
    uint32_t firstFaultBcsCsbEpoch;
    uint64_t firstFaultBcsCsbNs;
    uint64_t firstTimeoutNs;
    uint32_t firstTimeoutIdx;
    uint32_t firstTimeoutSubmitted;
    uint32_t firstTimeoutReturned;
    uint32_t firstTimeoutCached;
    uint32_t firstPendingBcsIdx;
    uint32_t firstPendingBcsMask;
    uint32_t firstPendingBcsSubmitted;
    uint32_t firstPendingBcsReturned;
    uint32_t firstPendingBcsCached;
    uint32_t epochTimeoutCount;
    // Updated on the latest timeout attributed to this wake epoch.
    uint32_t faultBcsCsbIdx;
    uint32_t faultBcsCsbLo;
    uint32_t faultBcsCsbTipo;
    uint32_t faultBcsCsbEpoch;
    uint64_t faultBcsCsbNs;
    uint32_t bcsCsbIdx;
    uint32_t bcsCsbLo;
    uint32_t bcsCsbTipo;
    uint32_t pendingBcsMask;
    uint64_t timeoutNs;
    uint32_t timeoutIdx;
    uint32_t timeoutSubmitted;
    uint32_t timeoutReturned;
    uint32_t timeoutCached;
    uint32_t pendingBcsIdx;
    uint32_t pendingBcsSubmitted;
    uint32_t pendingBcsReturned;
    uint32_t pendingBcsCached;
    uint32_t lastTimeoutBusyPath;
    uint32_t end;
};
static_assert(sizeof(EpochRecord) == 256, "wake epoch record v3 ABI");

struct Buffer {
    uint32_t magic = Magic;
    uint32_t version = Version;
    uint32_t capacity = Capacity;
    uint32_t currentEpoch = 0u;
    uint32_t recordBytes = sizeof(EpochRecord);
    uint32_t wake5000Count = 0u;
    uint32_t wake5001Count = 0u;
    uint32_t wakeTimeoutCount = 0u;
    uint32_t bcsTimeoutCount = 0u;
    uint32_t nonBcsTimeoutCount = 0u;
    uint32_t busyTimeoutCount = 0u;
    uint32_t crossEpochTimeoutCount = 0u;
    uint64_t lastWakeStartNs = 0u;
    uint64_t lastWakeEndNs = 0u;
    uint64_t lastWakeDurationNs = 0u;
    uint32_t lastWakeResult = 0u;
    uint32_t lastPlaneReleaseReason = 0u;
    uint64_t lastPlaneReleaseNs = 0u;
    uint64_t lastPlaneReleaseDeltaNs = 0u;
    uint32_t lastPlaneHoldArmed = 0u;
    uint32_t lastPlaneHoldSkipReason = 0u;
    uint32_t firstBcsEpoch = 0u;
    uint32_t firstBcsIdx = 0u;
    uint64_t firstBcsNs = 0u;
    uint64_t firstBcsDeltaNs = 0u;
    uint32_t firstBcsStamp = 0u;
    uint32_t firstBcsCsbEpoch = 0u;
    uint32_t firstBcsCsbIdx = 0xffffffffu;
    uint32_t firstBcsCsbLo = 0u;
    uint32_t firstBcsCsbTipo = 0u;
    uint64_t firstBcsCsbNs = 0u;
    uint32_t lastBcsCsbEpoch = 0u;
    uint32_t lastBcsCsbIdx = 0xffffffffu;
    uint32_t lastBcsCsbLo = 0u;
    uint32_t lastBcsCsbTipo = 0u;
    uint64_t lastBcsCsbNs = 0u;
    // Current-epoch first timeout/fault latch (reset cleanly on every wake epoch).
    uint32_t firstTimeoutEpoch = 0u;
    uint32_t firstTimeoutIdx = 0xffffffffu;
    uint32_t firstTimeoutSubmitted = 0u;
    uint32_t firstTimeoutReturned = 0u;
    uint32_t firstTimeoutCached = 0u;
    uint64_t firstTimeoutDeltaNs = 0u;
    uint32_t firstFaultBcsCsbEpoch = 0u;
    uint32_t firstFaultBcsCsbIdx = 0xffffffffu;
    uint32_t firstFaultBcsCsbLo = 0u;
    uint32_t firstFaultBcsCsbTipo = 0u;
    uint64_t firstFaultBcsCsbNs = 0u;
    uint32_t firstPendingBcsIdx = 0xffffffffu;
    uint32_t firstPendingBcsMask = 0u;
    uint32_t firstPendingBcsSubmitted = 0u;
    uint32_t firstPendingBcsReturned = 0u;
    uint32_t firstPendingBcsCached = 0u;
    // Latest observed timeout/fault summary (with explicit epoch & seq tags).
    uint32_t faultBcsCsbEpoch = 0u;
    uint32_t faultBcsCsbIdx = 0xffffffffu;
    uint32_t faultBcsCsbLo = 0u;
    uint32_t faultBcsCsbTipo = 0u;
    uint64_t faultBcsCsbNs = 0u;
    uint32_t lastTimeoutEpoch = 0u;
    uint32_t lastTimeoutSeq = 0u;
    uint32_t lastTimeoutIdx = 0xffffffffu;
    uint32_t lastTimeoutSubmitted = 0u;
    uint32_t lastTimeoutReturned = 0u;
    uint32_t lastTimeoutCached = 0u;
    uint64_t lastTimeoutDeltaNs = 0u;
    uint64_t lastTimeoutNativeElapsedNs = 0u;
    uint32_t lastTimeoutBusyPath = 0u;
    uint32_t lastPendingBcsIdx = 0xffffffffu;
    uint32_t lastPendingBcsMask = 0u;
    uint32_t lastPendingBcsSubmitted = 0u;
    uint32_t lastPendingBcsReturned = 0u;
    uint32_t lastPendingBcsCached = 0u;
    uint32_t timeoutSeqGen = 0u;
    EpochRecord records[Capacity] = {};
};

static Buffer state;
static bool published = false;

static inline uint32_t currentEpochValue() {
    return __atomic_load_n(&state.currentEpoch, __ATOMIC_ACQUIRE);
}

static inline uint32_t gLastBcsCsbSeq = 0u;

inline uint32_t onWakeStart(uint32_t prevState, uint32_t targetState, uint64_t nowNs) {
    __atomic_fetch_add(&state.wake5000Count, 1u, __ATOMIC_RELAXED);
    uint32_t epoch = currentEpochValue();
    if (prevState != targetState && targetState == 2u) {
        epoch = __atomic_add_fetch(&state.currentEpoch, 1u, __ATOMIC_ACQ_REL);
        __atomic_store_n(&state.lastWakeStartNs, nowNs, __ATOMIC_RELEASE);
        __atomic_store_n(&state.lastWakeEndNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastWakeDurationNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastWakeResult, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastPlaneReleaseReason, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastPlaneReleaseNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastPlaneReleaseDeltaNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastPlaneHoldArmed, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastPlaneHoldSkipReason, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsEpoch, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsIdx, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsDeltaNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsStamp, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsCsbEpoch, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsCsbIdx, 0xffffffffu, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsCsbLo, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsCsbTipo, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstBcsCsbNs, 0u, __ATOMIC_RELAXED);
        // Scenario F fix: reset latest CSB and current-epoch first-timeout fields so a new
        // wake epoch never inherits the prior cycle's CSB timestamps or timeout snapshots.
        __atomic_store_n(&state.lastBcsCsbEpoch, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbIdx, 0xffffffffu, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbLo, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbTipo, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbNs, 0u, __ATOMIC_RELEASE);
        __atomic_store_n(&gLastBcsCsbSeq, 0u, __ATOMIC_RELEASE);
        __atomic_store_n(&state.firstTimeoutEpoch, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstTimeoutIdx, 0xffffffffu, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstTimeoutSubmitted, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstTimeoutReturned, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstTimeoutCached, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstTimeoutDeltaNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstFaultBcsCsbEpoch, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstFaultBcsCsbIdx, 0xffffffffu, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstFaultBcsCsbLo, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstFaultBcsCsbTipo, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstFaultBcsCsbNs, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstPendingBcsIdx, 0xffffffffu, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstPendingBcsMask, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstPendingBcsSubmitted, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstPendingBcsReturned, 0u, __ATOMIC_RELAXED);
        __atomic_store_n(&state.firstPendingBcsCached, 0u, __ATOMIC_RELEASE);

        auto &rec = state.records[(epoch - 1u) % Capacity];
        __atomic_store_n(&rec.begin, 0u, __ATOMIC_RELEASE);
        __atomic_store_n(&rec.end, 0u, __ATOMIC_RELEASE);
        rec = {};
        rec.epoch = epoch;
        rec.wakeStartNs = nowNs;
        rec.prevState = prevState;
        rec.targetState = targetState;
        rec.firstBcsCsbIdx = 0xffffffffu;
        rec.firstFaultBcsCsbIdx = 0xffffffffu;
        rec.firstTimeoutIdx = 0xffffffffu;
        rec.firstPendingBcsIdx = 0xffffffffu;
        rec.faultBcsCsbIdx = 0xffffffffu;
        rec.bcsCsbIdx = 0xffffffffu;
        rec.timeoutIdx = 0xffffffffu;
        rec.pendingBcsIdx = 0xffffffffu;
        __atomic_store_n(&rec.begin, epoch, __ATOMIC_RELEASE);
        __atomic_store_n(&rec.end, epoch, __ATOMIC_RELEASE);
    }
    return epoch;
}

inline uint32_t gRecWriters[Capacity]{};

static inline void beginRecUpdate(EpochRecord &rec, uint32_t slot) {
    if (__atomic_fetch_add(&gRecWriters[slot], 1u, __ATOMIC_ACQ_REL) == 0u) {
        __atomic_store_n(&rec.end, 0u, __ATOMIC_RELEASE);
    }
}
static inline void endRecUpdate(EpochRecord &rec, uint32_t slot, uint32_t epoch) {
    if (__atomic_sub_fetch(&gRecWriters[slot], 1u, __ATOMIC_ACQ_REL) == 0u) {
        __atomic_store_n(&rec.end, epoch, __ATOMIC_RELEASE);
    }
}

static inline void onWakeEnd(uint32_t epoch, uint32_t prevState, uint32_t targetState,
                             uint32_t result, uint64_t nowNs) {
    __atomic_fetch_add(&state.wake5001Count, 1u, __ATOMIC_RELAXED);
    if (epoch == 0u || prevState == targetState || targetState != 2u) return;
    auto &rec = state.records[(epoch - 1u) % Capacity];
    uint64_t startNs = 0u;
    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch) {
        startNs = rec.wakeStartNs;
    } else {
        startNs = __atomic_load_n(&state.lastWakeStartNs, __ATOMIC_ACQUIRE);
    }
    const uint64_t durNs = (startNs != 0u && nowNs >= startNs) ? (nowNs - startNs) : 0u;
    if (currentEpochValue() == epoch) {
        __atomic_store_n(&state.lastWakeEndNs, nowNs, __ATOMIC_RELEASE);
        __atomic_store_n(&state.lastWakeDurationNs, durNs, __ATOMIC_RELEASE);
        __atomic_store_n(&state.lastWakeResult, result, __ATOMIC_RELEASE);
    }
    const uint32_t slot = (epoch - 1u) % Capacity;
    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch) {
        beginRecUpdate(rec, slot);
        rec.wakeEndNs = nowNs;
        rec.wakeResult = result;
        endRecUpdate(rec, slot, epoch);
    }
}

static inline void onPlaneHoldDecision(bool armed, uint32_t skipReasonMask) {
    const uint32_t epoch = currentEpochValue();
    __atomic_store_n(&state.lastPlaneHoldArmed, armed ? 1u : 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPlaneHoldSkipReason, armed ? 0u : skipReasonMask, __ATOMIC_RELEASE);
    if (epoch == 0u) return;
    const uint32_t slot = (epoch - 1u) % Capacity;
    auto &rec = state.records[slot];
    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch) {
        beginRecUpdate(rec, slot);
        if (armed || rec.planeHoldArmed == 0u) {
            rec.planeHoldArmed = armed ? 1u : 0u;
            rec.planeHoldSkipReason = armed ? 0u : skipReasonMask;
        }
        endRecUpdate(rec, slot, epoch);
    }
}

static inline void onPlaneRelease(uint32_t reason, uint32_t surface, uint64_t nowNs,
                                  uint32_t expectedEpoch = 0u) {
    const uint32_t epoch = currentEpochValue();
    if (epoch == 0u) return;
    if (expectedEpoch != 0u && expectedEpoch != epoch) return;
    const uint32_t slot = (epoch - 1u) % Capacity;
    auto &rec = state.records[slot];
    const uint64_t startNs = (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch)
                                 ? rec.wakeStartNs
                                 : __atomic_load_n(&state.lastWakeStartNs, __ATOMIC_ACQUIRE);
    const uint64_t deltaNs = (startNs != 0u && nowNs >= startNs) ? (nowNs - startNs) : 0u;
    __atomic_store_n(&state.lastPlaneReleaseReason, reason, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPlaneReleaseNs, nowNs, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPlaneReleaseDeltaNs, deltaNs, __ATOMIC_RELEASE);

    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch) {
        beginRecUpdate(rec, slot);
        rec.planeReleaseReason = reason;
        rec.planeReleaseNs = nowNs;
        rec.planeSurface = surface;
        endRecUpdate(rec, slot, epoch);
    }
}

static inline void onBcsBatchSubmit(uint32_t idx, uint32_t stamp, uint64_t nowNs) {
    const uint32_t epoch = currentEpochValue();
    if (epoch == 0u) return;
    if (__atomic_load_n(&state.firstBcsEpoch, __ATOMIC_ACQUIRE) == epoch) return;
    const uint32_t prev = __atomic_exchange_n(&state.firstBcsEpoch, epoch, __ATOMIC_ACQ_REL);
    if (prev == epoch) return;
    const uint32_t slot = (epoch - 1u) % Capacity;
    auto &rec = state.records[slot];
    const uint64_t startNs = (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch)
                                 ? rec.wakeStartNs
                                 : __atomic_load_n(&state.lastWakeStartNs, __ATOMIC_ACQUIRE);
    const uint64_t deltaNs = (startNs != 0u && nowNs >= startNs) ? (nowNs - startNs) : 0u;
    if (currentEpochValue() != epoch) return;
    __atomic_store_n(&state.firstBcsIdx, idx, __ATOMIC_RELAXED);
    __atomic_store_n(&state.firstBcsStamp, stamp, __ATOMIC_RELAXED);
    __atomic_store_n(&state.firstBcsNs, nowNs, __ATOMIC_RELAXED);
    __atomic_store_n(&state.firstBcsDeltaNs, deltaNs, __ATOMIC_RELEASE);

    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch) {
        beginRecUpdate(rec, slot);
        rec.firstBcsIdx = idx;
        rec.firstBcsStamp = stamp;
        rec.firstBcsNs = nowNs;
        endRecUpdate(rec, slot, epoch);
    }
}

static inline void onBcsCsbObserve(uint32_t idx, uint32_t lo, uint32_t tipo, uint64_t nowNs) {
    const uint32_t epoch = currentEpochValue();
    if (epoch == 0u) {
        // Pre-first-wake CSB observation: stamp epoch 0 so timeout entry knows its origin.
        __atomic_fetch_add(&gLastBcsCsbSeq, 1u, __ATOMIC_ACQ_REL);
        __atomic_store_n(&state.lastBcsCsbIdx, idx, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbLo, lo, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbTipo, tipo, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbNs, nowNs, __ATOMIC_RELAXED);
        __atomic_store_n(&state.lastBcsCsbEpoch, 0u, __ATOMIC_RELEASE);
        __atomic_fetch_add(&gLastBcsCsbSeq, 1u, __ATOMIC_RELEASE);
        return;
    }

    // Re-check epoch around writes so an overlapping onWakeStart doesn't mix epochs.
    if (currentEpochValue() != epoch) return;
    __atomic_fetch_add(&gLastBcsCsbSeq, 1u, __ATOMIC_ACQ_REL);
    __atomic_store_n(&state.lastBcsCsbIdx, idx, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastBcsCsbLo, lo, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastBcsCsbTipo, tipo, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastBcsCsbNs, nowNs, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastBcsCsbEpoch, epoch, __ATOMIC_RELEASE);
    __atomic_fetch_add(&gLastBcsCsbSeq, 1u, __ATOMIC_RELEASE);

    bool latchedFirst = false;
    if (__atomic_load_n(&state.firstBcsCsbEpoch, __ATOMIC_ACQUIRE) != epoch) {
        const uint32_t prev = __atomic_exchange_n(&state.firstBcsCsbEpoch, epoch, __ATOMIC_ACQ_REL);
        if (prev != epoch && currentEpochValue() == epoch) {
            latchedFirst = true;
            __atomic_store_n(&state.firstBcsCsbIdx, idx, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstBcsCsbLo, lo, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstBcsCsbTipo, tipo, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstBcsCsbNs, nowNs, __ATOMIC_RELEASE);
        }
    }

    const uint32_t slot = (epoch - 1u) % Capacity;
    auto &rec = state.records[slot];
    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == epoch) {
        beginRecUpdate(rec, slot);
        if (latchedFirst) {
            rec.firstBcsCsbIdx = idx;
            rec.firstBcsCsbLo = lo;
            rec.firstBcsCsbTipo = tipo;
            rec.firstBcsCsbNs = nowNs;
        }
        rec.bcsCsbIdx = idx;
        rec.bcsCsbLo = lo;
        rec.bcsCsbTipo = tipo;
        endRecUpdate(rec, slot, epoch);
    }
}

// Scenario A/B/C/F fix: Capture pre-timeout epoch + pre-timeout BCS CSB state
// strictly BEFORE native eventTimeout/recovery executes.
static inline TimeoutEntrySnapshot captureTimeoutEntry(uint64_t entryNs) {
    TimeoutEntrySnapshot snap{};
    snap.entryEpoch = currentEpochValue();
    snap.entryNs = entryNs;
    snap.seq = __atomic_add_fetch(&state.timeoutSeqGen, 1u, __ATOMIC_ACQ_REL);
    if (snap.entryEpoch != 0u) {
        auto &rec = state.records[(snap.entryEpoch - 1u) % Capacity];
        snap.entryEpochStartNs = (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == snap.entryEpoch)
                                     ? rec.wakeStartNs
                                     : __atomic_load_n(&state.lastWakeStartNs, __ATOMIC_ACQUIRE);
    }
    uint32_t csbEpoch = 0u, csbIdx = 0xffffffffu, csbLo = 0u, csbTipo = 0u;
    uint64_t csbNs = 0u;
    for (int i = 0; i < 4; ++i) {
        const uint32_t s1 = __atomic_load_n(&gLastBcsCsbSeq, __ATOMIC_ACQUIRE);
        if (s1 & 1u) continue;
        csbEpoch = __atomic_load_n(&state.lastBcsCsbEpoch, __ATOMIC_ACQUIRE);
        csbIdx = __atomic_load_n(&state.lastBcsCsbIdx, __ATOMIC_RELAXED);
        csbLo = __atomic_load_n(&state.lastBcsCsbLo, __ATOMIC_RELAXED);
        csbTipo = __atomic_load_n(&state.lastBcsCsbTipo, __ATOMIC_RELAXED);
        csbNs = __atomic_load_n(&state.lastBcsCsbNs, __ATOMIC_ACQUIRE);
        const uint32_t s2 = __atomic_load_n(&gLastBcsCsbSeq, __ATOMIC_ACQUIRE);
        if (s1 == s2) break;
        csbIdx = 0xffffffffu;
    }

    const bool csbSameEpoch = (csbEpoch == snap.entryEpoch);
    const bool csbNotAfterTimeout = (csbNs != 0u && csbNs <= entryNs);
    const bool csbInEpochWindow =
        (snap.entryEpoch == 0u) || (snap.entryEpochStartNs == 0u) || (csbNs >= snap.entryEpochStartNs);
    if (csbIdx != 0xffffffffu && csbSameEpoch && csbNotAfterTimeout && csbInEpochWindow) {
        snap.csbEpoch = csbEpoch;
        snap.csbIdx = csbIdx;
        snap.csbLo = csbLo;
        snap.csbTipo = csbTipo;
        snap.csbNs = csbNs;
    }
    return snap;
}

static inline void onTimeoutEntry(const TimeoutEntrySnapshot &snap,
                                  uint32_t idx, uint32_t submitted, uint32_t returned,
                                  uint32_t cached,
                                  uint32_t pendingBcsIdx = 0xffffffffu,
                                  uint32_t pendingBcsMask = 0u,
                                  uint32_t pendingBcsSubmitted = 0u,
                                  uint32_t pendingBcsReturned = 0u,
                                  uint32_t pendingBcsCached = 0u,
                                  bool busyPath = false) {
    if (idx >= 64u) return;
    __atomic_fetch_add(&state.wakeTimeoutCount, 1u, __ATOMIC_RELAXED);
    if (idx >= 32u && idx < 36u) {
        __atomic_fetch_add(&state.bcsTimeoutCount, 1u, __ATOMIC_RELAXED);
    } else {
        __atomic_fetch_add(&state.nonBcsTimeoutCount, 1u, __ATOMIC_RELAXED);
    }
    if (busyPath) {
        __atomic_fetch_add(&state.busyTimeoutCount, 1u, __ATOMIC_RELAXED);
    }

    const uint64_t deltaNs = (snap.entryEpoch != 0u && snap.entryEpochStartNs != 0u &&
                              snap.entryNs >= snap.entryEpochStartNs)
                                 ? (snap.entryNs - snap.entryEpochStartNs)
                                 : 0u;

    // Update latest timeout summary (entry values before native reset mutates them).
    __atomic_store_n(&state.faultBcsCsbEpoch, snap.csbEpoch, __ATOMIC_RELAXED);
    __atomic_store_n(&state.faultBcsCsbIdx, snap.csbIdx, __ATOMIC_RELAXED);
    __atomic_store_n(&state.faultBcsCsbLo, snap.csbLo, __ATOMIC_RELAXED);
    __atomic_store_n(&state.faultBcsCsbTipo, snap.csbTipo, __ATOMIC_RELAXED);
    __atomic_store_n(&state.faultBcsCsbNs, snap.csbNs, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutEpoch, snap.entryEpoch, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutSeq, snap.seq, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutIdx, idx, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutSubmitted, submitted, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutReturned, returned, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutCached, cached, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutDeltaNs, deltaNs, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutNativeElapsedNs, 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastTimeoutBusyPath, busyPath ? 1u : 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPendingBcsIdx, pendingBcsIdx, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPendingBcsMask, pendingBcsMask, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPendingBcsSubmitted, pendingBcsSubmitted, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPendingBcsReturned, pendingBcsReturned, __ATOMIC_RELAXED);
    __atomic_store_n(&state.lastPendingBcsCached, pendingBcsCached, __ATOMIC_RELEASE);

    if (snap.entryEpoch == 0u) return;

    // Scenario G fix: Latch first fault/timeout summary ONCE per wake epoch.
    if (__atomic_load_n(&state.firstTimeoutEpoch, __ATOMIC_ACQUIRE) != snap.entryEpoch) {
        const uint32_t prev =
            __atomic_exchange_n(&state.firstTimeoutEpoch, snap.entryEpoch, __ATOMIC_ACQ_REL);
        if (prev != snap.entryEpoch) {
            __atomic_store_n(&state.firstTimeoutIdx, idx, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstTimeoutSubmitted, submitted, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstTimeoutReturned, returned, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstTimeoutCached, cached, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstTimeoutDeltaNs, deltaNs, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstFaultBcsCsbEpoch, snap.csbEpoch, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstFaultBcsCsbIdx, snap.csbIdx, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstFaultBcsCsbLo, snap.csbLo, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstFaultBcsCsbTipo, snap.csbTipo, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstFaultBcsCsbNs, snap.csbNs, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstPendingBcsIdx, pendingBcsIdx, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstPendingBcsMask, pendingBcsMask, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstPendingBcsSubmitted, pendingBcsSubmitted, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstPendingBcsReturned, pendingBcsReturned, __ATOMIC_RELAXED);
            __atomic_store_n(&state.firstPendingBcsCached, pendingBcsCached, __ATOMIC_RELEASE);
        }
    }

    const uint32_t slot = (snap.entryEpoch - 1u) % Capacity;
    auto &rec = state.records[slot];
    if (__atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == snap.entryEpoch) {
        beginRecUpdate(rec, slot);
        if (__atomic_fetch_add(&rec.epochTimeoutCount, 1u, __ATOMIC_RELAXED) == 0u) {
            rec.firstFaultBcsCsbIdx = snap.csbIdx;
            rec.firstFaultBcsCsbLo = snap.csbLo;
            rec.firstFaultBcsCsbTipo = snap.csbTipo;
            rec.firstFaultBcsCsbEpoch = snap.csbEpoch;
            rec.firstFaultBcsCsbNs = snap.csbNs;
            rec.firstTimeoutNs = snap.entryNs;
            rec.firstTimeoutIdx = idx;
            rec.firstTimeoutSubmitted = submitted;
            rec.firstTimeoutReturned = returned;
            rec.firstTimeoutCached = cached;
            rec.firstPendingBcsIdx = pendingBcsIdx;
            rec.firstPendingBcsMask = pendingBcsMask;
            rec.firstPendingBcsSubmitted = pendingBcsSubmitted;
            rec.firstPendingBcsReturned = pendingBcsReturned;
            rec.firstPendingBcsCached = pendingBcsCached;
        }
        rec.faultBcsCsbIdx = snap.csbIdx;
        rec.faultBcsCsbLo = snap.csbLo;
        rec.faultBcsCsbTipo = snap.csbTipo;
        rec.faultBcsCsbEpoch = snap.csbEpoch;
        rec.faultBcsCsbNs = snap.csbNs;
        rec.pendingBcsMask = pendingBcsMask;
        rec.timeoutNs = snap.entryNs;
        rec.timeoutIdx = idx;
        rec.timeoutSubmitted = submitted;
        rec.timeoutReturned = returned;
        rec.timeoutCached = cached;
        rec.pendingBcsIdx = pendingBcsIdx;
        rec.pendingBcsSubmitted = pendingBcsSubmitted;
        rec.pendingBcsReturned = pendingBcsReturned;
        rec.pendingBcsCached = pendingBcsCached;
        rec.lastTimeoutBusyPath = busyPath ? 1u : 0u;
        endRecUpdate(rec, slot, snap.entryEpoch);
    }
}

static inline void onTimeoutComplete(const TimeoutEntrySnapshot &snap,
                                     uint32_t idx, uint32_t afterSubmitted,
                                     uint32_t afterReturned, uint32_t afterCached,
                                     uint64_t afterNs, bool haveAfterStamps = true) {
    if (idx >= 64u) return;
    if (currentEpochValue() != snap.entryEpoch) {
        __atomic_fetch_add(&state.crossEpochTimeoutCount, 1u, __ATOMIC_RELAXED);
    }
    const uint64_t nativeElapsedNs = (afterNs >= snap.entryNs) ? (afterNs - snap.entryNs) : 0u;
    if (__atomic_load_n(&state.lastTimeoutSeq, __ATOMIC_ACQUIRE) == snap.seq) {
        __atomic_store_n(&state.lastTimeoutNativeElapsedNs, nativeElapsedNs, __ATOMIC_RELAXED);
        if (haveAfterStamps) {
            __atomic_store_n(&state.lastTimeoutSubmitted, afterSubmitted, __ATOMIC_RELAXED);
            __atomic_store_n(&state.lastTimeoutReturned, afterReturned, __ATOMIC_RELAXED);
            __atomic_store_n(&state.lastTimeoutCached, afterCached, __ATOMIC_RELEASE);
        }
    }
    if (snap.entryEpoch == 0u) return;
    const uint32_t slot = (snap.entryEpoch - 1u) % Capacity;
    auto &rec = state.records[slot];
    if (haveAfterStamps && __atomic_load_n(&rec.epoch, __ATOMIC_ACQUIRE) == snap.entryEpoch &&
        rec.timeoutIdx == idx && rec.timeoutNs == snap.entryNs) {
        beginRecUpdate(rec, slot);
        rec.timeoutSubmitted = afterSubmitted;
        rec.timeoutReturned = afterReturned;
        rec.timeoutCached = afterCached;
        endRecUpdate(rec, slot, snap.entryEpoch);
    }
}

// Compatibility helper for host unit tests or legacy callers.
static inline void onTimeoutObserve(uint32_t idx, uint32_t submitted, uint32_t returned,
                                    uint32_t cached, uint64_t beforeNs, uint64_t afterNs,
                                    uint32_t pendingBcsIdx = 0xffffffffu,
                                    uint32_t pendingBcsSubmitted = 0u,
                                    uint32_t pendingBcsReturned = 0u,
                                    uint32_t pendingBcsCached = 0u,
                                    uint32_t pendingBcsMask = 0u,
                                    bool busyPath = false) {
    const uint32_t mask = pendingBcsMask
                              ? pendingBcsMask
                              : ((pendingBcsIdx >= 32u && pendingBcsIdx < 36u)
                                     ? (1u << (pendingBcsIdx - 32u))
                                     : 0u);
    const TimeoutEntrySnapshot snap = captureTimeoutEntry(beforeNs);
    onTimeoutEntry(snap, idx, submitted, returned, cached, pendingBcsIdx, mask,
                   pendingBcsSubmitted, pendingBcsReturned, pendingBcsCached, busyPath);
    onTimeoutComplete(snap, idx, submitted, returned, cached, afterNs, true);
}

} // namespace ASUSWakeEpochTrace
