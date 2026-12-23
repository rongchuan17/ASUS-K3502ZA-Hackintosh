// Exhaustive unit & fault-injection test for CCS5's actual ASUSUiTimeoutDiag::armSiblingResume,
// siblingNeedsNotify, and afterResume extracted directly from source/ASUSUiTimeoutDiag.hpp.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include "ASUSCcsRecovery.hpp"

namespace ASUSWakeEpochTrace {
static uint32_t epoch = 1;
static uint32_t currentEpochValue() { return epoch; }
}

/*STRUCTS*/
static uint64_t schedulerVtable = 0x1234;
static bool ready = true;
static Record *scope = nullptr;
static uint64_t ns = 1000000;
static uint64_t now() { return ns; }

struct alignas(16) Model {
    alignas(16) uint8_t machine[0x800], acc[0x1400], sched[0xe00];
    alignas(16) uint8_t cs[2][0x1d00], desc[2][8], hws[2][0x120];
    alignas(16) uint8_t q[32][0x4080];
    uint64_t stamps[64];
    uint32_t done[64];
} m;

template <class T> static void put(uint8_t *base, size_t off, T v) {
    memcpy(base + off, &v, sizeof v);
}

static unsigned gReads = 0, gFailAt = 0;
template <class T> static bool read(uint64_t p, uint64_t off, T &v) {
    if (++gReads == gFailAt || !p || p > UINT64_MAX - off) return false;
    const uint64_t a = p + off;
    if (a < uint64_t(&m) || a + sizeof(T) > uint64_t(&m) + sizeof(m)) return false;
    memcpy(&v, reinterpret_cast<const void *>(a), sizeof v);
    return true;
}

static unsigned gNotifies[2] = {};
static bool gNotifyReturn = true;
static bool notify(uint64_t s, uint32_t eng) {
    assert(s == uint64_t(m.sched) && eng < 2u);
    if (!gNotifyReturn) return false;
    ++gNotifies[eng];
    return true;
}
static bool (*notifyEngineFn)(uint64_t, uint32_t) = notify;

/*STAMP*/
/*BRIDGE*/

static void init() {
    (void)&resolveTimeout;
    m = {};
    ns = 1000000;
    gReads = gFailAt = 0;
    gNotifies[0] = gNotifies[1] = 0;
    gNotifyReturn = true;
    ASUSWakeEpochTrace::epoch = 1;
    invalidateRecovery();
    duplicateCount = resumeNotifyCount = rcsSibResumeNotifyCount = 0;
    for (auto &p : proofs) p = {};

    put(m.machine, 0x10, uint64_t(m.acc));
    put(m.machine, 0x28, uint64_t(m.stamps));
    put(m.machine, 0x30, 64u);
    put(m.acc, 0x1190, 0x1c2468c4f01ULL);
    put(m.acc, 0x1250, uint64_t(m.sched));
    put(m.acc, 0x380, uint64_t(m.machine));
    put(m.acc, 0x1300, 7ULL); // RCS(0), CCS(1), BCS(2) enabled
    put(m.acc, 0x11a0, 60u);
    put(m.acc, 0x11a4, 63u);

    put(m.sched, 0, schedulerVtable);
    put(m.sched, 0x10, uint64_t(m.acc));
    for (uint32_t e = 0; e < 2; ++e) {
        put(m.sched, 0xca0 + e * 8, uint64_t(m.cs[e]));
        put(m.cs[e], 0x10, uint64_t(m.acc));
        put(m.cs[e], 0x20, uint64_t(m.sched));
        put(m.cs[e], 0x28, uint64_t(m.desc[e]));
        m.desc[e][0] = uint8_t(e);
        put(m.cs[e], 0x68, uint64_t(m.hws[e]));
        put(m.cs[e], 0x1c04, 7u);
        put(m.hws[e], 0xbc, 7u);
        m.cs[e][0x1c00] = 0; // resumed (not paused)
        m.cs[e][0x1c3c] = 1;
    }
    for (uint32_t ch = 0; ch < 32; ++ch) {
        put(m.sched, 0xaa0 + ch * 8, uint64_t(m.q[ch]));
        m.stamps[ch] = uint64_t(m.done + ch);
        m.done[ch] = 100u;
        put(m.machine, 0x104 + 24 * ch, 105u);
        put(m.machine, 0x100 + 24 * ch, 100u);
    }
}

int main() {
    // 1. Truly idle sibling -> NO notify for either RCS or CCS.
    for (uint32_t eng : {0u, 1u}) {
        init();
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[0] == 0 && gNotifies[1] == 0);
        assert(resumeNotifyCount == 0 && rcsSibResumeNotifyCount == 0);
    }

    // 2. Dropped CSB while paused: hws->0xbc in 0..5 with csbHead == 7 (or != hws->0xbc).
    for (uint32_t eng : {0u, 1u}) {
        for (uint32_t wp = 0; wp <= 5; ++wp) {
            init();
            put(m.hws[eng], 0xbc, wp);
            armSiblingResume(uint64_t(m.sched), eng);
            afterResume(uint64_t(m.sched));
            // Second call must be one-shot (no duplicate notify).
            afterResume(uint64_t(m.sched));
            assert(gNotifies[eng] == 1 && gNotifies[1 - eng] == 0);
            if (eng == 1) assert(resumeNotifyCount == 1 && rcsSibResumeNotifyCount == 0);
            else assert(rcsSibResumeNotifyCount == 1 && resumeNotifyCount == 0);
        }
        // Invalid write pointer (>5, e.g. 6 or 7) or equal csbHead == csbWritePtr -> no notify.
        for (uint32_t wp : {6u, 7u, 255u}) {
            init();
            put(m.hws[eng], 0xbc, wp);
            armSiblingResume(uint64_t(m.sched), eng);
            afterResume(uint64_t(m.sched));
            assert(gNotifies[eng] == 0);
        }
        init();
        put(m.cs[eng], 0x1c04, 3u);
        put(m.hws[eng], 0xbc, 3u);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 0);
    }

    // 3. Occupied EL slots [0..3] or flag1c3c == 0 -> notifies once!
    for (uint32_t eng : {0u, 1u}) {
        for (uint32_t s = 0; s < 4; ++s) {
            init();
            put(m.cs[eng], 0x30 + s * 8, 0x12345ULL);
            armSiblingResume(uint64_t(m.sched), eng);
            afterResume(uint64_t(m.sched));
            assert(gNotifies[eng] == 1);
        }
        init();
        m.cs[eng][0x1c3c] = 0;
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 1);
    }

    // 4. Unconsumed work item in channel range (RCS 0..23, CCS 24..31), respecting waitMask & bindings!
    for (uint32_t ch = 0; ch < 32; ++ch) {
        const uint32_t eng = (ch < 24) ? 0u : 1u;
        init();
        put(m.cs[eng], 0x240, 1ULL << ch);
        put(m.cs[eng], 0x280 + 4 * ch, 1u);
        put(m.q[ch], 0x4040, 10ULL);
        put(m.q[ch], 0x4048, 11ULL);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 1 && gNotifies[1 - eng] == 0);

        // Blocked by waitMask -> no notify.
        init();
        put(m.cs[eng], 0x240, 1ULL << ch);
        put(m.cs[eng], 0x3c0, 1ULL << ch);
        put(m.cs[eng], 0x280 + 4 * ch, 1u);
        put(m.q[ch], 0x4040, 10ULL);
        put(m.q[ch], 0x4048, 11ULL);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 0);

        // Zero bindings -> no notify.
        init();
        put(m.cs[eng], 0x240, 1ULL << ch);
        put(m.q[ch], 0x4040, 10ULL);
        put(m.q[ch], 0x4048, 11ULL);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 0);
    }

    // 5. Deduplication: when BOTH armSiblingResume(sched, 1) AND armRecovery(sched) are armed
    //    with runnable CCS work, afterResume notifies CCS exactly ONCE (not twice!).
    init();
    put(m.cs[1], 0x240, 1ULL << 31);
    put(m.cs[1], 0x280 + 4 * 31, 1u);
    put(m.q[31], 0x4040, 5ULL);
    put(m.q[31], 0x4048, 6ULL);
    armSiblingResume(uint64_t(m.sched), 1u);
    armRecovery(uint64_t(m.sched));
    afterResume(uint64_t(m.sched));
    assert(gNotifies[1] == 1 && resumeNotifyCount == 1);

    // 6. Simultaneous RCS + CCS sibling bitmask (0x3) drains both engines once.
    init();
    put(m.hws[0], 0xbc, 1u);
    put(m.hws[1], 0xbc, 2u);
    armSiblingResume(uint64_t(m.sched), 0u);
    armSiblingResume(uint64_t(m.sched), 1u);
    afterResume(uint64_t(m.sched));
    assert(gNotifies[0] == 1 && gNotifies[1] == 1);
    assert(rcsSibResumeNotifyCount == 1 && resumeNotifyCount == 1);

    // 7. All exclusions (paused, wrong scheduler, wake epoch changed, window expired,
    //    invalidated, engine disabled in acc+0x1300, bad desc engine, bad back-pointer, bad sib arg).
    for (int k = 0; k < 10; ++k) {
        init();
        put(m.hws[1], 0xbc, 1u);
        armSiblingResume(uint64_t(m.sched), k == 9 ? 2u : 1u);
        if (k == 0) m.cs[1][0x1c00] = 1;
        if (k == 1) afterResume(uint64_t(m.sched) + 8);
        if (k == 2) ++ASUSWakeEpochTrace::epoch;
        if (k == 3) ns += Recovery::Window + 1;
        if (k == 4) invalidateRecovery();
        if (k == 5) put(m.acc, 0x1300, 1ULL); // CCS bit cleared
        if (k == 6) m.desc[1][0] = 0;         // wrong desc engine
        if (k == 7) put(m.cs[1], 0x10, uint64_t(m.acc) + 8);
        if (k == 8) gNotifyReturn = false;
        if (k != 1) afterResume(uint64_t(m.sched));
        assert(gNotifies[1] == 0 && resumeNotifyCount == 0);
    }

    // 8. Every single read-fault point inside siblingNeedsNotify (unconsumed-work path exercises all reads).
    init();
    put(m.cs[1], 0x240, 1ULL << 31);
    put(m.cs[1], 0x280 + 4 * 31, 1u);
    put(m.q[31], 0x4040, 5ULL);
    put(m.q[31], 0x4048, 6ULL);
    gReads = 0;
    assert(siblingNeedsNotify(uint64_t(m.sched), 1u));
    const unsigned totalReads = gReads;
    assert(totalReads >= 15u);
    unsigned rejected = 0;
    for (unsigned f = 1; f <= totalReads; ++f) {
        gReads = 0;
        gFailAt = f;
        // Reads 10..12 are the optional CSB check (if CSB check fails to read, it safely falls through
        // to the slots/workqueue check). All mandatory identity/workqueue reads must reject!
        if (!siblingNeedsNotify(uint64_t(m.sched), 1u)) ++rejected;
    }
    gFailAt = 0;
    assert(rejected >= totalReads - 3u);

    // 9. Read-faults on CSB-only path (slots empty, work empty, hws->0xbc == 1): EVERY read fault rejects!
    init();
    put(m.hws[1], 0xbc, 1u);
    gReads = 0;
    assert(siblingNeedsNotify(uint64_t(m.sched), 1u));
    const unsigned csbReads = gReads;
    for (unsigned f = 1; f <= csbReads; ++f) {
        gReads = 0;
        gFailAt = f;
        assert(!siblingNeedsNotify(uint64_t(m.sched), 1u));
    }
    gFailAt = 0;

    printf("PASS CCS5 resume drain: CSB(0..5)+slots+flag+32ch work/wait/bind, dedup, dual-engine, 10 exclusions, csb_faults=%u work_faults=%u/%u\n",
           csbReads, rejected, totalReads);
    return 0;
}
