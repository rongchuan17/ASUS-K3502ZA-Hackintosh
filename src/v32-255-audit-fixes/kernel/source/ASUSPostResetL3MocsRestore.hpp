#pragma once
#include <stdint.h>

// Restores Gen12 / ADL-P render-domain L3 cacheability (LNCFCMOCS 0xB020..0xB09C),
// L3 allocation (0xB134/0xB138), and boot-only render/L3 chicken registers that
// AppleIntelTGLGraphics programs in IGMemoryManager::initCache() (0x00fe1a) and
// IntelAccelerator::startGraphicsEngine() (0x25100) but omits from _rcsResetRegisters
// (0xb0110) and _ccsResetRegisters (0xbee00).
//
// Without this restoration, GDRST(0x2) (GEN11_GRDOM_RENDER) resets LNCFCMOCS[0..31]
// to 0 (L3 cache bypass / uncached DRAM), causing severe WindowServer / CoreAnimation
// drag & resize stutter (~60%+ GPU busy at 1500 MHz) after surviving a GPU reset
// until the next full reboot.
//
// Safety contract:
//  - Never hardcodes register values: snapshots live healthy pre-reset values only
//    when RCU_MODE is valid and Apple's L3 WB LNCFCMOCS entries (0xB060..0xB08C) are
//    populated.
//  - Idempotent diff-only writes: writes ONLY registers whose live post-GDRST value
//    actually changed relative to the golden snapshot.
//  - Masked registers use surgical (diff << 16) | (target & diff) write-enable masks
//    so unchanged/reserved bits are never touched.
//  - Zero overhead on normal operation without GPU resets.
namespace ASUSPostResetL3MocsRestore {

constexpr uint32_t kLncfBase = 0xB020u;
constexpr uint32_t kLncfCount = 32u;       // 0xB020..0xB09C (64 L3 MOCS entries)
constexpr uint32_t kGlobalMocsBase = 0x4000u;
constexpr uint32_t kGlobalMocsCount = 64u; // 0x4000..0x40FC (64 Global MOCS entries)

struct RegSpec {
    uint32_t offset;
    bool masked;
};

// Boot-only render/L3 registers verified from AppleIntelTGLGraphics
// IntelTGLMemoryManager::initGTL3Layout (0x4ba56) and
// IntelAccelerator::startGraphicsEngine (0x25100..0x25bdb) that are absent
// from _rcsResetRegisters (0xb0110). All fall in FORCEWAKE_RENDER (held via
// SafeForceWake(acc, true, 7) during reset).
constexpr RegSpec kAuxRegs[] = {
    // Index 0 MUST stay 0xB134 for b134Pre/Wiped/Post telemetry.
    {0xB134u, false}, // initGTL3Layout (0x4ba65): L3ALLOC (0xD0000020)
    {0xB138u, false}, // initGTL3Layout (0x4ba6f)
    {0xB000u, false}, // startGraphicsEngine (0x25762): GEN8_L3SQCREG1 / SCRATCH1
    {0xB100u, false}, // startGraphicsEngine (0x256fd): GEN8_L3CNTLREG
    {0xB104u, false}, // startGraphicsEngine (0x25bdb): GEN8_L3SQCREG2
    {0xB118u, false}, // startGraphicsEngine (0x2526b)
    {0xB11Cu, false}, // startGraphicsEngine (0x25710)
    {0xB404u, false}, // startGraphicsEngine (0x251f5)
    {0xB43Cu, false}, // startGraphicsEngine (0x2527d)
    {0x94D4u, false}, // startGraphicsEngine (0x25602/0x2562d/0x25830)
    {0x9528u, false}, // startGraphicsEngine (0x257e0)
    {0x2214u, false}, // startGraphicsEngine (0x251af)
    {0x2248u, false}, // startGraphicsEngine (0x25808)
    // Masked render-domain chicken registers (upper 16 bits = write-enable mask)
    {0x7014u, true},  // startGraphicsEngine (0x255b4/0x255cc/0x25919)
    {0x7300u, true},  // startGraphicsEngine (0x25242)
    {0x7304u, true},  // startGraphicsEngine (0x25256: bit 11; WA bit 9 layered after)
    {0xE180u, true},  // startGraphicsEngine (0x256d2)
    {0xE184u, true},  // startGraphicsEngine (0x25584)
    {0xE4F0u, true},  // startGraphicsEngine (0x2536b..0x253d8)
    {0xE5F0u, true},  // startGraphicsEngine (0x256a9)
    {0x5584u, true},  // startGraphicsEngine (0x25608)
    {0x25A4u, true},  // startGraphicsEngine (0x25612)
    {0x83A4u, true},  // startGraphicsEngine (0x256b9)
};
constexpr uint32_t kAuxCount = static_cast<uint32_t>(sizeof(kAuxRegs) / sizeof(kAuxRegs[0]));

constexpr uint32_t kDidLncf = 1u << 0;
constexpr uint32_t kDidAux = 1u << 1;
constexpr uint32_t kDidGlobalMocs = 1u << 2;

enum PassStatus : uint32_t {
    PassNone = 0u,
    PassNoSnapshot = 1u,
    PassCleanNoOp = 2u,
    PassRestoredOk = 3u,
    PassPartialUnreadable = 4u,
    PassVerifyFailed = 5u,
};

struct State {
    uint32_t hasGood;
    uint64_t deviceTag;
    uint32_t goodLncf[kLncfCount];
    uint32_t goodGlobalMocs[kGlobalMocsCount];
    uint32_t goodAux[kAuxCount];
    uint64_t goodGlobalValidMask;
    uint32_t goodAuxValidMask;

    uint32_t restorePasses;
    uint32_t lastLncfChanged;
    uint32_t lastLncfVerified;
    uint32_t lastOtherChanged;
    uint32_t lastOtherVerified;
    uint32_t lastMismatches;

    uint32_t passSeq;
    uint32_t lastPassStatus;
    uint32_t lastUnreadableCount;
    uint32_t lastVerifyFailCount;
    uint32_t lastAlreadyOkCount;
    uint32_t lastSnapshotRejected;
    uint32_t lastB060Live;
    uint32_t lastB134Live;

    uint32_t b060Pre;
    uint32_t b060Wiped;
    uint32_t b060Post;
    uint32_t b134Pre;
    uint32_t b134Wiped;
    uint32_t b134Post;
};

static_assert(kAuxCount <= 32u, "goodAuxValidMask bit width");
static_assert(kGlobalMocsCount <= 64u, "goodGlobalValidMask bit width");

inline void resetForDevice(State &st, uint64_t newDeviceTag) {
    if (st.deviceTag == newDeviceTag) return;
    st = State{};
    st.deviceTag = newDeviceTag;
}

// Capture a golden healthy snapshot strictly BEFORE GDRST(0x2).
// Rejects unhealthy domains, bus faults (0xffffffff), or already-wiped LNCFCMOCS
// / L3ALLOC states so a corrupt or partially zeroed state can never overwrite a good snapshot.
template <class ReadFn>
inline bool snapshot(State &st, bool healthyDomain, ReadFn rd, uint64_t deviceTag = 0ULL) {
    if (deviceTag != 0ULL && st.deviceTag != 0ULL && st.deviceTag != deviceTag) {
        resetForDevice(st, deviceTag);
    }
    if (!healthyDomain) {
        __atomic_fetch_add(&st.lastSnapshotRejected, 1u, __ATOMIC_RELAXED);
        return false;
    }

    uint32_t lncf[kLncfCount] = {};
    uint32_t wbPopulated = 0u;
    for (uint32_t i = 0u; i < kLncfCount; ++i) {
        const uint32_t v = rd(kLncfBase + i * 4u);
        if (v == 0xffffffffu) {
            __atomic_fetch_add(&st.lastSnapshotRejected, 1u, __ATOMIC_RELAXED);
            return false;
        }
        lncf[i] = v;
        // Entries 16..27 (0xB060..0xB08C) hold Apple's L3 WB MOCS pairs (0x00300030).
        if (i >= 16u && i <= 27u && v != 0u) ++wbPopulated;
    }
    // Primary L3 WB MOCS entry 0xB060 (index 16) must be populated, and >= 8 of 16..27 nonzero.
    if (lncf[16] == 0u || wbPopulated < 8u) {
        __atomic_fetch_add(&st.lastSnapshotRejected, 1u, __ATOMIC_RELAXED);
        return false;
    }
    // Never downgrade any previously captured non-zero WB slot (0xB060..0xB08C) to zero.
    if (st.hasGood != 0u) {
        for (uint32_t i = 16u; i <= 27u; ++i) {
            if (st.goodLncf[i] != 0u && lncf[i] == 0u) {
                __atomic_fetch_add(&st.lastSnapshotRejected, 1u, __ATOMIC_RELAXED);
                return false;
            }
        }
    }

    uint32_t gmocs[kGlobalMocsCount] = {};
    uint64_t gmocsValid = 0ULL;
    for (uint32_t i = 0u; i < kGlobalMocsCount; ++i) {
        const uint32_t v = rd(kGlobalMocsBase + i * 4u);
        if (v != 0xffffffffu) {
            gmocs[i] = v;
            gmocsValid |= (1ULL << i);
        }
    }

    uint32_t aux[kAuxCount] = {};
    uint32_t auxValid = 0u;
    for (uint32_t i = 0u; i < kAuxCount; ++i) {
        const uint32_t v = rd(kAuxRegs[i].offset);
        if (v != 0xffffffffu) {
            aux[i] = kAuxRegs[i].masked ? (v & 0xffffu) : v;
            auxValid |= (1u << i);
        }
    }

    // Never downgrade a golden snapshot if L3ALLOC (0xB134) was already wiped to 0 or unreadable.
    if (st.hasGood != 0u && st.b134Pre != 0u && ((auxValid & 1u) == 0u || aux[0] == 0u)) {
        __atomic_fetch_add(&st.lastSnapshotRejected, 1u, __ATOMIC_RELAXED);
        return false;
    }

    for (uint32_t i = 0u; i < kLncfCount; ++i) st.goodLncf[i] = lncf[i];
    for (uint32_t i = 0u; i < kGlobalMocsCount; ++i) st.goodGlobalMocs[i] = gmocs[i];
    for (uint32_t i = 0u; i < kAuxCount; ++i) st.goodAux[i] = aux[i];
    st.goodGlobalValidMask = gmocsValid;
    st.goodAuxValidMask = auxValid;
    if (deviceTag != 0ULL) st.deviceTag = deviceTag;
    __atomic_store_n(&st.b060Pre, lncf[16], __ATOMIC_RELAXED);
    __atomic_store_n(&st.b134Pre, (auxValid & 1u) ? aux[0] : 0u, __ATOMIC_RELAXED);
    __atomic_store_n(&st.hasGood, 1u, __ATOMIC_RELEASE);
    return true;
}

// Idempotently restore any render-domain L3 / LNCFCMOCS / aux / Global MOCS
// registers whose live post-GDRST value differs from the golden snapshot.
// Always updates passSeq, lastPassStatus, unreadable and mismatch telemetry so
// unreadable registers (0xffffffff) and failed readbacks are never masked as clean.
template <class ReadFn, class WriteFn>
inline uint32_t restore(State &st, ReadFn rd, WriteFn wr) {
    if (__atomic_load_n(&st.hasGood, __ATOMIC_ACQUIRE) == 0u) {
        __atomic_store_n(&st.lastPassStatus, PassNoSnapshot, __ATOMIC_RELAXED);
        __atomic_fetch_add(&st.passSeq, 1u, __ATOMIC_RELEASE);
        return 0u;
    }

    uint32_t did = 0u;
    uint32_t lncfChanged = 0u, lncfVerified = 0u;
    uint32_t otherChanged = 0u, otherVerified = 0u;
    uint32_t alreadyOk = 0u;
    uint32_t unreadable = 0u;
    uint32_t verifyFail = 0u;
    uint32_t b060Wiped = st.b060Pre, b060Post = st.b060Pre, b060Live = st.b060Pre;
    uint32_t b134Wiped = st.b134Pre, b134Post = st.b134Pre, b134Live = st.b134Pre;

    // 1. Restore LNCFCMOCS[0..31] (0xB020..0xB09C)
    for (uint32_t i = 0u; i < kLncfCount; ++i) {
        const uint32_t reg = kLncfBase + i * 4u;
        const uint32_t live = rd(reg);
        if (i == 16u) {
            b060Live = live;
            b060Wiped = live;
            b060Post = live;
        }
        if (live == 0xffffffffu) {
            ++unreadable;
            continue;
        }
        if (live == st.goodLncf[i]) {
            ++alreadyOk;
            continue;
        }
        ++lncfChanged;
        wr(reg, st.goodLncf[i]);
        const uint32_t post = rd(reg);
        if (i == 16u) b060Post = post;
        if (post == st.goodLncf[i]) ++lncfVerified;
        else ++verifyFail;
    }
    if (lncfChanged) did |= kDidLncf;

    // 2. Restore boot-only L3 / render control & masked chicken registers
    for (uint32_t i = 0u; i < kAuxCount; ++i) {
        if ((st.goodAuxValidMask & (1u << i)) == 0u) continue;
        const uint32_t reg = kAuxRegs[i].offset;
        const uint32_t live = rd(reg);
        if (i == 0u) {
            b134Live = live;
            b134Wiped = live;
            b134Post = live;
        }
        if (live == 0xffffffffu) {
            ++unreadable;
            continue;
        }
        if (kAuxRegs[i].masked) {
            const uint32_t target = st.goodAux[i] & 0xffffu;
            const uint32_t diff = (live ^ target) & 0xffffu;
            if (diff == 0u) {
                ++alreadyOk;
                continue;
            }
            ++otherChanged;
            wr(reg, (diff << 16) | (target & diff));
            const uint32_t post = rd(reg);
            if (post != 0xffffffffu && (post & 0xffffu) == target) ++otherVerified;
            else ++verifyFail;
        } else {
            if (live == st.goodAux[i]) {
                ++alreadyOk;
                continue;
            }
            ++otherChanged;
            wr(reg, st.goodAux[i]);
            const uint32_t post = rd(reg);
            if (i == 0u) b134Post = post;
            if (post == st.goodAux[i]) ++otherVerified;
            else ++verifyFail;
        }
    }
    if (otherChanged) did |= kDidAux;

    // 3. Restore any GLOBAL_MOCS[0..63] (0x4000..0x40FC) entry if altered
    uint32_t gmocsChanged = 0u;
    for (uint32_t i = 0u; i < kGlobalMocsCount; ++i) {
        if ((st.goodGlobalValidMask & (1ULL << i)) == 0ULL) continue;
        const uint32_t reg = kGlobalMocsBase + i * 4u;
        const uint32_t live = rd(reg);
        if (live == 0xffffffffu) {
            ++unreadable;
            continue;
        }
        if (live == st.goodGlobalMocs[i]) {
            ++alreadyOk;
            continue;
        }
        ++gmocsChanged;
        ++otherChanged;
        wr(reg, st.goodGlobalMocs[i]);
        const uint32_t post = rd(reg);
        if (post == st.goodGlobalMocs[i]) ++otherVerified;
        else ++verifyFail;
    }
    if (gmocsChanged) did |= kDidGlobalMocs;

    const uint32_t totalMismatches = verifyFail + unreadable;
    const uint32_t status =
        (verifyFail != 0u) ? PassVerifyFailed :
        (unreadable != 0u) ? PassPartialUnreadable :
        (did != 0u) ? PassRestoredOk : PassCleanNoOp;

    __atomic_store_n(&st.lastAlreadyOkCount, alreadyOk, __ATOMIC_RELAXED);
    __atomic_store_n(&st.lastUnreadableCount, unreadable, __ATOMIC_RELAXED);
    __atomic_store_n(&st.lastVerifyFailCount, verifyFail, __ATOMIC_RELAXED);
    __atomic_store_n(&st.lastB060Live, b060Live, __ATOMIC_RELAXED);
    __atomic_store_n(&st.lastB134Live, b134Live, __ATOMIC_RELAXED);
    __atomic_store_n(&st.lastPassStatus, status, __ATOMIC_RELAXED);

    if (did != 0u || unreadable != 0u || verifyFail != 0u) {
        __atomic_store_n(&st.lastLncfChanged, lncfChanged, __ATOMIC_RELAXED);
        __atomic_store_n(&st.lastLncfVerified, lncfVerified, __ATOMIC_RELAXED);
        __atomic_store_n(&st.lastOtherChanged, otherChanged, __ATOMIC_RELAXED);
        __atomic_store_n(&st.lastOtherVerified, otherVerified, __ATOMIC_RELAXED);
        __atomic_store_n(&st.lastMismatches, totalMismatches, __ATOMIC_RELAXED);
        __atomic_store_n(&st.b060Wiped, b060Wiped, __ATOMIC_RELAXED);
        __atomic_store_n(&st.b060Post, b060Post, __ATOMIC_RELAXED);
        __atomic_store_n(&st.b134Wiped, b134Wiped, __ATOMIC_RELAXED);
        __atomic_store_n(&st.b134Post, b134Post, __ATOMIC_RELAXED);
        if (did != 0u) {
            __atomic_fetch_add(&st.restorePasses, 1u, __ATOMIC_RELEASE);
        }
    }
    __atomic_fetch_add(&st.passSeq, 1u, __ATOMIC_RELEASE);
    return did;
}

} // namespace ASUSPostResetL3MocsRestore
