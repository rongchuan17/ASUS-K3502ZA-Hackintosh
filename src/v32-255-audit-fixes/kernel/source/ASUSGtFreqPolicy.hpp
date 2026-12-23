#ifndef ASUS_GT_FREQ_POLICY_HPP
#define ASUS_GT_FREQ_POLICY_HPP

#include <stdint.h>

// Busy-aware + submit-rate adaptive GT minimum frequency floor policy for
// wrapSetGTFrequencyMMIO (v9bf2). Prevents low-submit-count heavy 3D/compute/video
// workloads from being throttled down to minFloorMhz while keeping idle/light UI
// workloads at lower GT clocks/voltages.
namespace ASUSGtFreqPolicy {

struct Config {
    uint32_t minFloorMhz = 600u;
    uint32_t midFloorMhz = 1050u;
    uint32_t maxFloorMhz = 1500u;
    uint32_t midBusyPct = 12u;
    uint32_t maxBusyPct = 35u;
    uint64_t heavyBatchNs = 6000000ULL;    // 6 ms live in-flight work (>70% of 120 Hz frame)
    uint64_t idleResetNs = 1000000000ULL;  // 1 s gap resets stale window
    uint32_t midSubmitsPerSec = 100u;
    uint32_t maxSubmitsPerSec = 300u;
    uint32_t instantBurstSubmits = 50u;
    uint64_t windowNs = 200000000ULL;      // 200 ms evaluation window
    uint32_t downHysteresis = 2u;          // require 2 calm windows (400 ms) before stepping down
    uint32_t minBusyPctForRateMax = 0u;    // 0 = legacy unconditional rate->max; >0 = require busyPct >= N for rate->max
};

struct State {
    bool initialized = false;
    uint64_t windowStartNs = 0;
    uint32_t windowStartSubmits = 0;
    uint64_t windowStartActiveNs = 0;
    uint32_t curFloorMhz = 1050u;
    uint32_t lastBusyPct = 0u;
    uint32_t calmStreak = 0u;
    uint32_t transitions = 0u;
};

static inline uint32_t clampMhz(int32_t mhz) {
    if (mhz <= 0) return 0u;
    if (mhz > 1500) return 1500u;
    return static_cast<uint32_t>(mhz);
}

static inline uint32_t selectAdaptiveFloorMhz(
    State &st,
    const Config &cfg,
    uint64_t nowNs,
    uint32_t totalSubmits,
    uint64_t totalActiveNs = 0ULL,
    uint64_t liveInFlightNs = 0ULL,
    bool computeActive = false) {
    const uint32_t minF = clampMhz(static_cast<int32_t>(cfg.minFloorMhz));
    const uint32_t rawMidF = clampMhz(static_cast<int32_t>(cfg.midFloorMhz));
    const uint32_t midF = (rawMidF < minF) ? minF : rawMidF;
    const uint32_t rawMaxF = clampMhz(static_cast<int32_t>(cfg.maxFloorMhz));
    const uint32_t maxF = (rawMaxF < midF) ? midF : rawMaxF;
    const bool heavy = computeActive || (liveInFlightNs >= cfg.heavyBatchNs);

    if (!st.initialized || nowNs < st.windowStartNs) {
        st.initialized = true;
        st.windowStartNs = nowNs;
        st.windowStartSubmits = totalSubmits;
        st.windowStartActiveNs = totalActiveNs;
        st.curFloorMhz = heavy ? maxF : midF;
        st.lastBusyPct = 0u;
        st.calmStreak = 0u;
        return st.curFloorMhz;
    }

    if (st.curFloorMhz < minF) st.curFloorMhz = minF;
    else if (st.curFloorMhz > maxF) st.curFloorMhz = maxF;

    const uint32_t deltaSubmits = totalSubmits - st.windowStartSubmits;
    const uint64_t elapsedNs = nowNs - st.windowStartNs;
    const uint64_t deltaActiveNs =
        (totalActiveNs >= st.windowStartActiveNs) ? (totalActiveNs - st.windowStartActiveNs) : 0ULL;

    // After a long idle gap (>1s), reset window cleanly without triggering false submit burst.
    if (elapsedNs > cfg.idleResetNs) {
        st.windowStartNs = nowNs;
        st.windowStartSubmits = totalSubmits;
        st.windowStartActiveNs = totalActiveNs;
        st.lastBusyPct = heavy ? 100u : 0u;
        st.calmStreak = 0u;
        const uint32_t nextFloor = heavy ? maxF
                                 : (liveInFlightNs > 0ULL ? midF : minF);
        if (nextFloor != st.curFloorMhz) {
            st.curFloorMhz = nextFloor;
            st.transitions++;
        }
        return st.curFloorMhz;
    }

    // Immediate boost for heavy single-batch / compute / low-submit-rate GPU work (3D/Compute/Video).
    if (heavy) st.calmStreak = 0u;
    if (heavy && st.curFloorMhz < maxF && elapsedNs < cfg.windowNs) {
        st.curFloorMhz = maxF;
        st.calmStreak = 0u;
        st.transitions++;
        return st.curFloorMhz;
    }

    // Immediate in-window submit-burst boost (strictly within windowNs; completed windows compute exact busyPct below).
    if (elapsedNs < cfg.windowNs && deltaSubmits > cfg.instantBurstSubmits) {
        uint32_t burstBusyPct = st.lastBusyPct;
        if (elapsedNs >= 10000000ULL) {
            const uint64_t cappedLive = (liveInFlightNs > elapsedNs) ? elapsedNs : liveInFlightNs;
            const uint64_t eff = (deltaActiveNs > cappedLive) ? deltaActiveNs : cappedLive;
            const uint64_t pct = (((eff > elapsedNs) ? elapsedNs : eff) * 100ULL) / elapsedNs;
            burstBusyPct = (pct > 100ULL) ? 100u : static_cast<uint32_t>(pct);
        }
        const uint32_t burstTarget =
            (cfg.minBusyPctForRateMax == 0u || burstBusyPct >= cfg.minBusyPctForRateMax) ? maxF : midF;
        if (st.curFloorMhz < burstTarget) {
            st.curFloorMhz = burstTarget;
            st.calmStreak = 0u;
            st.transitions++;
            st.windowStartNs = nowNs;
            st.windowStartSubmits = totalSubmits;
            st.windowStartActiveNs = totalActiveNs;
            return st.curFloorMhz;
        }
    }

    if (elapsedNs < cfg.windowNs) {
        return st.curFloorMhz;
    }

    const uint64_t ratePerSec = (static_cast<uint64_t>(deltaSubmits) * 1000000000ULL) / elapsedNs;
    const uint64_t cappedLiveNs = (liveInFlightNs > elapsedNs) ? elapsedNs : liveInFlightNs;
    const uint64_t effectiveActiveNs = (deltaActiveNs > cappedLiveNs) ? deltaActiveNs : cappedLiveNs;
    const uint64_t clampedActiveNs = (effectiveActiveNs > elapsedNs) ? elapsedNs : effectiveActiveNs;
    uint32_t busyPct = static_cast<uint32_t>((clampedActiveNs * 100ULL) / elapsedNs);
    if (busyPct > 100u) busyPct = 100u;

    st.lastBusyPct = busyPct;
    st.windowStartNs = nowNs;
    st.windowStartSubmits = totalSubmits;
    st.windowStartActiveNs = totalActiveNs;

    const bool rateMaxAllowed = (cfg.minBusyPctForRateMax == 0u) || (busyPct >= cfg.minBusyPctForRateMax);
    uint32_t target = minF;
    if (heavy || busyPct >= cfg.maxBusyPct || (ratePerSec >= cfg.maxSubmitsPerSec && rateMaxAllowed)) {
        target = maxF;
    } else if (busyPct >= cfg.midBusyPct || ratePerSec >= cfg.midSubmitsPerSec) {
        target = midF;
    }

    if (target > st.curFloorMhz) {
        st.curFloorMhz = target;
        st.calmStreak = 0u;
        st.transitions++;
    } else if (target < st.curFloorMhz) {
        st.calmStreak++;
        if (st.calmStreak >= cfg.downHysteresis) {
            st.curFloorMhz = target;
            st.calmStreak = 0u;
            st.transitions++;
        }
    } else {
        st.calmStreak = 0u;
    }

    return st.curFloorMhz;
}

static inline uint32_t applyFloorToMmioVal(uint32_t val, uint32_t floorMhz) {
    if (floorMhz == 0u) return val;
    if (floorMhz > 1500u) floorMhz = 1500u;
    const uint32_t ratio = (val & 0xfu) ? ((val >> 14) & 0x1ffu) : (val >> 23);
    const uint32_t piso = (floorMhz * 3u) / 50u; // 16.67 MHz units (Gen9+)
    if (ratio < piso) {
        return piso << 23;
    }
    return val;
}

} // namespace ASUSGtFreqPolicy

#endif
