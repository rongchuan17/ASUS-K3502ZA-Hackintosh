#pragma once
#include <stdint.h>

// Fixes the AppleIntelTGLGraphics IGHardwareCommandStreamer5::processGPUReset()
// (0x3a396) ordering bug during a confirmed shared-domain sibling reset replay:
//   0x3a42a: ring->resetRing()             (zeroes ring buffer & ring->0x64)
//   0x3a43c: ring->resubmitStampToRing()   (emits real GPU PIPE_CONTROL stamp cmd)
//   0x3a446: ctx->updateRingTail(newTail)  (sets LRC image +0x101c = newTail)
//   0x3a44b..0x3a4bb: scans WorkQueue[retire..prod], resubmitting stamps & updating item->tail
//   0x3a4d6: ctx->endReset() -> initRingRegisters() -> 0x7c48e: *(image+0x101c) = 0 !!
//   0x3a526: cs->submitExecList(0x80)      (submits EL0 with RING_HEAD=0, RING_TAIL=0!)
//
// On a primary reset, IGAccelFIFOChannel::resetHardwareAndReplay() (0x4ca1e) hides
// this by immediately calling incrementStamp() + submitStampCommand(). On a sibling
// reset (CCS during RCS reset, or RCS during CCS reset), nobody calls submitStampCommand(),
// so EL0 executes 0 bytes (NO-OP), retires via ACTIVE_TO_IDLE, clears all EL slots, and
// permanently strands the channel with returned < submitted -> infinite 5.18s GPURestartSkipped
// loop & accelerator-lock deadlock on queue exit.
//
// This guard NEVER fabricates or writes any hardware stamp by CPU. Strictly inside
// the synchronous sibling processGPUReset -> submitExecList(0x80) call on the same
// thread, after verifying every identity and confirming RING_HEAD==0 && RING_TAIL==0
// while ring->0x64 > 0, it restores LRC image +0x101c (RING_TAIL) to the exact
// post-reset offset already emitted by Apple's resubmitStampToRing() so real GPU
// hardware executes Apple's stamp commands.
namespace ASUSCcsSiblingTailFix {

constexpr uint32_t kRingOffsetMask = 0x001ffffcu;

enum Stage : uint32_t {
    Idle = 0,
    Armed = 1,
    Applied = 2,
    RejectedContext = 3,
    RejectedState = 4,
    RejectedHeadTailNotZero = 5,
    RejectedRingNotRebuilt = 6,
    RejectedQueueInvalid = 7,
    SkippedUnconsumedSameCtx = 8,
    RejectedReadback = 9,
    NotTriggered = 10,
};

struct Item {
    uint64_t ctx;
    uint32_t tail, aux;
    uint64_t retire;
    uint32_t stamp, flags;
};
static_assert(sizeof(Item) == 32, "IGHwCsWorkItem5 layout");

struct Window {
    uint64_t acc, sched, cs, queue, el0, ctx, channel, ring, buf, image;
    uint64_t preRetire, preConsume, preProd;
    uint32_t engine, index, preBank, ringSize, el0Pos;
    Item preItem;
    uint32_t restoredTail;
    Stage stage;
};

struct Gate {
    uint64_t owner;
    Window window;
    bool enter(uint64_t thread) {
        uint64_t zero = 0;
        return thread && __atomic_compare_exchange_n(
            &owner, &zero, thread, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
    }
    bool hasOwner() const {
        return __builtin_expect(__atomic_load_n(&owner, __ATOMIC_ACQUIRE) != 0ULL, 0);
    }
    Window *current(uint64_t thread) {
        return thread && __atomic_load_n(&owner, __ATOMIC_ACQUIRE) == thread ? &window : nullptr;
    }
    Stage leave(uint64_t thread, uint32_t *outTail = nullptr) {
        if (!current(thread)) return Idle;
        Stage result = (window.stage == Armed) ? NotTriggered : window.stage;
        if (outTail) *outTail = window.restoredTail;
        window = {};
        __atomic_store_n(&owner, 0ULL, __ATOMIC_RELEASE);
        return result;
    }
};

inline uint32_t engineBase(uint32_t engine) {
    return (engine == 0u) ? 0x2000u : (engine == 1u ? 0x1a000u : 0u);
}

template <class Read>
inline bool prepare(Window &w, uint64_t acc, uint32_t sib, Read read) {
    w = {};
    if (!acc || sib > 1u) return false;
    const uint32_t eb = engineBase(sib);
    const uint32_t minIdx = (sib == 0u) ? 0u : 24u;
    const uint32_t maxIdx = (sib == 0u) ? 24u : 32u;

    uint64_t sched = 0, back = 0, cs = 0, desc = 0, slots[4] = {};
    uint32_t curBank = 0;
    uint8_t kind = 0xffu, flag1c3c = 0;
    if (!read(acc, 0x1250u, sched) || !sched ||
        !read(sched, 0x10u, back) || back != acc ||
        !read(sched, 0xca0u + static_cast<uint64_t>(sib) * 8u, cs) || !cs ||
        !read(cs, 0x10u, back) || back != acc ||
        !read(cs, 0x20u, back) || back != sched ||
        !read(cs, 0x28u, desc) || !desc ||
        !read(desc, 0u, kind) || kind != static_cast<uint8_t>(sib) ||
        !read(cs, 0x50u, curBank) || curBank > 1u ||
        !read(cs, 0x1c3cu, flag1c3c) || flag1c3c != 1u ||
        !read(cs, 0x30u, slots)) {
        return false;
    }
    const uint64_t el0 = slots[curBank * 2u];
    const uint64_t el1 = slots[curBank * 2u + 1u];
    const uint32_t pend = 1u - curBank;
    // Active EL0 must exist, pending bank must be empty, and flag1c3c==1 ensures
    // native processGPUReset flips currentBank at 0x3a511 and submits EL0's bank.
    if (!el0 || slots[pend * 2u] != 0u || slots[pend * 2u + 1u] != 0u) return false;

    uint32_t foundIdx = 0xffffffffu;
    uint64_t foundQueue = 0;
    uint32_t foundPos = 0;
    for (uint32_t k = minIdx; k < maxIdx; ++k) {
        uint64_t q = 0;
        if (!read(sched, 0xaa0u + static_cast<uint64_t>(k) * 8u, q)) return false;
        if (q && el0 >= q && (el0 - q) < 0x4000u) {
            if (foundIdx != 0xffffffffu || ((el0 - q) % sizeof(Item)) != 0u) return false;
            foundIdx = k;
            foundQueue = q;
            foundPos = static_cast<uint32_t>((el0 - q) / sizeof(Item));
        }
    }
    if (foundIdx == 0xffffffffu || foundPos >= 512u) return false;

    Item item{};
    uint64_t channel = 0, ring = 0, buf = 0, bufLen = 0, image = 0;
    uint64_t qRetire = 0, qConsume = 0, qProd = 0;
    uint32_t chIdx = 0xffffffffu, rIdx = 0xffffffffu, ringSize = 0, img[4] = {};
    uint8_t ctxKind = 0xffu, ringKind = 0xffu;
    if (!read(el0, 0u, item) || !item.ctx ||
        !read(item.ctx, 0x6cu, ctxKind) || ctxKind != static_cast<uint8_t>(sib)) {
        return false;
    }
    if (el1) {
        uint64_t el1Ctx = 0;
        if (!read(el1, 0u, el1Ctx) || el1Ctx == item.ctx) return false;
    }
    if (!read(item.ctx, 0xb8u, channel) || !channel ||
        !read(channel, 0x20u, chIdx) || chIdx != foundIdx ||
        !read(channel, 0x130u, ring) || !ring ||
        !read(ring, 0x38u, rIdx) || rIdx != foundIdx ||
        !read(ring, 0x40u, ringKind) || ringKind != static_cast<uint8_t>(sib) ||
        !read(ring, 0x8cu, ringSize) || ringSize < 0x1000u || ringSize > 0x100000u ||
        (ringSize & 0xfffu) != 0u ||
        !read(item.ctx, 0x98u, buf) || !buf ||
        !read(buf, 0x20u, bufLen) || bufLen < 0x1400u || bufLen > 0x100000u ||
        !read(buf, 0x38u, image) || !image || (image & 3u) != 0u ||
        !read(image, 0x1010u, img) || img[0] != (eb + 0x34u) || img[2] != (eb + 0x30u) ||
        !read(foundQueue, 0x4000u, qRetire) || qRetire >= 512u ||
        !read(foundQueue, 0x4040u, qConsume) || qConsume >= 512u ||
        !read(foundQueue, 0x4048u, qProd) || qProd >= 512u) {
        return false;
    }
    if (item.retire >= 512u) return false;
    const uint32_t total = static_cast<uint32_t>((qProd - qRetire) & 511u);
    const uint32_t consumed = static_cast<uint32_t>((qConsume - qRetire) & 511u);
    const uint32_t el0Count = static_cast<uint32_t>((item.retire - qRetire) & 511u);
    const uint32_t el0Dist = static_cast<uint32_t>((foundPos - qRetire) & 511u);
    if (el0Count == 0u || el0Count > consumed || consumed > total || el0Dist >= el0Count) return false;

    uint64_t recheckEl0 = 0;
    if (!read(cs, 0x30u + static_cast<uint64_t>(curBank) * 16u, recheckEl0) || recheckEl0 != el0) {
        return false;
    }

    w.acc = acc;
    w.sched = sched;
    w.cs = cs;
    w.queue = foundQueue;
    w.el0 = el0;
    w.ctx = item.ctx;
    w.channel = channel;
    w.ring = ring;
    w.buf = buf;
    w.image = image;
    w.preRetire = qRetire;
    w.preConsume = qConsume;
    w.preProd = qProd;
    w.engine = sib;
    w.index = foundIdx;
    w.preBank = curBank;
    w.ringSize = ringSize;
    w.el0Pos = foundPos;
    w.preItem = item;
    w.restoredTail = 0u;
    w.stage = Armed;
    return true;
}

template <class Read, class WriteTail>
inline bool beforeSubmit(Window &w, uint64_t cs, uint32_t submitFlags, Read read, WriteTail writeTail) {
    if (w.stage != Armed) return false;
    if (cs != w.cs || submitFlags != 0x80u) {
        w.stage = RejectedContext;
        return false;
    }
    w.stage = RejectedState;

    const uint32_t eb = engineBase(w.engine);
    if (!eb) return false;

    uint64_t desc = 0, slotEl0 = 0, ch = 0, r = 0, buf = 0, image = 0;
    uint32_t csbHead = 0, liveBank = 0, img[4] = {};
    uint8_t kind = 0xffu, flag1c3c = 0, forceRestore = 0;
    Item postItem{};
    if (!read(cs, 0x28u, desc) || !desc ||
        !read(desc, 0u, kind) || kind != static_cast<uint8_t>(w.engine) ||
        !read(cs, 0x1c04u, csbHead) || csbHead != 7u ||
        !read(cs, 0x1c3cu, flag1c3c) || flag1c3c != 1u ||
        !read(cs, 0x50u, liveBank) || liveBank != (1u - w.preBank) ||
        !read(cs, 0x30u + static_cast<uint64_t>(w.preBank) * 16u, slotEl0) || slotEl0 != w.el0 ||
        !read(w.el0, 0u, postItem) || postItem.ctx != w.ctx ||
        postItem.stamp != w.preItem.stamp || postItem.retire != w.preItem.retire || postItem.aux != 0u ||
        !read(w.ctx, 0xc9u, forceRestore) || forceRestore != 1u ||
        !read(w.ctx, 0xb8u, ch) || ch != w.channel ||
        !read(w.channel, 0x130u, r) || r != w.ring ||
        !read(w.ctx, 0x98u, buf) || buf != w.buf ||
        !read(w.buf, 0x38u, image) || image != w.image ||
        !read(w.image, 0x1010u, img) || img[0] != (eb + 0x34u) || img[2] != (eb + 0x30u)) {
        return false;
    }

    // Confirm endReset() -> initRingRegisters() (0x7c47d, 0x7c48e) zeroed HEAD and TAIL.
    if (img[1] != 0u || img[3] != 0u) {
        w.stage = RejectedHeadTailNotZero;
        return false;
    }

    // Confirm resetRing() (0x43237) + resubmitStampToRing() (0x3a43c/0x3a4ae) rebuilt ring commands.
    uint32_t ringHead = 0, ringTail = 0, ringSize = 0;
    if (!read(w.ring, 0x60u, ringHead) || !read(w.ring, 0x64u, ringTail) || !read(w.ring, 0x8cu, ringSize) ||
        ringHead != 0u || ringSize != w.ringSize ||
        ringTail == 0u || (ringTail & 7u) != 0u || ringTail >= ringSize ||
        (ringTail & ~kRingOffsetMask) != 0u) {
        w.stage = RejectedRingNotRebuilt;
        return false;
    }

    uint64_t curRetire = 0, curConsume = 0, curProd = 0;
    if (!read(w.queue, 0x4000u, curRetire) || curRetire != w.preRetire ||
        !read(w.queue, 0x4040u, curConsume) || curConsume != w.preConsume ||
        !read(w.queue, 0x4048u, curProd) || curProd >= 512u) {
        w.stage = RejectedQueueInvalid;
        return false;
    }
    const uint32_t total = static_cast<uint32_t>((curProd - curRetire) & 511u);
    const uint32_t consumed = static_cast<uint32_t>((curConsume - curRetire) & 511u);
    const uint32_t el0Count = static_cast<uint32_t>((postItem.retire - curRetire) & 511u);
    const uint32_t el0Dist = static_cast<uint32_t>((w.el0Pos - curRetire) & 511u);
    if (postItem.retire >= 512u || el0Count == 0u || el0Count > consumed || consumed > total ||
        el0Dist >= el0Count) {
        w.stage = RejectedQueueInvalid;
        return false;
    }

    // Compute exact post-reset RING_TAIL for EL0 strictly from the items EL0
    // owns and will retire on ACTIVE_TO_IDLE (0x3ca1b): [curRetire .. el0->retire).
    // Items in [el0->retire .. curConsume) may sit in waitQueue and must not be
    // folded into EL0's tail.
    uint32_t lastTail = 0u;
    for (uint32_t step = 0u; step < el0Count; ++step) {
        const uint32_t idx = static_cast<uint32_t>((curRetire + step) & 511u);
        Item it{};
        if (!read(w.queue, static_cast<uint64_t>(idx) * sizeof(Item), it)) {
            w.stage = RejectedQueueInvalid;
            return false;
        }
        if (it.ctx == w.ctx && (it.flags & 2u) != 0u) {
            if (it.tail <= lastTail || (it.tail & 7u) != 0u || it.tail > ringTail || it.tail >= ringSize) {
                w.stage = RejectedQueueInvalid;
                return false;
            }
            lastTail = it.tail;
        }
    }

    uint32_t targetTail = 0u;
    if (lastTail != 0u) {
        if ((postItem.flags & 2u) != 0u && (postItem.tail == 0u || postItem.tail > lastTail)) {
            w.stage = RejectedQueueInvalid;
            return false;
        }
        targetTail = lastTail;
    } else {
        // No stamp-bearing item in [curRetire .. el0->retire). Check whether any later
        // item in [el0->retire .. curProd) also belongs to w.ctx and had flags & 2.
        for (uint32_t step = el0Count; step < total; ++step) {
            const uint32_t idx = static_cast<uint32_t>((curRetire + step) & 511u);
            Item it{};
            if (!read(w.queue, static_cast<uint64_t>(idx) * sizeof(Item), it)) {
                w.stage = RejectedQueueInvalid;
                return false;
            }
            if (it.ctx == w.ctx && (it.flags & 2u) != 0u) {
                // Do not guess the first resubmitStampToRing size when later unconsumed
                // same-ctx items also appended to ring; evalWorkQueues will dispatch them.
                w.stage = SkippedUnconsumedSameCtx;
                return false;
            }
        }
        // Only 0x3a43c (resubmitStampToRing(el0->stamp, &newTail)) wrote to ring.
        targetTail = ringTail;
    }

    if (targetTail == 0u || (targetTail & 7u) != 0u || targetTail > ringTail ||
        targetTail >= ringSize || (targetTail & ~kRingOffsetMask) != 0u) {
        w.stage = RejectedQueueInvalid;
        return false;
    }

    writeTail(w.image + 0x101cu, targetTail);
    uint32_t readback = 0u;
    if (!read(w.image, 0x101cu, readback) || readback != targetTail) {
        w.stage = RejectedReadback;
        return false;
    }

    w.restoredTail = targetTail;
    w.stage = Applied;
    return true;
}

} // namespace ASUSCcsSiblingTailFix
