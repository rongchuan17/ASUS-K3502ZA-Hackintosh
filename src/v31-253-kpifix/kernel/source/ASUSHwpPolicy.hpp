#ifndef ASUS_HWP_POLICY_HPP
#define ASUS_HWP_POLICY_HPP

#include <stdint.h>

// Pure hardware HWP request policy for Intel hybrid Alder Lake / Raptor Lake under XCPM.
//
// Background (macOS 26.7.1 / Comet Lake 0xA5 CPUID spoof, machdep.xcpm.pcps_mode=0):
// XCPM assumes a single package-wide frequency domain and writes a non-zero Desired_Performance
// to IA32_HWP_REQUEST (MSR 0x774) only on the local CPU that triggered the package P-state
// transition. On Alder Lake (4 independent P-core PLLs + 2 independent E-core cluster PLLs),
// untouched cores keep stale idle Desired_Performance (e.g. 8 -> 0.69 GHz P / 0.80 GHz E),
// which disables hardware autonomous selection and freezes those cores under full load.
//
// Autonomous mode (Desired_Performance = 0, Minimum = Lowest_Perf, Maximum = Highest_Perf,
// EPP = configured preference) delegates per-core/per-cluster frequency scaling to Intel's
// hardware P-unit while preserving idle LFM/C8/C10 power savings and EPP power profiles.
namespace ASUSHwpPolicy {

static constexpr uint64_t kPackageControlBit = 1ULL << 42;

static inline uint64_t computeRequest(
    uint64_t cur774,
    uint32_t cap771Lo,
    int32_t eppOverride,
    bool autonomous) {
    if (cur774 & kPackageControlBit) {
        return cur774; // Package control active: leave untouched
    }

    const uint32_t hi = cap771Lo & 0xffu;
    const uint32_t lo = (cap771Lo >> 24) & 0xffu;
    const uint32_t curMin = static_cast<uint32_t>(cur774 & 0xffu);
    const uint32_t curMax = static_cast<uint32_t>((cur774 >> 8) & 0xffu);
    const uint32_t curDes = static_cast<uint32_t>((cur774 >> 16) & 0xffu);
    const uint32_t curEpp = static_cast<uint32_t>((cur774 >> 24) & 0xffu);

    const uint32_t effEpp = (eppOverride >= 0 && eppOverride <= 255)
        ? static_cast<uint32_t>(eppOverride)
        : curEpp;

    if (autonomous) {
        uint32_t effMin = curMin;
        uint32_t effMax = curMax;
        uint32_t effDes = curDes;
        if (hi >= 1u && hi < 0xffu) {
            if (lo >= 1u && lo <= hi) {
                effMin = lo;
            } else if (curMin >= 1u && curMin <= hi) {
                effMin = curMin;
            } else {
                effMin = 1u;
            }
            effMax = hi;
            effDes = 0u; // Hardware autonomous HWP selection
        }
        return (cur774 & ~0xFFFFFFFFULL)
             | static_cast<uint64_t>(effMin)
             | (static_cast<uint64_t>(effMax) << 8)
             | (static_cast<uint64_t>(effDes) << 16)
             | (static_cast<uint64_t>(effEpp) << 24);
    }

    // Legacy v27 behavior: hybrid P-core HWP rescale (when hi > max) + EPP override
    uint64_t nv = cur774;
    if (curMax && hi > curMax && hi < 0xffu) {
        uint32_t d = curDes ? (curDes * hi + curMax / 2u) / curMax : 0u;
        if (d > hi) d = hi;
        nv = (nv & ~0xFFFF00ULL) | (static_cast<uint64_t>(hi) << 8) | (static_cast<uint64_t>(d) << 16);
    }
    if (eppOverride >= 0 && eppOverride <= 255) {
        nv = (nv & ~0xFF000000ULL) | (static_cast<uint64_t>(effEpp) << 24);
    }
    return nv;
}

} // namespace ASUSHwpPolicy

#endif
