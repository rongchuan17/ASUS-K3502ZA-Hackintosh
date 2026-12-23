// Comprehensive native-assembly proof for CCS5 (ASUSCcsSiblingTailFix).
// Links Apple's actual extracted x86-64 machine code from AppleIntelTGLGraphics
// (streamReset/clearRing/buildMarker/updateTail/finishReset/initRegs/clearHead)
// and proves:
//   1. WITHOUT CCS5: endReset()->initRingRegisters() (0x7c48e) zeroes RING_TAIL,
//      leaving [RING_HEAD=0..RING_TAIL=0], so the GPU executes 0 markers and the
//      channel stays stranded (662/677, 1906/1907, 11533/11534).
//   2. WITH CCS5: ASUSCcsSiblingTailFix::beforeSubmit() inside submitExecList(0x80)
//      restores LRC image +0x101c = targetTail, so the GPU executes Apple's own
//      rebuilt stamp markers from [0..targetTail] and advances the HWS stamp natively.
//   3. Covers 1,200 CCS scenarios, 48 RCS sibling scenarios, multi-batch unconsumed
//      continuation, waitQueue isolation (el0->retire < curConsume), non-stamp EL0
//      with later same-ctx stamp (SkippedUnconsumedSameCtx), EL1 different/same ctx,
//      dead-GPU safety (zero CPU stamp writes), every read-fault point in prepare &
//      beforeSubmit, gate contention, and all negative/mutation paths.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include "ASUSCcsSiblingTailFix.hpp"
#include "ASUSCcsReplayOrigin.hpp"
#include "ASUSResetPendingReplay.hpp"

using byte = uint8_t;

struct alignas(16) Model {
    alignas(16) byte cs[0x1d00], desc[0x80], acc[0x1400], sched[0xe00], hw[0x120];
    alignas(16) byte shadow[32], q[0x4100], ctx[0x100], ctxOther[0x100], chan[0x180], ring[0x100];
    alignas(16) byte buf[0x50], image[0x2000], store[0x8000];
    alignas(16) byte machine[0x800], array[512], errors[256];
    alignas(16) byte el1Item[32];
    uint32_t engine, sent, actual, idx, firstTail, issued, count, clears, marker[514];
    uint64_t item;
} m;

template <class T> static T get(const void *p, unsigned o) {
    T v{};
    memcpy(&v, static_cast<const byte *>(p) + o, sizeof v);
    return v;
}
template <class T> static void put(void *p, unsigned o, T v) {
    memcpy(static_cast<byte *>(p) + o, &v, sizeof v);
}
static uint32_t word(const void *p, unsigned o) { return get<uint32_t>(p, o); }
static uint64_t ptr(const void *p, unsigned o) { return get<uint64_t>(p, o); }
static bool local(uint64_t a) { return a >= uint64_t(&m) && a < uint64_t(&m) + sizeof m; }

static ASUSCcsSiblingTailFix::Gate gGate{};
static bool gFixEnabled = false;
static bool gGpuAlive = true;
static bool gDropWrite = false;
static uint32_t gWriteCount = 0;
static uint32_t gReadCount = 0;
static uint32_t gFailReadAt = 0;
static uint64_t gSubmitThread = 1;
static uint64_t gOverrideSubmitCs = 0;
static uint32_t gOverrideSubmitFlags = 0;
static void (*gPreSubmitMutate)() = nullptr;

static auto makeReader() {
    return [](uint64_t p, uint64_t off, auto &v) -> bool {
        if (++gReadCount == gFailReadAt) return false;
        if (!p || p > UINT64_MAX - off) return false;
        const uint64_t a = p + off;
        if (!local(a) || !local(a + sizeof(v) - 1)) return false;
        memcpy(&v, reinterpret_cast<const void *>(a), sizeof(v));
        return true;
    };
}

static auto makeWriter() {
    return [](uint64_t addr, uint32_t val) {
        ++gWriteCount;
        assert(addr == uint64_t(m.image) + 0x101cu);
        if (!gDropWrite) {
            __atomic_store_n(reinterpret_cast<uint32_t *>(addr), val, __ATOMIC_RELEASE);
        }
    };
}

// Simulated GPU command-ring execution: ONLY executes commands actually present in
// ring storage between LRC RING_HEAD (image+0x1014) and RING_TAIL (image+0x101c).
// Advances hardware HWS stamp ONLY on real PIPE_CONTROL marker tokens emitted by
// Apple's buildMarker() (0x43280). Never synthesizes a stamp if RING_HEAD==RING_TAIL
// or if the GPU is wedged (gGpuAlive == false).
static unsigned runGpuRing(uint32_t &executedBytes) {
    executedBytes = 0;
    if (!gGpuAlive) return 0;
    const uint32_t head = word(m.image, 0x1014) & ASUSCcsSiblingTailFix::kRingOffsetMask;
    const uint32_t tail = word(m.image, 0x101c) & ASUSCcsSiblingTailFix::kRingOffsetMask;
    assert(head <= tail && tail <= sizeof(m.store) && (head & 3u) == 0 && (tail & 3u) == 0);
    unsigned stampsWritten = 0;
    for (uint32_t off = head; off + 8u <= tail; off += 4u) {
        if (word(m.store, off) == 0xdecafbadu) {
            m.actual = word(m.store, off + 4u);
            ++stampsWritten;
            off += 4u;
        }
    }
    executedBytes = tail - head;
    put(m.image, 0x1014, tail);
    return stampsWritten;
}

extern "C" {
void streamReset(void *);
void unbindContext(void *, void *);
void begin(void *p) { assert(p == m.ctx); }
void *storage(void *p) {
    assert(p == m.buf || p == m.store);
    return p == m.buf ? m.image : m.store;
}
void *zeroRing(void *p, int value, size_t n) {
    assert(p == m.store && !value && n == sizeof m.store);
    ++m.clears;
    return memset(p, value, n);
}
bool sameContext(void *a, void *b) { return a == b; }
void noteRef(int n, void *p) { assert(n == 1 && p == m.ctx + 0x62); }
void enableIRQ(void *p, unsigned i) { assert(p == m.cs && i == m.idx); }
void initAddress(void *p) {
    assert(p == m.ctx);
    m.firstTail = word(m.image, 0x101c);
    assert(m.firstTail > 0);
}
void control(void *p, bool enabled) { assert(p == m.ctx && enabled); }
unsigned space(void *p) {
    assert(p == m.ring);
    return 24;
}
bool reserve(void *p, unsigned n) {
    assert(p == m.ring && n == 24);
    return true;
}
void emit(void *p, unsigned v) {
    assert(p == m.ring);
    auto tail = word(p, 0x64);
    assert(tail <= sizeof m.store - 4);
    put(m.store, tail, v);
    put(p, 0x64, tail + 4);
}
void marker(void *p, uint32_t value, int armed) {
    assert(p == m.ring && armed == 1 && m.count < 514);
    m.marker[m.count++] = value;
    emit(p, 0xdecafbadu);
    emit(p, value);
}
void observeSubmit(void *p, unsigned flags) {
    assert(p == m.cs && flags == 0x80 && m.ctx[0xc9] == 1);
    ++m.issued;
    // Before CCS5 runs, Apple's endReset()->initRingRegisters() (0x7c48e) ALWAYS zeroed HEAD & TAIL!
    assert(word(m.image, 0x1014) == 0u && word(m.image, 0x101c) == 0u);
    assert(word(m.ring, 0x64) > 0u && m.firstTail > 0u && m.count > 0u);
    assert(ptr(m.cs, 0x30 + 16 * (1 - word(m.cs, 0x50))) == m.item);
    if (gPreSubmitMutate) gPreSubmitMutate();
    if (gFixEnabled && gGate.hasOwner()) {
        if (auto *w = gGate.current(gSubmitThread)) {
            const uint64_t csArg = gOverrideSubmitCs ? gOverrideSubmitCs : uint64_t(p);
            const uint32_t flArg = gOverrideSubmitFlags ? gOverrideSubmitFlags : flags;
            ASUSCcsSiblingTailFix::beforeSubmit(*w, csArg, flArg, makeReader(), makeWriter());
        }
    }
    m.cs[0x1c3c] = 0;
    m.ctx[0xc9] = 0;
}
}

static void setup(unsigned engine, unsigned bank, unsigned idx, unsigned head,
                  unsigned el0Items, unsigned waitItems, unsigned unconsumedItems,
                  uint32_t sent, uint32_t real, unsigned el0Mode, unsigned laterMode) {
    m = {};
    m.engine = engine;
    m.idx = idx;
    m.sent = sent;
    m.actual = real;
    const unsigned total = el0Items + waitItems + unconsumedItems;
    assert(engine <= 1 && bank <= 1 && head < 512 && el0Items >= 1 && total < 512);
    if (engine == 0) assert(idx < 24);
    else assert(idx >= 24 && idx < 32);

    const uint32_t eb = engine == 0 ? 0x2000u : 0x1a000u;
    put(m.acc, 0x380, m.machine);
    put(m.acc, 0x1250, m.sched);
    put(m.machine, 0x10, m.acc);
    put(m.machine, 0x30, 64u);
    put(m.machine, 0x28, m.array);
    put(m.array, idx * 8, &m.actual);
    put(m.machine, 0x104 + idx * 24, sent);
    put(m.machine, 0x98, m.errors);
    put(m.errors, idx * 4, 2u);

    put(m.cs, 0x10, m.acc);
    put(m.cs, 0x20, m.sched);
    put(m.cs, 0x28, m.desc);
    m.desc[0] = uint8_t(engine);
    put(m.cs, 0x50, bank);
    put(m.cs, 0x68, m.hw);
    put(m.cs, 0x1c04, 5u);
    put(m.hw, 0xbc, 5u);
    m.cs[0x1c3c] = 1;
    put(m.cs, 0x240, 1ULL << idx);
    put(m.cs, 0x280 + 4 * idx, 1u);

    put(m.sched, 0x10, m.acc);
    put(m.sched, 0xca0 + engine * 8, m.cs);
    put(m.sched, 0xaa0 + 8 * idx, m.q);

    m.ctx[0x6c] = uint8_t(engine);
    put(m.ctx, 0xb8, m.chan);
    put(m.chan, 0x20, idx);
    put(m.chan, 0x130, m.ring);
    put(m.ring, 0x18, m.shadow);
    put(m.ring, 0x38, idx);
    m.ring[0x40] = uint8_t(engine);
    put(m.ring, 0x80, m.store);
    put(m.ring, 0x8c, uint32_t(sizeof m.store));

    put(m.ctx, 0x98, m.buf);
    put(m.buf, 0x38, m.image);
    put(m.buf, 0x20, uint64_t(sizeof m.image));
    put(m.image, 0x1010, eb + 0x34u);
    put(m.image, 0x1018, eb + 0x30u);
    put(m.image, 0x1014, 0x10u);
    put(m.image, 0x101c, 0x350u);
    memset(m.store, 0xa5, sizeof m.store);

    const unsigned start = (head + 512 - el0Items) % 512;
    const unsigned consume = (head + waitItems) % 512;
    const unsigned prod = (consume + unconsumedItems) % 512;
    put(m.q, 0x4000, uint64_t(start));
    put(m.q, 0x4040, uint64_t(consume));
    put(m.q, 0x4048, uint64_t(prod));

    for (unsigned k = 0; k < total; ++k) {
        const unsigned pos = (start + k) % 512;
        const unsigned off = 32 * pos;
        put(m.q, off, m.ctx);
        put(m.q, off + 8, 0x350u);
        put(m.q, off + 12, 77u);
        put(m.q, off + 16, uint64_t((pos + 1) % 512));
        put(m.q, off + 24, sent - total + 1 + k);
        uint32_t fl = 3u;
        if (k < el0Items) {
            // el0Mode: 0=all stamp, 1=none stamp, 2=even indices stamp
            fl = (el0Mode == 0 || (el0Mode == 2 && (k % 2 == 0))) ? 3u : 1u;
            m.item = uint64_t(m.q + off);
        } else {
            // laterMode: 0=all stamp, 1=none stamp
            fl = (laterMode == 0) ? 3u : 1u;
        }
        put(m.q, off + 28, fl);
    }
    put(m.cs, 0x30 + 16 * bank, m.item);
}

static void resetHooks() {
    gGate = {};
    gFixEnabled = true;
    gGpuAlive = true;
    gDropWrite = false;
    gWriteCount = 0;
    gReadCount = 0;
    gFailReadAt = 0;
    gSubmitThread = 1;
    gOverrideSubmitCs = 0;
    gOverrideSubmitFlags = 0;
    gPreSubmitMutate = nullptr;
}

static ASUSCcsSiblingTailFix::Stage runNativeReset(bool withFix, uint32_t *outTail = nullptr) {
    gFixEnabled = withFix;
    gWriteCount = 0;
    bool held = false;
    if (withFix) {
        assert(gGate.enter(1));
        if (ASUSCcsSiblingTailFix::prepare(gGate.window, uint64_t(m.acc), m.engine, makeReader())) {
            held = true;
        } else {
            gGate.leave(1);
            return ASUSCcsSiblingTailFix::Idle;
        }
    }
    streamReset(m.cs);
    if (held) {
        return gGate.leave(1, outTail);
    }
    return ASUSCcsSiblingTailFix::Idle;
}

static void testRealWitnessBeforeAfter() {
    struct Witness {
        const char *name;
        unsigned bank, idx, head, items;
        uint32_t sent, real;
    };
    const Witness cases[] = {
        {"159-ch25", 0, 25, 270, 1, 11534, 11533},
        {"183-ch29", 1, 29, 371, 1, 1907, 1906},
        {"2124-ch31-15", 1, 31, 5, 15, 677, 662},
        {"2124-ch31-1", 0, 31, 5, 1, 677, 662},
    };
    for (const auto &c : cases) {
        // 1. WITHOUT CCS5: stranded!
        resetHooks();
        setup(1, c.bank, c.idx, c.head, c.items, 0, 0, c.sent, c.real, 0, 0);
        struct Stream { uint64_t streamer, slots[4], progress; uint32_t valid, currentBank, csbHead, flag1c3c; };
        Stream pre{uint64_t(m.cs), {}, 0, 1, c.bank, 5, 1};
        memcpy(pre.slots, m.cs + 0x30, 32);
        ASUSCcsReplayOrigin::Sample orig{};
        assert(ASUSCcsReplayOrigin::sample(uint64_t(m.acc), pre, c.bank, makeReader(), orig));

        runNativeReset(false);
        assert(m.issued == 1 && gWriteCount == 0);
        assert(word(m.image, 0x1014) == 0u && word(m.image, 0x101c) == 0u);
        Stream postOff{uint64_t(m.cs), {}, 0, 1, word(m.cs, 0x50), word(m.cs, 0x1c04), m.cs[0x1c3c]};
        memcpy(postOff.slots, m.cs + 0x30, 32);
        const uint32_t cmpOff = ASUSCcsReplayOrigin::compare(uint64_t(m.acc), pre, postOff, orig, true, makeReader());
        assert((cmpOff & ASUSCcsReplayOrigin::AfterReplay) != 0u);
        assert((cmpOff & (1u << 25)) != 0u); // bit 25 = post_head_tail_zero == 1 (BUG!)

        uint32_t bytesOff = 0;
        const unsigned stampsOff = runGpuRing(bytesOff);
        assert(stampsOff == 0u && bytesOff == 0u && m.actual == c.real);

        // 2. WITH CCS5: restored RING_TAIL -> real GPU execution advances stamp to sent!
        resetHooks();
        setup(1, c.bank, c.idx, c.head, c.items, 0, 0, c.sent, c.real, 0, 0);
        assert(ASUSCcsReplayOrigin::sample(uint64_t(m.acc), pre, c.bank, makeReader(), orig));

        uint32_t restoredTail = 0;
        const auto stage = runNativeReset(true, &restoredTail);
        assert(stage == ASUSCcsSiblingTailFix::Applied && gWriteCount == 1 && !gGate.hasOwner());
        assert(restoredTail > 0u && restoredTail == word(m.ring, 0x64));
        assert(word(m.image, 0x1014) == 0u && word(m.image, 0x101c) == restoredTail);
        Stream postOn{uint64_t(m.cs), {}, 0, 1, word(m.cs, 0x50), word(m.cs, 0x1c04), m.cs[0x1c3c]};
        memcpy(postOn.slots, m.cs + 0x30, 32);
        const uint32_t cmpOn = ASUSCcsReplayOrigin::compare(uint64_t(m.acc), pre, postOn, orig, true, makeReader());
        assert((cmpOn & ASUSCcsReplayOrigin::AfterReplay) != 0u);
        assert((cmpOn & (1u << 25)) == 0u); // bit 25 = post_head_tail_zero == 0 (FIXED!)

        uint32_t bytesOn = 0;
        const unsigned stampsOn = runGpuRing(bytesOn);
        assert(bytesOn == restoredTail && stampsOn == c.items + 1u);
        assert(m.actual == c.sent);
        assert(word(m.image, 0x1014) == restoredTail);
        printf("witness %s: WITHOUT=%u/%u(bit25=1,bytes=0) -> WITH=%u/%u(bit25=0,tail=0x%x,markers=%u)\n",
               c.name, c.real, c.sent, m.actual, c.sent, restoredTail, stampsOn);
    }
}

static void testCcs1200Matrix() {
    unsigned totalCases = 0;
    for (unsigned bank : {0u, 1u}) {
        for (unsigned idx = 24u; idx < 32u; ++idx) {
            for (unsigned head : {0u, 5u, 270u, 371u, 505u}) {
                for (unsigned n : {1u, 2u, 15u, 32u, 64u}) {
                    for (unsigned mode : {0u, 1u, 2u}) {
                        resetHooks();
                        const uint32_t sent = 10000u + totalCases;
                        const uint32_t real = sent - n;
                        setup(1, bank, idx, head, n, 0, 0, sent, real, mode, 0);
                        uint32_t tail = 0;
                        const auto st = runNativeReset(true, &tail);
                        assert(st == ASUSCcsSiblingTailFix::Applied && gWriteCount == 1);
                        assert(tail == word(m.ring, 0x64) && tail > 0u);
                        uint32_t bytes = 0;
                        const unsigned execStamps = runGpuRing(bytes);
                        assert(bytes == tail && execStamps >= 1u);
                        // Expected stamp:
                        // - mode 0: last item had stamp == sent
                        // - mode 1: only 0x3a43c emitted el0->stamp == sent
                        // - mode 2: last even item had stamp == (n%2==1 ? sent : sent-1)
                        const uint32_t expected = (mode == 2 && (n % 2u == 0u)) ? (sent - 1u) : sent;
                        assert(m.actual == expected);
                        ++totalCases;
                    }
                }
            }
        }
    }
    assert(totalCases == 1200u);
    printf("PASS CCS matrix: %u/1200 active EL0 cases restored & executed natively\n", totalCases);
}

static void testRcsSiblingMatrix() {
    unsigned rcsCases = 0;
    for (unsigned bank : {0u, 1u}) {
        for (unsigned idx = 0u; idx < 24u; ++idx) {
            resetHooks();
            const uint32_t sent = 5000u + idx * 10u;
            const uint32_t real = sent - 3u;
            setup(0, bank, idx, (idx * 23u) % 512u, 3u, 0u, 2u, sent, real, 0u, 0u);
            uint32_t tail = 0;
            const auto st = runNativeReset(true, &tail);
            assert(st == ASUSCcsSiblingTailFix::Applied && gWriteCount == 1);
            // EL0 owns first 3 items (sent-4, sent-3, sent-2); unconsumed has 2 items (sent-1, sent).
            const uint32_t el0Tail = word(reinterpret_cast<void *>(m.item), 8u);
            assert(tail == el0Tail && tail < word(m.ring, 0x64));
            uint32_t bytes = 0;
            runGpuRing(bytes);
            assert(bytes == el0Tail && m.actual == sent - 2u);
            // Subsequent evalWorkQueues dispatch of the 2 unconsumed items sets RING_TAIL = ring->0x64:
            const uint32_t ringTail = word(m.ring, 0x64);
            put(m.image, 0x101c, ringTail);
            uint32_t bytes2 = 0;
            const unsigned stamps2 = runGpuRing(bytes2);
            assert(bytes2 == ringTail - el0Tail && stamps2 == 2u && m.actual == sent);
            ++rcsCases;
        }
    }
    assert(rcsCases == 48u);
    printf("PASS RCS sibling matrix: %u/48 indices x banks restored, unconsumed tail continuity verified\n", rcsCases);
}

static void testWaitQueueAndUnconsumedSemantics() {
    // Case A: WaitQueue isolation (el0->retire < curConsume).
    // EL0 owns 2 items (674, 675); 1 waiting item (676) sits in [el0->retire .. curConsume);
    // 1 unconsumed item (677) sits in [curConsume .. curProd).
    // EL0 MUST NOT advance RING_TAIL past item 675!
    resetHooks();
    setup(1, 1, 31, 5, 2, 1, 1, 677, 673, 0, 0);
    uint32_t tail = 0;
    assert(runNativeReset(true, &tail) == ASUSCcsSiblingTailFix::Applied);
    const uint32_t el0Tail = word(reinterpret_cast<void *>(m.item), 8u);
    const uint32_t waitTail = word(m.q, 32u * 5u + 8u);
    const uint32_t unconsTail = word(m.q, 32u * 6u + 8u);
    assert(tail == el0Tail && tail < waitTail && waitTail < unconsTail && unconsTail == word(m.ring, 0x64));
    uint32_t bytes = 0;
    runGpuRing(bytes);
    assert(bytes == el0Tail && m.actual == 675u); // 676 (waitQueue) NOT prematurely completed!
    // Later when waitQueue wakes and submits 676:
    put(m.image, 0x101c, waitTail);
    runGpuRing(bytes);
    assert(m.actual == 676u);
    // Later when unconsumed 677 dispatches:
    put(m.image, 0x101c, unconsTail);
    runGpuRing(bytes);
    assert(m.actual == 677u);

    // Case B: Non-stamp EL0 (flags & 2 == 0) + unconsumed same-ctx stamp item -> SkippedUnconsumedSameCtx.
    // Zero write during EL0 reset; later dispatch of unconsumed item runs [0 .. unconsTail] covering BOTH.
    resetHooks();
    setup(1, 0, 29, 371, 1, 0, 1, 1908, 1906, 1, 0);
    assert(runNativeReset(true, &tail) == ASUSCcsSiblingTailFix::SkippedUnconsumedSameCtx);
    assert(gWriteCount == 0 && word(m.image, 0x101c) == 0u);
    runGpuRing(bytes);
    assert(bytes == 0 && m.actual == 1906u);
    // Next dispatch of unconsumed item sets RING_TAIL = q[371].tail:
    const uint32_t nextTail = word(m.q, 32u * 371u + 8u);
    assert(nextTail == word(m.ring, 0x64) && nextTail > 0u);
    put(m.image, 0x101c, nextTail);
    const unsigned both = runGpuRing(bytes);
    assert(bytes == nextTail && both == 2u && m.actual == 1908u);

    // Case C: Non-stamp EL0 + unconsumed non-stamp item -> Applied with ringTail!
    resetHooks();
    setup(1, 0, 29, 371, 1, 0, 1, 1908, 1906, 1, 1);
    assert(runNativeReset(true, &tail) == ASUSCcsSiblingTailFix::Applied && gWriteCount == 1);
    assert(tail == word(m.ring, 0x64));
    runGpuRing(bytes);
    assert(m.actual == 1907u);

    // Case D: Dead GPU -> native-stamp-only contract! RING_TAIL restored, HWS stamp stays 662!
    resetHooks();
    gGpuAlive = false;
    setup(1, 1, 31, 5, 1, 0, 0, 677, 662, 0, 0);
    assert(runNativeReset(true, &tail) == ASUSCcsSiblingTailFix::Applied && gWriteCount == 1);
    assert(runGpuRing(bytes) == 0u && bytes == 0u && m.actual == 662u);

    // Case E: EL1 with DIFFERENT ctx allowed; EL1 with SAME ctx rejected.
    resetHooks();
    setup(1, 1, 31, 5, 1, 0, 0, 677, 662, 0, 0);
    put(m.el1Item, 0, m.ctxOther);
    put(m.cs, 0x38 + 16 * 1, m.el1Item);
    assert(runNativeReset(true, &tail) == ASUSCcsSiblingTailFix::Applied && gWriteCount == 1);
    runGpuRing(bytes);
    assert(m.actual == 677u);

    resetHooks();
    setup(1, 1, 31, 5, 1, 0, 0, 677, 662, 0, 0);
    put(m.el1Item, 0, m.ctx);
    put(m.cs, 0x38 + 16 * 1, m.el1Item);
    assert(runNativeReset(true, &tail) == ASUSCcsSiblingTailFix::Idle && gWriteCount == 0);

    // Case F: Empty EL0 (0x3a3c8 early return) -> prepare false; or armed gate returns NotTriggered.
    resetHooks();
    setup(1, 1, 31, 5, 1, 0, 0, 677, 662, 0, 0);
    assert(gGate.enter(1));
    assert(ASUSCcsSiblingTailFix::prepare(gGate.window, uint64_t(m.acc), 1u, makeReader()));
    put(m.cs, 0x30 + 16 * 1, 0ULL); // simulate EL0 cleared before streamReset
    streamReset(m.cs);
    assert(m.issued == 0 && gWriteCount == 0);
    assert(gGate.leave(1) == ASUSCcsSiblingTailFix::NotTriggered);

    printf("PASS waitQueue isolation, non-stamp skip, dead-GPU native-only, EL1 diff/same ctx, 0x3a3c8 early return\n");
}

static void testFaultsAndNegatives() {
    // 1. Every read-fault point in prepare().
    resetHooks();
    setup(1, 1, 31, 5, 2, 0, 0, 677, 662, 0, 0);
    gReadCount = 0;
    ASUSCcsSiblingTailFix::Window w{};
    assert(ASUSCcsSiblingTailFix::prepare(w, uint64_t(m.acc), 1u, makeReader()));
    const uint32_t prepReads = gReadCount;
    assert(prepReads >= 25u);
    for (uint32_t f = 1; f <= prepReads; ++f) {
        gReadCount = 0;
        gFailReadAt = f;
        ASUSCcsSiblingTailFix::Window tmp{};
        assert(!ASUSCcsSiblingTailFix::prepare(tmp, uint64_t(m.acc), 1u, makeReader()));
    }
    gFailReadAt = 0;

    // 2. Every read-fault point in beforeSubmit().
    resetHooks();
    setup(1, 1, 31, 5, 2, 0, 0, 677, 662, 0, 0);
    assert(gGate.enter(1));
    assert(ASUSCcsSiblingTailFix::prepare(gGate.window, uint64_t(m.acc), 1u, makeReader()));
    gFixEnabled = false;
    streamReset(m.cs); // run Apple's native processGPUReset without beforeSubmit yet
    m.cs[0x1c3c] = 1;
    m.ctx[0xc9] = 1;
    const auto savedWin = gGate.window;
    gReadCount = 0;
    gWriteCount = 0;
    assert(ASUSCcsSiblingTailFix::beforeSubmit(gGate.window, uint64_t(m.cs), 0x80u, makeReader(), makeWriter()));
    const uint32_t subReads = gReadCount;
    assert(subReads >= 20u && gWriteCount == 1u);
    for (uint32_t f = 1; f <= subReads; ++f) {
        put(m.image, 0x101c, 0u);
        gGate.window = savedWin;
        gReadCount = 0;
        gFailReadAt = f;
        gWriteCount = 0;
        assert(!ASUSCcsSiblingTailFix::beforeSubmit(gGate.window, uint64_t(m.cs), 0x80u, makeReader(), makeWriter()));
        // Only the final readback fault (f == subReads) occurs after the write; all prior faults do 0 writes.
        if (f < subReads) assert(gWriteCount == 0 && word(m.image, 0x101c) == 0u);
        else assert(gGate.window.stage == ASUSCcsSiblingTailFix::RejectedReadback);
    }
    gGate.leave(1);
    gFailReadAt = 0;

    // 3. Gate contention & wrong thread.
    resetHooks();
    assert(!gGate.enter(0));
    assert(gGate.enter(1));
    assert(!gGate.enter(1));
    assert(!gGate.enter(2));
    assert(gGate.current(2) == nullptr && gGate.current(1) == &gGate.window);
    assert(gGate.leave(2) == ASUSCcsSiblingTailFix::Idle && gGate.hasOwner());
    assert(gGate.leave(1) == ASUSCcsSiblingTailFix::Idle && !gGate.hasOwner());

    // 4. Specific stage rejections during native streamReset -> observeSubmit.
    struct NegCase {
        const char *name;
        ASUSCcsSiblingTailFix::Stage want;
        void (*setupMut)();
    };
    const NegCase negs[] = {
        {"wrong-cs", ASUSCcsSiblingTailFix::RejectedContext, []() { gOverrideSubmitCs = uint64_t(m.cs) + 8; }},
        {"wrong-flags", ASUSCcsSiblingTailFix::RejectedContext, []() { gOverrideSubmitFlags = 0x40u; }},
        {"wrong-thread", ASUSCcsSiblingTailFix::NotTriggered, []() { gSubmitThread = 2; }},
        {"csbHead-not-7", ASUSCcsSiblingTailFix::RejectedState, []() { put(m.cs, 0x1c04, 5u); }},
        {"bank-not-flipped", ASUSCcsSiblingTailFix::RejectedState, []() { put(m.cs, 0x50, 1u); }},
        {"forceRestore-zero", ASUSCcsSiblingTailFix::RejectedState, []() { m.ctx[0xc9] = 0; }},
        {"aux-nonzero", ASUSCcsSiblingTailFix::RejectedState, []() { put(reinterpret_cast<void *>(m.item), 12, 1u); }},
        {"head-nonzero", ASUSCcsSiblingTailFix::RejectedHeadTailNotZero, []() { put(m.image, 0x1014, 0x10u); }},
        {"tail-nonzero", ASUSCcsSiblingTailFix::RejectedHeadTailNotZero, []() { put(m.image, 0x101c, 0x10u); }},
        {"ringHead-nonzero", ASUSCcsSiblingTailFix::RejectedRingNotRebuilt, []() { put(m.ring, 0x60, 8u); }},
        {"ringTail-zero", ASUSCcsSiblingTailFix::RejectedRingNotRebuilt, []() { put(m.ring, 0x64, 0u); }},
        {"ringTail-unaligned", ASUSCcsSiblingTailFix::RejectedRingNotRebuilt, []() { put(m.ring, 0x64, 12u); }},
        {"ringTail-oob", ASUSCcsSiblingTailFix::RejectedRingNotRebuilt, []() { put(m.ring, 0x64, uint32_t(sizeof(m.store))); }},
        {"retire-moved", ASUSCcsSiblingTailFix::RejectedQueueInvalid, []() { put(m.q, 0x4000, 4ULL); }},
        {"consume-moved", ASUSCcsSiblingTailFix::RejectedQueueInvalid, []() { put(m.q, 0x4040, 6ULL); }},
        {"prod-oob", ASUSCcsSiblingTailFix::RejectedQueueInvalid, []() { put(m.q, 0x4048, 512ULL); }},
        {"item-tail-oob", ASUSCcsSiblingTailFix::RejectedQueueInvalid, []() { put(reinterpret_cast<void *>(m.item), 8, 0x7ff8u); }},
        {"bad-lrc-tag", ASUSCcsSiblingTailFix::RejectedState, []() { put(m.image, 0x1018, 0x2030u); }},
        {"readback-mismatch", ASUSCcsSiblingTailFix::RejectedReadback, []() { gDropWrite = true; }},
    };
    for (const auto &nc : negs) {
        resetHooks();
        setup(1, 1, 31, 5, 2, 0, 0, 677, 662, 0, 0);
        gPreSubmitMutate = nc.setupMut;
        const auto got = runNativeReset(true);
        assert(got == nc.want);
        if (nc.want != ASUSCcsSiblingTailFix::RejectedReadback) {
            assert(gWriteCount == 0u);
        }
        assert(!gGate.hasOwner());
    }

    // 5. Bad prepare preconditions (pending bank non-empty, flag1c3c==0, bad engine, bad tags, bad ringSize).
    for (int k = 0; k < 7; ++k) {
        resetHooks();
        setup(1, 1, 31, 5, 1, 0, 0, 677, 662, 0, 0);
        if (k == 0) put(m.cs, 0x30, m.item);             // pending bank non-empty
        if (k == 1) m.cs[0x1c3c] = 0;                    // flag1c3c == 0
        if (k == 2) put(m.ring, 0x8c, 0x800u);           // ringSize < 0x1000
        if (k == 3) put(m.buf, 0x20, 0x1000ULL);         // bufLen < 0x1400
        if (k == 4) put(m.image, 0x1010, 0x2034u);       // wrong LRC tag for CCS
        if (k == 5) put(m.q, 32u * 4u + 16u, 512ULL);    // item.retire >= 512
        if (k == 6) put(m.q, 32u * 4u + 16u, 4ULL);      // el0Count == 0
        ASUSCcsSiblingTailFix::Window tmp{};
        assert(!ASUSCcsSiblingTailFix::prepare(tmp, uint64_t(m.acc), 1u, makeReader()));
    }

    printf("PASS faults & negatives: prepare_faults=%u beforeSubmit_faults=%u neg_stages=%zu prep_rejects=7 gate_contention=OK\n",
           prepReads, subReads, sizeof(negs) / sizeof(negs[0]));
}

int main() {
    testRealWitnessBeforeAfter();
    testCcs1200Matrix();
    testRcsSiblingMatrix();
    testWaitQueueAndUnconsumedSemantics();
    testFaultsAndNegatives();
    puts("PASS ALL CCS5 native-assembly sibling RING_TAIL tests");
    return 0;
}
