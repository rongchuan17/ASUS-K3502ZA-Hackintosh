#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "ASUSAdlpRenderWaRestore.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSPostResetL3MocsRestore.hpp"

// Real AppleIntelTGLGraphics tables generated from the live binary by tests/l3mocs.py
#include "apple_mocs_tables.inc"

struct WriteRec {
    uint32_t reg;
    uint32_t val;
};

struct FakeMmio {
    std::unordered_map<uint32_t, uint32_t> regs;
    std::unordered_set<uint32_t> maskedRegs;
    std::unordered_set<uint32_t> readFailRegs;
    std::unordered_set<uint32_t> roRegs;
    std::vector<WriteRec> writes;

    FakeMmio() {
        for (uint32_t i = 0; i < ASUSPostResetL3MocsRestore::kAuxCount; ++i) {
            if (ASUSPostResetL3MocsRestore::kAuxRegs[i].masked) {
                maskedRegs.insert(ASUSPostResetL3MocsRestore::kAuxRegs[i].offset);
            }
        }
        // Also masked registers used by xeRecExFix & ASUSAdlpRenderWaRestore
        for (uint32_t r : {0x14800u, 0xce90u, 0xe4f4u, 0x2050u, 0x1a050u, 0xe48cu, 0x20ecu, 0xe18cu, 0x2580u}) {
            maskedRegs.insert(r);
        }
    }

    uint32_t rd(uint32_t reg) const {
        if (readFailRegs.count(reg)) return 0xffffffffu;
        auto it = regs.find(reg);
        return it == regs.end() ? 0u : it->second;
    }

    void wr(uint32_t reg, uint32_t val) {
        writes.push_back({reg, val});
        if (roRegs.count(reg)) return;
        if (maskedRegs.count(reg)) {
            const uint32_t mask = (val >> 16) & 0xffffu;
            const uint32_t cur = regs[reg] & 0xffffu;
            regs[reg] = (cur & ~mask) | (val & mask);
        } else {
            regs[reg] = val;
        }
    }

    void loadAppleHealthyBoot() {
        regs.clear();
        readFailRegs.clear();
        roRegs.clear();
        writes.clear();
        // 1. Real Apple g_cInitGfxL3ControlRegisters -> LNCFCMOCS[0..31]
        for (uint32_t i = 0; i < ASUSPostResetL3MocsRestore::kLncfCount; ++i) {
            regs[ASUSPostResetL3MocsRestore::kLncfBase + i * 4u] = kAppleLncfMocs[i];
        }
        // 2. Real Apple g_cInitGfxMemoryInterfaceControlRegisters -> GLOBAL_MOCS[0..63]
        for (uint32_t i = 0; i < ASUSPostResetL3MocsRestore::kGlobalMocsCount; ++i) {
            regs[ASUSPostResetL3MocsRestore::kGlobalMocsBase + i * 4u] = kAppleGlobalMocs[i];
        }
        // 3. Real Apple initGTL3Layout + startGraphicsEngine + boot WA values for kAuxRegs
        regs[0xB134u] = 0xD0000020u; // initGTL3Layout
        regs[0xB138u] = 0x00000000u; // initGTL3Layout (stays 0 -> proves diff-only skips it)
        regs[0xB000u] = 0x40000000u;
        regs[0xB100u] = 0x00784000u;
        regs[0xB104u] = 0x01000000u;
        regs[0xB118u] = 0x00000040u;
        regs[0xB11Cu] = 0x00000004u;
        regs[0xB404u] = 0x00000040u;
        regs[0xB43Cu] = 0x00000280u;
        regs[0x94D4u] = 0x000300A0u;
        regs[0x9528u] = 0x00000200u;
        regs[0x2214u] = 0x00000006u;
        regs[0x2248u] = 0x00000800u;
        // Masked chicken registers (lower 16 bits represent live hardware values)
        regs[0x7014u] = 0x2101u;
        regs[0x7300u] = 0x0040u;
        regs[0x7304u] = 0x0A00u; // Apple bit 11 (0x0800) + WA bit 9 (0x0200)
        regs[0xE180u] = 0x2000u;
        regs[0xE184u] = 0x0010u;
        regs[0xE4F0u] = 0x032Au;
        regs[0xE5F0u] = 0x0020u;
        regs[0x5584u] = 0x0020u;
        regs[0x25A4u] = 0x0004u;
        regs[0x83A4u] = 0x0020u;
        // xeRecEx & WA regs
        regs[0x14800u] = 0x0001u; // RCU_MODE CCS enabled
        regs[0xce90u] = 0x0005u;
        regs[0x1a4d0u] = 0x00002080u;
        regs[0x1a0a8u] = 0xfffffff0u;
        regs[0x1a098u] = 0xfffffeffu;
        regs[0x9424u] = 0x00000000u;
        regs[0x9140u] = 0x00000004u; // VCS2 fused off, VCS0 active
        regs[0x1c3f10u] = 0x00400000u;
        regs[0x9550u] = 0x00000200u;
        regs[0x9524u] = 0x00010000u;
    }

    void simulateGdrstRenderWipe() {
        // GDRST(0x2) wipes render-domain LNCFCMOCS, L3, and render chicken registers;
        // GLOBAL_MOCS (0x4000..0x40FC) is in GT domain and survives.
        for (uint32_t i = 0; i < ASUSPostResetL3MocsRestore::kLncfCount; ++i) {
            regs[ASUSPostResetL3MocsRestore::kLncfBase + i * 4u] = 0u;
        }
        for (uint32_t i = 0; i < ASUSPostResetL3MocsRestore::kAuxCount; ++i) {
            const uint32_t off = ASUSPostResetL3MocsRestore::kAuxRegs[i].offset;
            if (off == 0x7014u) {
                // Simulate some hardware default bit (0x0001) surviving GDRST so we prove
                // surgical masked diff only enables bits that actually changed (0x2100)!
                regs[off] = 0x0001u;
            } else if (off == 0xE4F0u) {
                // Simulate a bit being set to 1 after GDRST that must be cleared (bit 0)
                // while other bits (0x032A) must be set.
                regs[off] = 0x0001u;
            } else {
                regs[off] = 0u;
            }
        }
        regs[0x14800u] = 0u;
        regs[0xce90u] = 0u;
        regs[0x1a4d0u] = 0u;
        regs[0x1a0a8u] = 0xffffffffu; // note: unmasked reg resets to 0xffffffff? use 0xdead0000 to verify restore
        regs[0x1a0a8u] = 0x00000000u;
        regs[0x1a098u] = 0x00000000u;
        regs[0x9550u] = 0u;
        regs[0x9524u] = 0u;
        regs[0xe4f4u] = 0u;
        regs[0x2050u] = 0u;
        regs[0x1a050u] = 0u;
        regs[0xe48cu] = 0u;
        regs[0x6604u] = 0u;
        regs[0x20ecu] = 0u;
        regs[0xe18cu] = 0u;
    }
};

// ── Test 1 & 2 & 3: Real Apple tables, GDRST wipe, surgical masks, idempotence, reset #2 ──
static void testUnitCore() {
    using namespace ASUSPostResetL3MocsRestore;

    FakeMmio mmio;
    mmio.loadAppleHealthyBoot();

    // Verify Apple real table actually has 0x00300030 at 0xB060 (index 16)
    assert(kAppleLncfMocs[16] == 0x00300030u);

    State st{};
    // Restore before snapshot must be a no-op
    assert(restore(st, [&](uint32_t r) { return mmio.rd(r); }, [&](uint32_t r, uint32_t v) { mmio.wr(r, v); }) == 0u);
    assert(mmio.writes.empty());

    // Healthy snapshot
    assert(snapshot(st, true, [&](uint32_t r) { return mmio.rd(r); }));
    assert(st.hasGood == 1u);
    assert(st.b060Pre == 0x00300030u);
    assert(st.b134Pre == 0xD0000020u);
    assert(st.goodAuxValidMask == ((1u << kAuxCount) - 1u));
    assert(st.goodGlobalValidMask == ~0ULL);

    // Count how many LNCFCMOCS entries are non-zero in Apple's real table
    uint32_t expectedLncfNonZero = 0;
    for (uint32_t i = 0; i < kLncfCount; ++i) {
        if (kAppleLncfMocs[i] != 0u) ++expectedLncfNonZero;
    }
    assert(expectedLncfNonZero >= 12u);

    // Simulate GDRST(0x2)
    mmio.simulateGdrstRenderWipe();
    mmio.writes.clear();

    const uint32_t did1 = restore(st,
        [&](uint32_t r) { return mmio.rd(r); },
        [&](uint32_t r, uint32_t v) { mmio.wr(r, v); });

    assert(did1 == (kDidLncf | kDidAux));
    assert((did1 & kDidGlobalMocs) == 0u);
    assert(st.restorePasses == 1u);
    assert(st.lastLncfChanged == expectedLncfNonZero);
    assert(st.lastLncfVerified == expectedLncfNonZero);
    // 23 aux regs minus 0xB138 (which is 0 both pre and post) = 22 changed
    assert(st.lastOtherChanged == kAuxCount - 1u);
    assert(st.lastOtherVerified == kAuxCount - 1u);
    assert(st.lastMismatches == 0u);
    assert(st.b060Pre == 0x00300030u);
    assert(st.b060Wiped == 0u);
    assert(st.b060Post == 0x00300030u);
    assert(st.b134Pre == 0xD0000020u);
    assert(st.b134Wiped == 0u);
    assert(st.b134Post == 0xD0000020u);

    // Verify ZERO writes to GLOBAL_MOCS (0x4000..0x40FC) and ZERO writes to unchanged 0xB138
    bool saw7014 = false, sawE4F0 = false;
    for (const auto &w : mmio.writes) {
        assert(!(w.reg >= kGlobalMocsBase && w.reg < kGlobalMocsBase + kGlobalMocsCount * 4u));
        assert(w.reg != 0xB138u);
        if (w.reg == 0x7014u) {
            // Live was 0x0001, target was 0x2101 -> diff = 0x2100, surgical write = 0x21002100!
            assert(w.val == 0x21002100u);
            saw7014 = true;
        }
        if (w.reg == 0xE4F0u) {
            // Live was 0x0001, target was 0x032A -> diff = 0x032B, target&diff = 0x032A -> 0x032B032A!
            assert(w.val == 0x032B032Au);
            sawE4F0 = true;
        }
    }
    assert(saw7014 && sawE4F0);

    // Verify every single LNCFCMOCS and kAuxRegs matches original Apple healthy state
    for (uint32_t i = 0; i < kLncfCount; ++i) {
        assert(mmio.rd(kLncfBase + i * 4u) == kAppleLncfMocs[i]);
    }
    assert(mmio.rd(0xB134u) == 0xD0000020u);
    assert(mmio.rd(0x7014u) == 0x2101u);
    assert(mmio.rd(0x7304u) == 0x0A00u);
    assert(mmio.rd(0xE4F0u) == 0x032Au);

    // Test 2: Idempotent second restore -> 0 writes, returns 0, PRESERVES telemetry!
    mmio.writes.clear();
    const uint32_t did2 = restore(st,
        [&](uint32_t r) { return mmio.rd(r); },
        [&](uint32_t r, uint32_t v) { mmio.wr(r, v); });
    assert(did2 == 0u);
    assert(mmio.writes.empty());
    assert(st.restorePasses == 1u);
    assert(st.lastLncfChanged == expectedLncfNonZero);
    assert(st.b060Wiped == 0u);
    assert(st.b134Wiped == 0u);

    // Test 3: Second reset with partial GLOBAL_MOCS drift (only 3 entries altered)
    assert(snapshot(st, true, [&](uint32_t r) { return mmio.rd(r); }));
    mmio.simulateGdrstRenderWipe();
    mmio.regs[kGlobalMocsBase + 1u * 4u] ^= 0x10u;
    mmio.regs[kGlobalMocsBase + 36u * 4u] = 0u;
    mmio.regs[kGlobalMocsBase + 63u * 4u] ^= 0x1u;
    mmio.writes.clear();
    const uint32_t did3 = restore(st,
        [&](uint32_t r) { return mmio.rd(r); },
        [&](uint32_t r, uint32_t v) { mmio.wr(r, v); });
    assert(did3 == (kDidLncf | kDidAux | kDidGlobalMocs));
    assert(st.restorePasses == 2u);
    assert(st.lastOtherChanged == (kAuxCount - 1u) + 3u);
    assert(st.lastOtherVerified == (kAuxCount - 1u) + 3u);
    assert(st.lastMismatches == 0u);
    uint32_t gmocsWrites = 0;
    for (const auto &w : mmio.writes) {
        if (w.reg >= kGlobalMocsBase && w.reg < kGlobalMocsBase + kGlobalMocsCount * 4u) {
            ++gmocsWrites;
        }
    }
    assert(gmocsWrites == 3u);
    for (uint32_t i = 0; i < kGlobalMocsCount; ++i) {
        assert(mmio.rd(kGlobalMocsBase + i * 4u) == kAppleGlobalMocs[i]);
    }
    std::printf("PASS unit_core: real Apple LNCFCMOCS (%u non-zero) + %u aux + 64 GLOBAL_MOCS, surgical masks, idempotence, multi-reset\n",
                expectedLncfNonZero, kAuxCount);
}

// ── Test 4: Exhaustive Fault & Boundary Matrix ──
static void testFaultsAndBoundaries() {
    using namespace ASUSPostResetL3MocsRestore;

    FakeMmio mmio;
    mmio.loadAppleHealthyBoot();

    // Unhealthy domain rejected
    State st{};
    assert(!snapshot(st, false, [&](uint32_t r) { return mmio.rd(r); }));
    assert(st.hasGood == 0u);

    // Every single LNCFCMOCS[0..31] returning 0xffffffffu rejected
    for (uint32_t i = 0; i < kLncfCount; ++i) {
        mmio.readFailRegs.clear();
        mmio.readFailRegs.insert(kLncfBase + i * 4u);
        assert(!snapshot(st, true, [&](uint32_t r) { return mmio.rd(r); }));
        assert(st.hasGood == 0u);
    }
    mmio.readFailRegs.clear();

    // Boundary on wbPopulated (0xB060..0xB08C): 0..7 rejected, 8..12 accepted
    for (uint32_t pop = 0; pop <= 12u; ++pop) {
        FakeMmio m2;
        m2.loadAppleHealthyBoot();
        for (uint32_t i = 16u; i <= 27u; ++i) {
            m2.regs[kLncfBase + i * 4u] = ((i - 16u) < pop) ? 0x00300030u : 0u;
        }
        State s2{};
        const bool ok = snapshot(s2, true, [&](uint32_t r) { return m2.rd(r); });
        assert(ok == (pop >= 8u));
        assert(s2.hasGood == (pop >= 8u ? 1u : 0u));
    }

    // Golden snapshot anti-downgrade: once captured, wiped LNCF or wiped 0xB134 or bus fault cannot overwrite it
    assert(snapshot(st, true, [&](uint32_t r) { return mmio.rd(r); }));
    assert(st.b134Pre == 0xD0000020u);
    {
        FakeMmio bad = mmio;
        bad.regs[0xB134u] = 0u;
        assert(!snapshot(st, true, [&](uint32_t r) { return bad.rd(r); }));
        assert(st.goodAux[0] == 0xD0000020u && st.b134Pre == 0xD0000020u);

        bad.regs[0xB134u] = 0xD0000020u;
        bad.readFailRegs.insert(0xB134u);
        assert(!snapshot(st, true, [&](uint32_t r) { return bad.rd(r); }));
        assert(st.goodAux[0] == 0xD0000020u && st.b134Pre == 0xD0000020u);

        FakeMmio wiped = mmio;
        wiped.simulateGdrstRenderWipe();
        assert(!snapshot(st, true, [&](uint32_t r) { return wiped.rd(r); }));
        assert(st.b060Pre == 0x00300030u && st.b134Pre == 0xD0000020u);
    }

    // Partial unreadable aux & global during snapshot -> skipped during restore
    {
        FakeMmio m3;
        m3.loadAppleHealthyBoot();
        m3.readFailRegs.insert(0xB118u);
        m3.readFailRegs.insert(0x4010u);
        State s3{};
        assert(snapshot(s3, true, [&](uint32_t r) { return m3.rd(r); }));
        assert((s3.goodAuxValidMask & (1u << 5)) == 0u);     // 0xB118 is index 5
        assert((s3.goodGlobalValidMask & (1ULL << 4)) == 0ULL); // 0x4010 is index 4
        m3.readFailRegs.clear();
        m3.regs[0xB118u] = 0x12345678u;
        m3.regs[0x4010u] = 0x87654321u;
        m3.writes.clear();
        const uint32_t d = restore(s3, [&](uint32_t r) { return m3.rd(r); }, [&](uint32_t r, uint32_t v) { m3.wr(r, v); });
        assert(d == 0u && m3.writes.empty());
        assert(m3.regs[0xB118u] == 0x12345678u && m3.regs[0x4010u] == 0x87654321u);
    }

    // Unreadable live register during restore -> skipped; RO register -> counted in lastMismatches
    {
        FakeMmio m4;
        m4.loadAppleHealthyBoot();
        State s4{};
        assert(snapshot(s4, true, [&](uint32_t r) { return m4.rd(r); }));
        m4.simulateGdrstRenderWipe();
        m4.regs[kGlobalMocsBase + 2u * 4u] = 0u;
        m4.readFailRegs.insert(0xB064u); // unreadable LNCF during restore -> skip
        m4.readFailRegs.insert(0xB100u); // unreadable aux during restore -> skip
        m4.roRegs.insert(0xB060u);       // sticky/RO LNCF -> mismatch #1
        m4.roRegs.insert(0xB134u);       // sticky/RO unmasked aux -> mismatch #2
        m4.roRegs.insert(0x7304u);       // sticky/RO masked aux -> mismatch #3
        m4.roRegs.insert(kGlobalMocsBase + 2u * 4u); // sticky/RO GLOBAL_MOCS -> mismatch #4
        m4.writes.clear();
        const uint32_t d = restore(s4, [&](uint32_t r) { return m4.rd(r); }, [&](uint32_t r, uint32_t v) { m4.wr(r, v); });
        assert(d == (kDidLncf | kDidAux | kDidGlobalMocs));
        assert(s4.lastMismatches == 4u);
        assert(s4.b060Wiped == 0u && s4.b060Post == 0u);
        assert(s4.b134Wiped == 0u && s4.b134Post == 0u);
        for (const auto &w : m4.writes) {
            assert(w.reg != 0xB064u && w.reg != 0xB100u);
        }
    }

    std::printf("PASS faults_and_boundaries: 32 LNCF bus-faults, 13 wbPopulated bounds, anti-downgrade, partial unreadable, 4 RO mismatch classes\n");
}

// ── Test 5: Extracted REAL kern_gen11.cpp xeRecExSnapshot / xeRecExFix / xeRecReapplyAdlpRenderWa ──
namespace ExtractedDriver {
static FakeMmio *gActiveMmio = nullptr;
static int gRecExOn = 1;
static int gRecWaReapplyOn = 1;
static volatile uint32_t gRecExFix = 0, gRecExLastRcu = 0xffffffffu;
static uint32_t gRecWaReapplies = 0, gRecWaLastMask = 0;
static ASUSAdlpRenderWaRestore::WaGroupReport gRecSharedGtWaRep{};
static ASUSPostResetL3MocsRestore::State gRecL3MocsState{};

static inline bool xeFixEnabled() { return true; }
static inline bool checkKernelArgument(const char *) { return false; }
static inline uint32_t xeRecRd(volatile uint8_t *, uint32_t reg) { return gActiveMmio->rd(reg); }
static inline void xeRecWr(volatile uint8_t *, uint32_t reg, uint32_t val) { gActiveMmio->wr(reg, val); }

// Actual verbatim slice from 237/source/kern_gen11.cpp (kXeRecEx .. end of xeRecExFix)
#include "extracted_exfix.inc"

static void run() {
    FakeMmio mmio;
    mmio.loadAppleHealthyBoot();
    gActiveMmio = &mmio;

    alignas(16) uint8_t fakeAcc[0x1200] = {};
    // Set bit 33 of acc+0x1190 -> xeRecCcsOn(acc) == 1
    uint64_t caps = (1ULL << 33);
    std::memcpy(fakeAcc + 0x1190, &caps, sizeof(caps));
    volatile uint8_t dummyMmio = 0;

    // 1. Pre-reset snapshot (called in xeRecResetGraphicsEngine before GDRST)
    xeRecExSnapshot(fakeAcc, &dummyMmio);
    assert(gRecExSnapOk);
    assert(gRecExGoodOk);
    assert(gRecL3MocsState.hasGood == 1u);
    assert(gRecL3MocsState.b060Pre == 0x00300030u);
    assert(gRecL3MocsState.b134Pre == 0xD0000020u);

    // 2. Simulate GDRST(0x2)
    mmio.simulateGdrstRenderWipe();
    mmio.writes.clear();

    // 3. First xeRecExFix (as inside xeRecProc BEFORE Apple's ELSP replay!)
    const uint32_t exDid1 = xeRecExFix(fakeAcc, &dummyMmio);
    // Bits 0..4: kXeRecEx[0..4] (0x1f), Bits 5..6: LNCF+Aux (0x60), Bit 8: WA (0x100)
    assert(exDid1 == (0x1fu | (ASUSPostResetL3MocsRestore::kDidLncf << 5) | (ASUSPostResetL3MocsRestore::kDidAux << 5) | 0x100u));
    assert(gRecExFix == 1u);
    assert(gRecWaReapplies == 1u);
    assert(gRecL3MocsState.restorePasses == 1u);
    assert(gRecL3MocsState.lastMismatches == 0u);
    assert(gRecL3MocsState.b060Pre == 0x00300030u && gRecL3MocsState.b060Wiped == 0u && gRecL3MocsState.b060Post == 0x00300030u);
    assert(gRecL3MocsState.b134Pre == 0xD0000020u && gRecL3MocsState.b134Wiped == 0u && gRecL3MocsState.b134Post == 0xD0000020u);

    // Verify exact write ordering: RCU_MODE (0x14800) before LNCF (0xB060) before Aux (0xB134, 0x7304) before WA (0xE4F4)
    int idxRcu = -1, idxB060 = -1, idxB134 = -1, idx7304 = -1, idxE4F4 = -1;
    for (int i = 0; i < static_cast<int>(mmio.writes.size()); ++i) {
        const uint32_t r = mmio.writes[i].reg;
        if (r == 0x14800u && idxRcu < 0) idxRcu = i;
        if (r == 0xB060u && idxB060 < 0) idxB060 = i;
        if (r == 0xB134u && idxB134 < 0) idxB134 = i;
        if (r == 0x7304u && idx7304 < 0) idx7304 = i;
        if (r == 0xE4F4u && idxE4F4 < 0) idxE4F4 = i;
    }
    assert(idxRcu >= 0 && idxRcu < idxB060 && idxB060 < idxB134 && idxB134 < idx7304 && idx7304 < idxE4F4);

    // Verify 0x7304 retains BOTH Apple bit 11 (0x0800) AND WA bit 9 (0x0200) = 0x0A00,
    // and ASUSAdlpRenderWaRestore saw bit 9 as AlreadySatisfied!
    assert(mmio.rd(0x7304u) == 0x0A00u);
    assert(gRecSharedGtWaRep.reasonB12 == static_cast<uint8_t>(ASUSAdlpRenderWaRestore::TargetReason::AlreadySatisfied));
    assert(mmio.rd(0xB060u) == 0x00300030u);
    assert(mmio.rd(0xB134u) == 0xD0000020u);
    assert(mmio.rd(0x14800u) == 0x0001u);

    // 4. Second xeRecExFix (as at kern_gen11.cpp:18706 after orig() returns on RCS reset)
    mmio.writes.clear();
    const uint32_t exDid2 = xeRecExFix(fakeAcc, &dummyMmio);
    assert((exDid2 & 0x1fu) == 0u);  // kXeRecEx unchanged
    assert((exDid2 & 0xe0u) == 0u);  // L3/MOCS idempotent no-op!
    assert((exDid2 & 0x100u) != 0u); // WA reapply ran cleanly
    // Confirm 0 writes to LNCFCMOCS or 0xB134 or 0x7304 on the idempotent pass
    for (const auto &w : mmio.writes) {
        assert(!(w.reg >= 0xB020u && w.reg <= 0xB09Cu));
        assert(w.reg != 0xB134u && w.reg != 0x7304u);
    }
    // Telemetry from pass 1 MUST be preserved!
    assert(gRecL3MocsState.restorePasses == 1u);
    assert(gRecL3MocsState.b060Wiped == 0u);
    assert(gRecL3MocsState.b134Wiped == 0u);

    std::printf("PASS extracted_driver: xeRecExSnapshot -> GDRST wipe -> xeRecExFix (exDid=0x%x, 0x7304=0x%x, B12=AlreadySatisfied) -> idempotent 2nd pass (exDid=0x%x)\n",
                exDid1, mmio.rd(0x7304u), exDid2);
}
} // namespace ExtractedDriver

int main() {
    testUnitCore();
    testFaultsAndBoundaries();
    ExtractedDriver::run();
    std::printf("ALL_L3MOCS_TESTS_PASS\n");
    return 0;
}
