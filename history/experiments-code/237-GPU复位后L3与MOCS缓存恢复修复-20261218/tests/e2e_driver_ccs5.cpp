// End-to-end integration test linking the ACTUAL extracted kern_gen11.cpp functions
// (gSibTailGate, xeSibTailBeforeSubmit, xeRecProc, xeRecResetGraphicsEngine) directly
// against Apple's ACTUAL extracted x86-64 machine code (tmp/local.o: streamReset,
// clearRing, buildMarker, updateTail, finishReset, initRegs, clearHead).
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <string>
#include "ASUSRcsResetWa.hpp"
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSCcsSiblingTailFix.hpp"

using mach_vm_address_t = uint64_t;
static bool gAsusBcsNofaultCopy = true;
static uint32_t gEpoch = 1, gArmRecCount = 0, gArmSibMask = 0, gArmSibCount[2] = {};
static uint64_t gNow = 10000000;
static uint64_t mach_absolute_time() { return gNow; }
static void absolutetime_to_nanoseconds(uint64_t x, uint64_t *p) { *p = x; }
static void *gThreadId = reinterpret_cast<void *>(1);
static void *current_thread() { return gThreadId; }
static void IODelay(uint32_t) {}
struct IORegistryEntry {
    static IORegistryEntry *getRegistryRoot() { return nullptr; }
    bool setProperty(const char *, void *) { return true; }
};
struct OSData {
    static OSData *withBytesNoCopy(void *, size_t) { return nullptr; }
    void release() {}
};
struct IOService {
    void setProperty(const char *, uint32_t, unsigned) {}
};
#define IOLog(...) ((void)0)
#define xeEv(...) ((void)0)
#define FunctionCast(f, p) reinterpret_cast<decltype(&f)>(p)

namespace ASUSUiTimeoutDiag {
template <class T> static bool read(uint64_t p, uint64_t off, T &v) {
    if (!p || p > UINT64_MAX - off) return false;
    memcpy(&v, reinterpret_cast<const void *>(p + off), sizeof(v));
    return true;
}
static void invalidateRecovery() {}
static void armRecovery(uint64_t) { ++gArmRecCount; }
static void armSiblingResume(uint64_t, uint32_t sib) {
    assert(sib < 2u);
    gArmSibMask |= (1u << sib);
    ++gArmSibCount[sib];
}
} // namespace ASUSUiTimeoutDiag

namespace ASUSWakeEpochTrace {
static uint32_t currentEpochValue() { return gEpoch; }
} // namespace ASUSWakeEpochTrace

#include "ASUSGpuResetDiag.hpp"

static uint64_t gRecPostTicket, gRecList[2], gRecGetDef, gRecSfw, gRecS5Proc, gOrgS5Proc;
static uint32_t gRecGood[2][64], gRecResets, gRecSibRestores, gRecSibReplays, gRecOwnFix, gRecSkipKick, gRecLast, gRecExFix, gRecExLastRcu;
static bool gRecGoodOk[2];
static uint32_t gDiag801Published = 1;
static ASUSRcsResetWa::Diag801Record gDiag801{};
static void *volatile gRecPendAcc;
static volatile uint8_t *volatile gRecPendMmio;
static const uint32_t kXeRecEx[] = {0x14800};

static bool gBadCcsHws = false;
static uint32_t gReg[0x20000 / 4];
static uint32_t xeRecRd(volatile uint8_t *, uint32_t a) {
    assert(a < sizeof(gReg));
    return gReg[a / 4];
}
static void xeRecWr(volatile uint8_t *, uint32_t a, uint32_t v) {
    assert(a < sizeof(gReg));
    if (gBadCcsHws && a == 0x1a080u) {
        gReg[a / 4] = 0x40009000u;
        return;
    }
    gReg[a / 4] = v;
}
static void xeFwGraceFlush(void *) {}
static uint32_t xeRecCcsOn(void *) { return 1; }
static void xeRecExSnapshot(void *, volatile uint8_t *) {}
static uint32_t xeRecExFix(void *, volatile uint8_t *) { return 256; }
static uint32_t xeRecReapplyAdlpRenderWa(void *, volatile uint8_t *) { return 1; }
static bool xeRecResubmitPendingIfDropped(void *, uint32_t, const ASUSResetPendingReplay::PreResetState &) { return false; }
static bool asusBcsOriginalReset(void *, void *);

/*DRIVER*/

struct alignas(16) Fixture {
    alignas(16) uint8_t ringObj[0x900], acc[0x1400], sched[0xe00], vt[0x200], eng[0xb0];
    alignas(16) uint8_t cs[2][0x1d00], desc[2][0x80], hws[2][0x120];
    alignas(16) uint8_t tables[2][32 * 36], vec[2][24];
    alignas(16) uint8_t machine[0x800], array[512], errors[256];
    alignas(16) uint8_t q[2][0x4100], ctx[2][0x100], chan[2][0x180], rb[2][0x100];
    alignas(16) uint8_t buf[2][0x50], image[2][0x2000], store[2][0x8000], shadow[2][32];
    uint32_t actual[2], sent[2], idx[2];
    uint64_t el0[2];
} fx;

static ASUSGpuResetDiag::Record gCapRec;
static int gFw = 0;
static unsigned gActiveSib = 1;
static unsigned gNativeSubmitCalls = 0;
static bool gKickOnly = false;

template <class V> static void put(void *p, unsigned off, V v) {
    memcpy(static_cast<uint8_t *>(p) + off, &v, sizeof v);
}
template <class V> static V get(const void *p, unsigned off) {
    V v{};
    memcpy(&v, static_cast<const uint8_t *>(p) + off, sizeof v);
    return v;
}

static void sfw(void *, bool on, uint32_t mask) {
    assert(mask == 7u);
    gFw += on ? 1 : -1;
}
static uint32_t def(void *, uint32_t) { return 0; }

extern "C" {
void streamReset(void *);
void begin(void *p) { assert(p == fx.ctx[gActiveSib]); }
void *storage(void *p) {
    for (unsigned s = 0; s < 2; ++s) {
        if (p == fx.buf[s]) return fx.image[s];
        if (p == fx.store[s]) return fx.store[s];
    }
    assert(false);
    return nullptr;
}
void *zeroRing(void *p, int value, size_t n) {
    assert(p == fx.store[gActiveSib] && !value && n == sizeof(fx.store[0]));
    return memset(p, value, n);
}
bool sameContext(void *a, void *b) { return a == b; }
void noteRef(int n, void *p) { assert(n == 1 && p == fx.ctx[gActiveSib] + 0x62); }
void enableIRQ(void *p, unsigned i) { assert(p == fx.cs[gActiveSib] && i == fx.idx[gActiveSib]); }
void initAddress(void *p) { assert(p == fx.ctx[gActiveSib]); }
void control(void *p, bool enabled) { assert(p == fx.ctx[gActiveSib] && enabled); }
unsigned space(void *p) {
    assert(p == fx.rb[gActiveSib]);
    return 24;
}
bool reserve(void *p, unsigned n) {
    assert(p == fx.rb[gActiveSib] && n == 24);
    return true;
}
void emit(void *p, unsigned v) {
    assert(p == fx.rb[gActiveSib]);
    auto tail = get<uint32_t>(p, 0x64);
    assert(tail <= sizeof(fx.store[0]) - 4);
    put(fx.store[gActiveSib], tail, v);
    put(p, 0x64, tail + 4);
}
void marker(void *p, uint32_t value, int armed) {
    assert(p == fx.rb[gActiveSib] && armed == 1);
    emit(p, 0xdecafbadu);
    emit(p, value);
}
void observeSubmit(void *p, unsigned flags) {
    assert(p == fx.cs[gActiveSib] && flags == 0x80u);
    ++gNativeSubmitCalls;
    // Call the REAL extracted xeSibTailBeforeSubmit from source/kern_gen11.cpp!
    xeSibTailBeforeSubmit(p, flags);
    fx.cs[gActiveSib][0x1c3c] = 0;
    fx.ctx[gActiveSib][0xc9] = 0;
}
}

static void nativeProc(void *schedPtr, uint32_t type, void *) {
    assert(schedPtr == fx.sched && gFw == 1 && type < 2u);
    if (type == gActiveSib) {
        // Run Apple's REAL extracted x86-64 IGHardwareCommandStreamer5::processGPUReset()!
        streamReset(fx.cs[type]);
    } else {
        // Primary engine reset replay (already tested by order.cpp).
        put(fx.cs[type], 0x1c04, 7u);
        uint32_t b = get<uint32_t>(fx.cs[type], 0x50);
        if (fx.cs[type][0x1c3c]) put(fx.cs[type], 0x50, 1u - b);
        fx.cs[type][0x1c3c] = 0;
    }
}

static bool asusBcsOriginalReset(void *, void *ctx) {
    const uint32_t own = fx.ringObj[0x40];
    if (gKickOnly) return true;
    // GDRST(0x2) clears sibling HWS_PGA!
    gReg[(own ? 0x2080 : 0x1a080) / 4] = 0;
    xeRecProc(fx.sched, own, ctx);
    return true;
}

static unsigned runGpuRing(unsigned sib, uint32_t &execBytes) {
    const uint32_t head = get<uint32_t>(fx.image[sib], 0x1014) & 0x1ffffcu;
    const uint32_t tail = get<uint32_t>(fx.image[sib], 0x101c) & 0x1ffffcu;
    assert(head <= tail && tail <= sizeof(fx.store[sib]));
    unsigned n = 0;
    for (uint32_t off = head; off + 8 <= tail; off += 4) {
        if (get<uint32_t>(fx.store[sib], off) == 0xdecafbadu) {
            fx.actual[sib] = get<uint32_t>(fx.store[sib], off + 4);
            ++n;
            off += 4;
        }
    }
    execBytes = tail - head;
    put(fx.image[sib], 0x1014, tail);
    return n;
}

static void setupE2E(unsigned own, unsigned sibIdx, unsigned bank, unsigned el0Items, unsigned unconsItems,
                     uint32_t sent, uint32_t real, bool sibActive, bool badHws, bool kickOnly) {
    const unsigned sib = 1u - own;
    gActiveSib = sib;
    gBadCcsHws = badHws;
    gKickOnly = kickOnly;
    gNativeSubmitCalls = 0;
    gArmRecCount = 0;
    gArmSibMask = 0;
    gArmSibCount[0] = gArmSibCount[1] = 0;
    gFw = 0;
    gRecOn = gRecExOn = gRecWaReapplyOn = 1;
    ASUSGpuResetDiag::buffer = {};
    gRecSfw = uint64_t(sfw);
    gRecS5Proc = uint64_t(xeRecProc);
    gOrgS5Proc = uint64_t(nativeProc);
    gRecGetDef = uint64_t(def);

    memset(&fx.ringObj, 0, sizeof(fx.ringObj));
    memset(&fx.acc, 0, sizeof(fx.acc));
    memset(&fx.sched, 0, sizeof(fx.sched));
    memset(&fx.cs, 0, sizeof(fx.cs));
    memset(&fx.q, 0, sizeof(fx.q));
    memset(&fx.ctx, 0, sizeof(fx.ctx));
    memset(&fx.chan, 0, sizeof(fx.chan));
    memset(&fx.rb, 0, sizeof(fx.rb));
    memset(&fx.buf, 0, sizeof(fx.buf));
    memset(&fx.image, 0, sizeof(fx.image));
    memset(&fx.store, 0xa5, sizeof(fx.store));
    memset(&fx.machine, 0, sizeof(fx.machine));
    memset(&fx.array, 0, sizeof(fx.array));
    memset(&fx.errors, 0, sizeof(fx.errors));
    memset(&fx.eng, 0, sizeof(fx.eng));

    put(fx.acc, 0x380, fx.machine);
    put(fx.acc, 0x1250, fx.sched);
    put(fx.acc, 0x1240, gReg);
    put(fx.machine, 0x10, fx.acc);
    put(fx.machine, 0x30, 64u);
    put(fx.machine, 0x28, fx.array);
    put(fx.machine, 0x98, fx.errors);

    fx.sched[0xa88] = 1;
    put(fx.sched, 0, fx.vt);
    put(fx.vt, 0x190, gRecS5Proc);
    put(fx.sched, 0x10, fx.acc);

    for (unsigned e = 0; e < 2; ++e) {
        gRecList[e] = uint64_t(fx.vec[e]);
        put(fx.vec[e], 0, uint64_t(e ? 4 : 32));
        put(fx.vec[e], 16, uint64_t(fx.tables[e]));
        put(fx.sched, 0xca0 + 8 * e, fx.cs[e]);
        put(fx.cs[e], 0x10, fx.acc);
        put(fx.cs[e], 0x20, fx.sched);
        put(fx.cs[e], 0x28, fx.desc[e]);
        fx.desc[e][0] = uint8_t(e);
        put(fx.cs[e], 0x68, fx.hws[e]);
        put(fx.cs[e], 0x50, bank);
        put(fx.cs[e], 0x1c04, 5u);
        put(fx.hws[e], 0xbc, 5u);
        fx.cs[e][0x1c3c] = 1;
        fx.cs[e][0x1c00] = 1;
    }

    // Set up primary engine (own) with an active slot (required for CCS2 early-order check when own==1).
    put(fx.cs[own], 0x30 + 16 * bank, uint64_t(fx.q[own]));
    put(fx.q[own], 0, fx.ctx[own]);

    // Set up sibling engine (sib) channel, ring, LRC image, work queue, and EL0.
    fx.idx[sib] = sibIdx;
    fx.sent[sib] = sent;
    fx.actual[sib] = real;
    const uint32_t eb = (sib == 0) ? 0x2000u : 0x1a000u;
    put(fx.array, sibIdx * 8, &fx.actual[sib]);
    put(fx.machine, 0x104 + sibIdx * 24, sent);
    put(fx.errors, sibIdx * 4, 2u);
    put(fx.sched, 0xaa0 + sibIdx * 8, fx.q[sib]);
    put(fx.cs[sib], 0x240, 1ULL << sibIdx);
    put(fx.cs[sib], 0x280 + 4 * sibIdx, 1u);

    fx.ctx[sib][0x6c] = uint8_t(sib);
    put(fx.ctx[sib], 0xb8, fx.chan[sib]);
    put(fx.chan[sib], 0x20, sibIdx);
    put(fx.chan[sib], 0x130, fx.rb[sib]);
    put(fx.rb[sib], 0x18, fx.shadow[sib]);
    put(fx.rb[sib], 0x38, sibIdx);
    fx.rb[sib][0x40] = uint8_t(sib);
    put(fx.rb[sib], 0x80, fx.store[sib]);
    put(fx.rb[sib], 0x8c, uint32_t(sizeof(fx.store[sib])));

    put(fx.ctx[sib], 0x98, fx.buf[sib]);
    put(fx.buf[sib], 0x20, uint64_t(sizeof(fx.image[sib])));
    put(fx.buf[sib], 0x38, fx.image[sib]);
    put(fx.image[sib], 0x1010, eb + 0x34u);
    put(fx.image[sib], 0x1018, eb + 0x30u);
    put(fx.image[sib], 0x1014, 0x10u);
    put(fx.image[sib], 0x101c, 0x350u);

    if (sibActive) {
        const unsigned total = el0Items + unconsItems;
        const unsigned start = 20u;
        const unsigned consume = start + el0Items;
        const unsigned prod = consume + unconsItems;
        put(fx.q[sib], 0x4000, uint64_t(start));
        put(fx.q[sib], 0x4040, uint64_t(consume));
        put(fx.q[sib], 0x4048, uint64_t(prod));
        for (unsigned k = 0; k < total; ++k) {
            const unsigned pos = (start + k) % 512u;
            const unsigned off = pos * 32u;
            put(fx.q[sib], off, fx.ctx[sib]);
            put(fx.q[sib], off + 8, 0x350u);
            put(fx.q[sib], off + 12, 77u);
            put(fx.q[sib], off + 16, uint64_t((pos + 1u) % 512u));
            put(fx.q[sib], off + 24, sent - total + 1u + k);
            put(fx.q[sib], off + 28, 3u);
            if (k + 1u == el0Items) fx.el0[sib] = uint64_t(fx.q[sib] + off);
        }
        put(fx.cs[sib], 0x30 + 16 * bank, fx.el0[sib]);
    }

    put(fx.ringObj, 0x10, fx.acc);
    put(fx.ringObj, 0x50, gReg);
    put(fx.ringObj, 0x70, 2u);
    fx.ringObj[0x40] = uint8_t(own);
    put(fx.ringObj, 0x78, gRecList[own]);
    put(fx.ringObj, 0x8b8 + 8 * own, fx.eng);
    put(fx.eng, 0xa4, kickOnly ? 4u : 0u);

    memset(gReg, 0, sizeof(gReg));
    gReg[0x2080 / 4] = gCapRec.snapHws;
    gReg[0x1a080 / 4] = 0x40005000u;
    gReg[0x229c / 4] = 0x8000u;
    gReg[0x14800 / 4] = 1u;
}

int main() {
    FILE *in = fopen("tmp/fixture", "rb");
    assert(in);
    assert(fread(&gCapRec, 384, 1, in) == 1 && gCapRec.own == 1 && gCapRec.sib == 0);
    assert(fread(fx.tables[0], 32 * 36, 1, in) == 1 && fread(fx.tables[1], 4 * 36, 1, in) == 1);
    fclose(in);

    // Scenario 1: RCS primary reset -> active CCS sibling ch 31 (15 items, 662/677 — 21:24:27 incident!)
    setupE2E(0, 31, 1, 15, 0, 677, 662, true, false, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && !gCcsOrderGate.owner);
    assert(gNativeSubmitCalls == 1);
    assert(gRecSibTailFixes[1] == 1u);
    assert(gRecSibTailLastStage[1] == ASUSCcsSiblingTailFix::Applied);
    assert(gRecSibTailLastValue[1] == get<uint32_t>(fx.rb[1], 0x64) && gRecSibTailLastValue[1] == 0x100u);
    assert(gArmRecCount == 1u && gArmSibMask == 2u && gArmSibCount[1] == 1u);
    const auto &r1 = ASUSGpuResetDiag::buffer.records[0];
    assert((r1.did & 64u) != 0u);
    assert((r1.flags & ReplayOrigin::BeforeReplay) != 0u);
    assert((r1.flags & ReplayOrigin::AfterReplay) != 0u);
    assert((r1.flags & (1u << 25)) == 0u); // bit 25 (!head && !tail) is 0 because CCS5 restored RING_TAIL!
    uint32_t bytes1 = 0;
    const unsigned stamps1 = runGpuRing(1, bytes1);
    assert(bytes1 == 0x100u && stamps1 == 16u && fx.actual[1] == 677u);
    printf("E2E-1 RCS->CCS ch31: fixes=%u stage=%u tail=0x%x bit25=0 gpu_stamp=%u/677 (markers=%u)\n",
           gRecSibTailFixes[1], gRecSibTailLastStage[1], gRecSibTailLastValue[1], fx.actual[1], stamps1);

    // Scenario 2: CCS primary reset -> active RCS sibling ch 3 (2 EL0 items + 1 unconsumed, CCS2 early order!)
    setupE2E(1, 3, 0, 2, 1, 900, 897, true, false, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[1]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && !gCcsOrderGate.owner);
    assert(gNativeSubmitCalls == 1);
    assert(gRecSibTailFixes[0] == 1u);
    assert(gRecSibTailLastStage[0] == ASUSCcsSiblingTailFix::Applied);
    const uint32_t rcsEl0Tail = get<uint32_t>(reinterpret_cast<void *>(fx.el0[0]), 8u);
    assert(gRecSibTailLastValue[0] == rcsEl0Tail && rcsEl0Tail < get<uint32_t>(fx.rb[0], 0x64));
    assert(gArmRecCount == 0u && gArmSibMask == 1u && gArmSibCount[0] == 1u);
    const auto &r2 = ASUSGpuResetDiag::buffer.records[0];
    assert(r2.pad == 5u && (r2.did & 64u) != 0u); // CCS2 stage=5 AND CCS5 did|=64!
    uint32_t bytes2 = 0;
    runGpuRing(0, bytes2);
    assert(bytes2 == rcsEl0Tail && fx.actual[0] == 899u);
    // Unconsumed 3rd item dispatches next:
    put(fx.image[0], 0x101c, get<uint32_t>(fx.rb[0], 0x64));
    runGpuRing(0, bytes2);
    assert(fx.actual[0] == 900u);
    printf("E2E-2 CCS->RCS ch3: ccs2_stage=%u fixes=%u tail=0x%x gpu_stamp=%u/900\n",
           r2.pad, gRecSibTailFixes[0], gRecSibTailLastValue[0], fx.actual[0]);

    // Scenario 3: RCS reset -> IDLE CCS sibling (el0==0): gate released immediately, counters untouched.
    setupE2E(0, 31, 1, 0, 0, 677, 677, false, false, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && gNativeSubmitCalls == 0);
    assert(gRecSibTailFixes[1] == 1u && gRecSibTailLastStage[1] == ASUSCcsSiblingTailFix::Applied);
    assert((ASUSGpuResetDiag::buffer.records[0].did & 64u) == 0u);
    assert(gArmSibMask == 2u && gArmRecCount == 1u);

    // Scenario 4: RCS reset -> active CCS sibling with FAILED HWS readback (badHws): no tail fix, no resume arm.
    setupE2E(0, 31, 1, 1, 0, 677, 662, true, true, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && gNativeSubmitCalls == 1);
    assert(gRecSibTailFixes[1] == 1u); // unchanged
    assert(get<uint32_t>(fx.image[1], 0x101c) == 0u); // untouched by CCS5 because HWS failed!
    assert(gArmSibMask == 0u && gArmRecCount == 0u);
    assert((ASUSGpuResetDiag::buffer.records[0].did & 64u) == 0u);

    // Scenario 5: Kick without GDRST -> completely untouched.
    setupE2E(0, 31, 1, 1, 0, 677, 662, true, false, true);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && gNativeSubmitCalls == 0);
    assert(gRecSibTailFixes[1] == 1u && gArmSibMask == 0u && gArmRecCount == 0u);

    puts("PASS ALL 5 E2E extracted kern_gen11.cpp + native Apple x86-64 assembly scenarios");
    return 0;
}
