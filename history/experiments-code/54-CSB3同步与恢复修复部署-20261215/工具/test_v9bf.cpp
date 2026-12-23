#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "../候选/kernel-v9bf2-csb3/source/ASUSResetPendingReplay.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSCcsRestoreCheck.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSGtFreqPolicy.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSStrandedChannelDiag.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSCcsTimeoutObservation.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSCsbSemWaitFix.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSRcsPriSched.hpp"
#include "../候选/kernel-v9bf2-csb3/source/ASUSFwGracePolicy.hpp"

namespace {

void testResetPendingReplayP01() {
    using namespace ASUSResetPendingReplay;
    uint64_t workItem = 0xffff800011223300ULL;
    uint64_t ctxPtr = 0xffff800099887700ULL;

    // 1. Exact reproduction of 40-v9be2 reset.json:
    // Pre-reset: bank=0, flag=1, slots=[workItem, 0, 0, 0] -> active EL0 occupied + flag1c3c!=0
    uint64_t preSlots[4] = {workItem, 0, 0, 0};
    auto preFlip = capturePreReset(0, 1, preSlots);
    assert(preFlip.valid);
    assert(willNativeProcessGpuResetFlip(preFlip));

    // Native processGPUReset flips currentBank 0->1 and clears flag1c3c=0.
    // Post-reset looks identical to unsubmitted bank 0!
    State post{};
    post.currentBank = 1;
    post.flag1c3c = 0;
    post.slots[0] = workItem;
    post.pendingWorkItem = workItem;
    post.pendingCtx = ctxPtr;
    assert(shouldResubmit(post)); // Old check falsely returned true!
    assert(!shouldAllowPostResetResubmit(preFlip, post.currentBank));
    assert(!shouldResubmitGuarded(preFlip, post, post));

    // 2. Genuine 0x3a3c8 early-return drop:
    // Pre-reset: active EL0 (bank 0) is NULL while pending EL0 (bank 1) is non-NULL, bank stays 0.
    uint64_t preDropSlots[4] = {0, 0, workItem, 0};
    auto preDrop = capturePreReset(0, 0, preDropSlots);
    assert(preDrop.valid);
    preDrop.pendingCtx = ctxPtr;
    assert(!willNativeProcessGpuResetFlip(preDrop));
    State dropPost{};
    dropPost.currentBank = 0;
    dropPost.flag1c3c = 0;
    dropPost.slots[2] = workItem;
    dropPost.pendingWorkItem = workItem;
    dropPost.pendingCtx = ctxPtr;
    assert(shouldAllowPostResetResubmit(preDrop, dropPost.currentBank));
    assert(shouldResubmitGuarded(preDrop, dropPost, dropPost));

    // 3. Unstable state across double read -> rejected
    State changed = dropPost;
    changed.slots[2] = 0;
    assert(!shouldResubmitGuarded(preDrop, dropPost, changed));

    // 4. Invalid bank or flag1c3c != 0 -> rejected
    State badBank = dropPost;
    badBank.currentBank = 2;
    assert(!shouldResubmitGuarded(preDrop, badBank, badBank));
    State badFlag = dropPost;
    badFlag.flag1c3c = 1;
    assert(!shouldResubmitGuarded(preDrop, badFlag, badFlag));

    // 5. K8 fail-closed: invalid pre-reset state must reject post-reset resubmit
    PreResetState invalidPre{};
    assert(!invalidPre.valid);
    assert(!shouldAllowPostResetResubmit(invalidPre, 0u));
    assert(!shouldResubmitGuarded(invalidPre, dropPost, dropPost));
}

void testGtFreqPolicy() {
    using namespace ASUSGtFreqPolicy;
    Config cfg{};
    State st{};
    const uint64_t t0 = 1000000000ULL;

    // Init starts at midFloor (1050 MHz)
    assert(selectAdaptiveFloorMhz(st, cfg, t0, 100) == 1050u);

    // 1 calm window (200 ms) keeps 1050 (hysteresis = 2)
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 210000000ULL, 102) == 1050u);
    // 2nd calm window steps down to 600 MHz
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 420000000ULL, 104) == 600u);

    // Burst (> 50 submits inside <= 200 ms) immediately jumps to 1500 MHz
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 450000000ULL, 180) == 1500u);

    // Window ending at t0+660ms after burst (180 -> 260 in 210ms = 380/s >= 300/s) -> stays 1500
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 660000000ULL, 260) == 1500u);
    // 1st moderate window (190/s) holds 1500 via downHysteresis=2, 2nd moderate window steps to 1050
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 870000000ULL, 300) == 1500u);
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 1080000000ULL, 340) == 1050u);

    // High rate (>= 300/s) immediately jumps back up to 1500
    assert(selectAdaptiveFloorMhz(st, cfg, t0 + 1290000000ULL, 440) == 1500u);

    // K2: Heavy low-submit-count workload (e.g., 30 fps game/render with 60% GPU busy time, only 15 submits/s)
    // must boost to 1500 MHz via busyPct / heavyBatchNs!
    State heavySt{};
    uint64_t activeNs = 0ULL;
    assert(selectAdaptiveFloorMhz(heavySt, cfg, t0, 10, activeNs, 0ULL) == 1050u);
    activeNs += 100000000ULL; // 100ms busy in 210ms = 47% (>= maxBusyPct 35%), only +3 submits (~14/s)
    assert(selectAdaptiveFloorMhz(heavySt, cfg, t0 + 210000000ULL, 13, activeNs, 0ULL) == 1500u);
    // Single heavy 10ms live batch boosts immediately even at low submit count:
    State liveSt{};
    assert(selectAdaptiveFloorMhz(liveSt, cfg, t0, 1, 0ULL, 0ULL) == 1050u);
    assert(selectAdaptiveFloorMhz(liveSt, cfg, t0 + 50000000ULL, 2, 0ULL, 10000000ULL) == 1500u);

    // K2: >1s idle gap with moderate accumulated submits since start must NOT false-trigger instantBurstSubmits!
    State gapSt{};
    assert(selectAdaptiveFloorMhz(gapSt, cfg, t0, 0, 0ULL, 0ULL) == 1050u);
    assert(selectAdaptiveFloorMhz(gapSt, cfg, t0 + 2500000000ULL, 80, 0ULL, 0ULL) == 600u);

    // K2: Monotonic floor normalization (minFloorMhz=1200 must never invert mid=1050)
    Config highMin{};
    highMin.minFloorMhz = 1200u;
    State minSt{};
    assert(selectAdaptiveFloorMhz(minSt, highMin, t0, 10) == 1200u);
    assert(selectAdaptiveFloorMhz(minSt, highMin, t0 + 210000000ULL, 10) == 1200u);
    assert(selectAdaptiveFloorMhz(minSt, highMin, t0 + 420000000ULL, 10) == 1200u);

    // MMIO encode checks
    assert(applyFloorToMmioVal(0u, 0u) == 0u);
    assert(applyFloorToMmioVal(0u, 600u) == ((600u * 3u / 50u) << 23));
    const uint32_t alreadyHigh = (90u << 23); // 1500 MHz
    assert(applyFloorToMmioVal(alreadyHigh, 1050u) == alreadyHigh);
    assert(clampMhz(-5) == 0u);
    assert(clampMhz(2000) == 1500u);
}

void testCcsRestoreCheck() {
    using namespace ASUSCcsRestoreCheck;
    assert(validMode(0x10001u, 1u));
    assert(!validMode(UINT32_MAX, 1u));
    assert(!validMode(0x10000u, 1u));

    uint32_t regVal = 0;
    int writes = 0;
    auto rd = [&]() { return regVal; };
    auto wr = [&](uint32_t v) { regVal = v; ++writes; };

    assert(check(0x1234000u, 0x1234000u, 0x1234000u, false, true, true, rd, wr) == Match);
    regVal = 0x1234000u;
    assert(check(0x1234000u, 0x1234000u, 0u, false, true, true, rd, wr) == Delayed);
    regVal = 0u; writes = 0;
    auto r = check(0x1234000u, 0x1234000u, 0u, false, true, true,
                   [&]() { return writes ? 0x1234000u : 0u; }, wr);
    assert(r == Repaired && writes == 1 && regVal == 0x1234000u);

    writes = 0;
    r = check(0x1234000u, 0x1234000u, 0u, false, true, true, [&]() { return 0u; }, wr);
    assert(r == StillZero && writes == 1);
    assert(check(0x1234000u, 0x1234000u, 0x999u, false, true, true, rd, wr) == Mismatch);
    assert(check(0x1234000u, 0x1234000u, 0u, true, true, true, rd, wr) == Unqualified);
    assert(check(0x1234000u, 0x1234000u, 0u, false, false, true, rd, wr) == Unqualified);
    assert(check(0x1234000u, 0x1234000u, 0u, false, true, false, rd, wr) == Unqualified);
}

struct FakeStamp {
    uint64_t time, flags, machine, accelerator, scheduler, schedulerVtable;
    uint32_t valid, count, displayMin, displayMax, submitted, returned, cached;
    uint32_t reserved;
};

struct FakeKernelMem {
    uint8_t machine[0x100]{};
    uint8_t scheduler[0x1000]{};
    uint8_t cs[0x2000]{};
    uint8_t desc[0x40]{};
    uint64_t channelArray[64]{};
    uint32_t peerChannelStamp[4]{};
    uint8_t chanRing[0x4100]{};
};

void testStrandedChannelDiag() {
    using namespace ASUSStrandedChannelDiag;
    FakeKernelMem mem{};
    const uint64_t vt = 0xffffff8000abcdefULL;
    const uint64_t schedPtr = reinterpret_cast<uint64_t>(mem.scheduler);
    const uint64_t machPtr = reinterpret_cast<uint64_t>(mem.machine);
    const uint64_t csPtr = reinterpret_cast<uint64_t>(mem.cs);
    const uint64_t descPtr = reinterpret_cast<uint64_t>(mem.desc);
    const uint64_t chanPtr = reinterpret_cast<uint64_t>(mem.chanRing);

    *reinterpret_cast<uint64_t *>(mem.machine + 0x28u) = reinterpret_cast<uint64_t>(mem.channelArray);
    mem.channelArray[32] = reinterpret_cast<uint64_t>(mem.peerChannelStamp);
    mem.peerChannelStamp[0] = 500u; // BCS 32 completed stamp 500

    mem.desc[0] = 1u; // CCS engine
    *reinterpret_cast<uint64_t *>(mem.scheduler + 0xca0u + 8u) = csPtr;
    *reinterpret_cast<uint64_t *>(mem.cs + 0x28u) = descPtr;
    *reinterpret_cast<uint32_t *>(mem.cs + 0x50u) = 0u;
    *reinterpret_cast<uint8_t *>(mem.cs + 0x1c3cu) = 0u;
    *reinterpret_cast<uint64_t *>(mem.cs + 0x3c0u) = (1ULL << 28); // ch 28 in waitQueue
    *reinterpret_cast<uint64_t *>(mem.cs + 0x240u) = 0ULL;
    *reinterpret_cast<uint64_t *>(mem.cs + 0x1400u + 28u * 0x20u + 0x8u) = 0x10000u | 32u; // wait on ch 32
    *reinterpret_cast<uint32_t *>(mem.cs + 0x1400u + 28u * 0x20u + 0xcu) = 499u; // needs 499 (satisfied!)
    *reinterpret_cast<uint64_t *>(mem.scheduler + 0xaa0u + 28u * 8u) = chanPtr;

    FakeStamp st{};
    st.time = 10000000000ULL;
    st.flags = (5ULL << 23);
    st.machine = machPtr;
    st.scheduler = schedPtr;
    st.schedulerVtable = vt;
    st.valid = 0xfu;
    st.count = 40u;
    st.submitted = 24574u;
    st.returned = 24573u;

    auto reader = [](uint64_t ptr, uint64_t off, auto &out) {
        std::memcpy(&out, reinterpret_cast<const void *>(ptr + off), sizeof(out));
        return true;
    };

    // WaitQueue with flag1c3c == 0 must NOT trigger notifyEngine (K9: schedDispatch early-returns when 0x1c3c == 0)
    auto obs = inspect(st, 28u, vt, reader);
    assert((obs.valid & 0xfu) == 0xfu && (obs.valid & 0x10u) == 0u);
    assert(obs.slotsEmpty == 1u);
    assert(obs.inWaitQueue == 1u);
    assert(obs.waitTarget == 32u);
    assert(obs.waitTargetReturned == 500u);
    assert(obs.waitSatisfied == 1u);

    State dstate{};
    uint32_t wakeCalls = 0, lastEng = 99u;
    recordAndMaybeWake(dstate, obs, schedPtr, [&](uint64_t, uint32_t) { ++wakeCalls; return true; });
    assert(wakeCalls == 0u && obs.wakeTriggered == 0u);

    // Enable 0x1c3c: now satisfied wait triggers wakeKind == 1
    *reinterpret_cast<uint8_t *>(mem.cs + 0x1c3cu) = 1u;
    obs = inspect(st, 28u, vt, reader);
    recordAndMaybeWake(dstate, obs, schedPtr, [&](uint64_t s, uint32_t e) {
        assert(s == schedPtr);
        lastEng = e;
        ++wakeCalls; return true;
    });
    assert(wakeCalls == 1u && lastEng == 1u && obs.wakeTriggered == 1u);
    assert(dstate.satisfiedWaitWakeCount == 1u);

    // Streamer paused (0x1c00 != 0) suppresses wake
    *reinterpret_cast<uint8_t *>(mem.cs + 0x1c00u) = 1u;
    st.time += 6000000000ULL;
    auto obsPaused = inspect(st, 28u, vt, reader);
    assert((obsPaused.valid & 0x10u) != 0u);
    recordAndMaybeWake(dstate, obsPaused, schedPtr, [&](uint64_t, uint32_t) { ++wakeCalls; return true; });
    assert(wakeCalls == 1u && obsPaused.wakeTriggered == 0u);
    *reinterpret_cast<uint8_t *>(mem.cs + 0x1c00u) = 0u;

    // Non-stamp wait entry (waitInfo bit 16 == 0) is immediately satisfied (K9)
    *reinterpret_cast<uint64_t *>(mem.cs + 0x1400u + 28u * 0x20u + 0x8u) = 0x5u;
    st.time += 6000000000ULL;
    auto obsNonStamp = inspect(st, 28u, vt, reader);
    assert((obsNonStamp.valid & 4u) != 0u && obsNonStamp.waitSatisfied == 1u);
    recordAndMaybeWake(dstate, obsNonStamp, schedPtr, [&](uint64_t, uint32_t) { ++wakeCalls; return true; });
    assert(wakeCalls == 2u && obsNonStamp.wakeTriggered == 1u);
    *reinterpret_cast<uint64_t *>(mem.cs + 0x1400u + 28u * 0x20u + 0x8u) = 0x10000u | 32u;

    // Rate limit suppresses duplicate call within 5s
    st.time += 2000000000ULL;
    auto obs2 = inspect(st, 28u, vt, reader);
    recordAndMaybeWake(dstate, obs2, schedPtr, [&](uint64_t, uint32_t) { ++wakeCalls; return true; });
    assert(wakeCalls == 2u && obs2.wakeTriggered == 0u);

    // After 5s, test workQueue stranding with flag1c3c!=0
    st.time += 6000000000ULL;
    *reinterpret_cast<uint64_t *>(mem.cs + 0x3c0u) = 0ULL;
    *reinterpret_cast<uint64_t *>(mem.cs + 0x240u) = (1ULL << 28);
    *reinterpret_cast<uint8_t *>(mem.cs + 0x1c3cu) = 1u;
    *reinterpret_cast<uint64_t *>(mem.chanRing + 0x4040u) = 5u;
    *reinterpret_cast<uint64_t *>(mem.chanRing + 0x4048u) = 7u;
    auto obs3 = inspect(st, 28u, vt, reader);
    recordAndMaybeWake(dstate, obs3, schedPtr, [&](uint64_t, uint32_t) { ++wakeCalls; return true; });
    assert(wakeCalls == 3u && obs3.wakeTriggered == 2u && dstate.unconsumedWorkWakeCount == 1u);

    // Stamp wraparound
    assert(stampSatisfied(2u, 0xfffffffeU));
    assert(!stampSatisfied(0xfffffffdU, 2u));
}

void testCsbSemWaitFixCcs40() {
    using namespace ASUSCsbSemWaitFix;
    // Build synthetic kernel structures matching offsets in ASUSCsbSemWaitFix.hpp
    std::vector<uint8_t> cs(0x2000, 0), acc(0x2000, 0), desc(0x40, 0), el0(0x40, 0);
    std::vector<uint8_t> ctx(0x200, 0), buf(0x100, 0), img(0x2000, 0);
    std::vector<uint8_t> channel(0x40, 0), ktask(0x400, 0), stampBuf(0x100, 0);
    std::vector<uint8_t> stampBase(0x100 * 64u, 0);

    auto writePtr = [](std::vector<uint8_t> &v, size_t off, const void *p) {
        uint64_t u = reinterpret_cast<uint64_t>(p);
        std::memcpy(&v[off], &u, sizeof(u));
    };

    desc[0] = 1u; // CCS0 engine
    writePtr(cs, 0x10u, acc.data());
    writePtr(cs, 0x28u, desc.data());
    *reinterpret_cast<uint32_t *>(&cs[0x50u]) = 0u;
    writePtr(cs, 0x30u, el0.data());
    writePtr(el0, 0x0u, ctx.data());
    *reinterpret_cast<uint32_t *>(&el0[0x08u]) = 0x200u; // el0Tail fixed at 0x200
    *reinterpret_cast<uint32_t *>(&ctx[0x7cu]) = 42u;
    writePtr(ctx, 0x98u, buf.data());
    writePtr(ctx, 0xb8u, channel.data());
    *reinterpret_cast<uint32_t *>(&channel[0x20u]) = 28u;
    writePtr(acc, 0x150u, ktask.data());
    writePtr(ktask, 0x288u, stampBuf.data());
    writePtr(stampBuf, 0x38u, stampBase.data());

    *reinterpret_cast<uint64_t *>(&buf[0x20u]) = 0x2000u;
    writePtr(buf, 0x38u, img.data());
    *reinterpret_cast<uint32_t *>(&img[0x1010u]) = 0x1a034u; // CCS HEAD reg
    *reinterpret_cast<uint32_t *>(&img[0x1018u]) = 0x1a030u; // CCS TAIL reg
    *reinterpret_cast<uint32_t *>(&img[0x1014u]) = 0x100u;   // stuck HEAD

    // Wait slot for ch 28 wants ch 32 stamp 10; ch 32 already at stamp 20 (alreadySignaled)
    *reinterpret_cast<uint32_t *>(&stampBase[(0x40u + 28u) * 64u]) = 10u;
    *reinterpret_cast<uint16_t *>(&stampBase[(0x40u + 28u) * 64u + 4u]) = 32u;
    *reinterpret_cast<uint32_t *>(&stampBase[32u * 64u]) = 20u;

    State state{};
    uint32_t e[2] = {0x03ff8018u, 0x00030000u}; // A2I without bit 7
    uint32_t patched[2] = {};
    auto isKptr = [](uint64_t p) { return p != 0u; };
    auto noDelay = [](uint32_t) {};

    // 1. Same wait identity is capped at kMaxConsecutiveAlreadySignaled (4)
    uint32_t sameWaitPatches = 0;
    for (uint32_t iter = 0; iter < 8u; ++iter) {
        auto act = inspectAndPatchActiveToIdle(cs.data(), e, patched, state, isKptr, noDelay);
        if (act == Action::PatchWaitOnSemaphore) ++sameWaitPatches;
    }
    assert(sameWaitPatches == kMaxConsecutiveAlreadySignaled);

    // 2. Even if queued image tail & waitStamp change each call, imgHead & el0Tail did not move:
    // CCS40 must cap aggregate retries at kMaxStagnantAlreadySignaled (12) and abort!
    state = State{};
    uint32_t patches = 0;
    for (uint32_t iter = 0; iter < 24u; ++iter) {
        *reinterpret_cast<uint32_t *>(&img[0x101cu]) = 0x200u + (iter * 0x40u);
        *reinterpret_cast<uint32_t *>(&stampBase[(0x40u + 28u) * 64u]) = 10u + (iter % 2u);
        auto act = inspectAndPatchActiveToIdle(cs.data(), e, patched, state, isKptr, noDelay);
        if (act == Action::PatchWaitOnSemaphore) ++patches;
    }
    assert(patches == kMaxStagnantAlreadySignaled);
    assert(state.stats.stagnantAbortCount > 0u);
}

void testWait39bPriSched() {
    using namespace ASUSRcsPriSched;
    void *el0 = nullptr;
    void *el1 = nullptr;
    uint64_t masks[kPriTiers] = {0ULL, (1ULL << 2) | (1ULL << 5), 0ULL, 0ULL};
    uint64_t *tierMasks[kPriTiers] = {&masks[0], &masks[1], &masks[2], &masks[3]};
    int32_t cursors[kPriTiers] = {0, 0, 0, 0};
    int32_t *tierCursors[kPriTiers] = {&cursors[0], &cursors[1], &cursors[2], &cursors[3]};
    int32_t credits[kPriTiers] = {4, 4, 4, 4};
    int32_t *tierCredits[kPriTiers] = {&credits[0], &credits[1], &credits[2], &credits[3]};
    int32_t maxCred0 = 16;

    std::vector<uint8_t> ch2(0x4100, 0), ch5(0x4100, 0);
    *reinterpret_cast<uint64_t *>(&ch2[kChanHeadOff]) = 0u;
    *reinterpret_cast<uint64_t *>(&ch2[kChanTailOff]) = 1u;
    *reinterpret_cast<uint64_t *>(&ch5[kChanHeadOff]) = 0u;
    *reinterpret_cast<uint64_t *>(&ch5[kChanTailOff]) = 1u;

    uint8_t *channels[64]{};
    channels[2] = ch2.data();
    channels[5] = ch5.data();

    uint64_t liveWait = 0ULL;
    uint32_t singleBlocks = 0, rcsBlocks = 0, el1Seen = 0;
    QueueSamples samples{};
    uint32_t calls = 0;
    bool ch5Visited = false;

    auto callOrig = [&]() -> uint64_t {
        ++calls;
        if (masks[1] & (1ULL << 2)) {
            // Simulate bit 2 failing to submit and bit 5 concurrently moving into waitMask
            liveWait |= (1ULL << 5);
            return 0ULL;
        }
        if (masks[1] & (1ULL << 5)) {
            ch5Visited = true;
        }
        return 0ULL;
    };

    evalRcsWorkQueuesSingleEl(
        &el0, &el1, tierMasks, tierCursors, tierCredits, &maxCred0,
        channels, 0ULL, 0u, nullptr, 16, callOrig,
        &singleBlocks, &rcsBlocks, &el1Seen, &samples, &liveWait);

    // Because liveWait was refreshed after bit 2 failed, bit 5 must NOT be retried!
    assert(calls == 1u);
    assert(!ch5Visited);
    assert(el1 == nullptr);

    // KP2 + K3: 1 active channel (bit 7) + 2 bound empty channels (bits 2, 5); cursor must stay on bit 7,
    // AND concurrent unbind of bit 5 (bindCount[5] 1->0 inside callOrig) must NOT resurrect bit 5 in masks[1].
    std::vector<uint8_t> ch7(0x4100, 0), ch2e(0x4100, 0), ch5e(0x4100, 0);
    *reinterpret_cast<uint64_t *>(&ch7[kChanHeadOff]) = 0u;
    *reinterpret_cast<uint64_t *>(&ch7[kChanTailOff]) = 1u;
    uint8_t *kp2Ch[64]{};
    kp2Ch[2] = ch2e.data();
    kp2Ch[5] = ch5e.data();
    kp2Ch[7] = ch7.data();
    uint64_t kp2Masks[kPriTiers] = {0ULL, (1ULL << 2) | (1ULL << 5) | (1ULL << 7), 0ULL, 0ULL};
    uint64_t *kp2MaskPtrs[kPriTiers] = {&kp2Masks[0], &kp2Masks[1], &kp2Masks[2], &kp2Masks[3]};
    int32_t kp2Cursors[kPriTiers] = {0, 7, 0, 0};
    int32_t *kp2CurPtrs[kPriTiers] = {&kp2Cursors[0], &kp2Cursors[1], &kp2Cursors[2], &kp2Cursors[3]};
    int32_t kp2Credits[kPriTiers] = {4, 4, 4, 4};
    int32_t *kp2CredPtrs[kPriTiers] = {&kp2Credits[0], &kp2Credits[1], &kp2Credits[2], &kp2Credits[3]};
    uint32_t bindCounts[kPriTiers][64]{};
    bindCounts[1][2] = 1u;
    bindCounts[1][5] = 1u;
    bindCounts[1][7] = 1u;
    const uint32_t *bindPtrs[kPriTiers] = {bindCounts[0], bindCounts[1], bindCounts[2], bindCounts[3]};
    uint32_t dummyItem = 0;
    QueueSamples kp2Obs{};
    auto kp2Orig = [&]() -> uint64_t {
        el0 = &dummyItem;
        // Simulate concurrent unbind of bit 5 and concurrent bind of bit 9 while masked
        bindCounts[1][5] = 0u;
        bindCounts[1][9] = 1u;
        __atomic_fetch_or(&kp2Masks[1], (1ULL << 9), __ATOMIC_ACQ_REL);
        return 0ULL;
    };
    evalRcsWorkQueuesSingleEl(
        &el0, &el1, kp2MaskPtrs, kp2CurPtrs, kp2CredPtrs, &maxCred0,
        kp2Ch, 0ULL, 0u, nullptr, 16, kp2Orig,
        &singleBlocks, &rcsBlocks, &el1Seen, &kp2Obs, nullptr, bindPtrs);
    assert(kp2Obs.emptyProbes == 0u);
    assert(kp2Cursors[1] == 7); // No non-empty peer, cursor stays on bit 7!
    assert((kp2Masks[1] & (1ULL << 5)) == 0ULL); // Unbound bit 5 NOT resurrected!
    assert((kp2Masks[1] & (1ULL << 9)) != 0ULL); // Concurrently bound bit 9 NOT lost!
}

void testFwGraceFlushActiveK7() {
    using namespace ASUSFwGracePolicy;
    State st{};
    const uint64_t t0 = 5000000000ULL;
    const uint64_t grace = 5000000ULL;

    // 1. Submitter A enters Wake and flushNow runs mid-wake before finishWake/endSubmit
    SubmitToken tok{};
    uint32_t needWake = 0;
    beginSubmit(st, kDomRender, t0, grace, &needWake, &tok);
    assert(needWake == kDomRender);
    const uint32_t gen0 = st.timerGen;
    assert(flushNow(st, t0 + 100000ULL) == 0u);
    assert(st.timerGen != gen0);
    assert(st.activeSubmitters == 1u && st.domActive[0] == 1u);

    // Pre-flush wake finishes: must NOT drop before gOrgPrepSubmit (extraDrop == 0), keeps heldDom!
    uint32_t extraDrop = 99u;
    finishWake(st, tok, needWake, t0 + 200000ULL, grace, &extraDrop);
    assert(extraDrop == 0u);
    assert((st.heldDom & kDomRender) != 0u);
    assert((st.flushPendingDom & kDomRender) != 0u);

    // Now endSubmit drops immediately and clears activeSubmitters
    uint32_t dropNow = 0;
    uint64_t armDl = 0;
    endSubmit(st, tok, t0 + 300000ULL, grace, &dropNow, &armDl);
    assert(dropNow == kDomRender && armDl == 0ULL);
    assert(st.heldDom == 0u && st.flushPendingDom == 0u && st.activeSubmitters == 0u && st.domActive[0] == 0u);

    // 2. Hit path: A holds domain (post-submit grace), flushNow fires while B is in-flight
    SubmitToken tokA{};
    beginSubmit(st, kDomBlitter, t0 + 1000000ULL, grace, &needWake, &tokA);
    finishWake(st, tokA, needWake, t0 + 1100000ULL, grace, &extraDrop);
    endSubmit(st, tokA, t0 + 1200000ULL, grace, &dropNow, &armDl);
    assert((st.heldDom & kDomBlitter) != 0u && armDl > 0ULL && st.timerArmed);

    SubmitToken tokB{};
    beginSubmit(st, kDomBlitter, t0 + 1500000ULL, grace, &needWake, &tokB);
    assert(needWake == 0u); // hit!
    // flushNow while B is in-flight must NOT drop Blitter out from under B
    assert(flushNow(st, t0 + 1600000ULL) == 0u);
    assert((st.heldDom & kDomBlitter) != 0u);
    endSubmit(st, tokB, t0 + 1700000ULL, grace, &dropNow, &armDl);
    assert(dropNow == kDomBlitter && armDl == 0ULL && st.heldDom == 0u);
}

void testCcsTimeoutObs() {
    using namespace ASUSCcsTimeoutObservation;
    struct Rec {
        uint32_t index;
        uint64_t result;
        uint32_t activeCalls;
        struct {
            uint64_t time, flags, machine, accelerator, scheduler, schedulerVtable;
            uint32_t valid, count, displayMin, displayMax, submitted, returned, cached;
        } before, after;
        struct {
            uint64_t scheduler;
            uint32_t valid;
            struct { uint64_t object; } first, second;
        } active;
    } r{};

    State s{};
    r.index = 28u;
    r.result = 0u;
    r.activeCalls = 1u;
    r.before.machine = r.after.machine = 0x1000u;
    r.before.scheduler = r.after.scheduler = r.active.scheduler = 0x2000u;
    r.before.valid = r.after.valid = 0xfu;
    r.before.submitted = r.after.submitted = 24574u;
    r.before.returned = r.after.returned = 24573u;
    r.active.valid = 1u;

    observe(s, r);
    assert((s.seen & (1u << 4)) != 0u);
    assert((s.empty & (1u << 4)) != 0u);
    assert((s.repeated & (1u << 4)) == 0u);

    observe(s, r);
    assert((s.repeated & (1u << 4)) != 0u);
}

} // namespace

int main() {
    testResetPendingReplayP01();
    testGtFreqPolicy();
    testCcsRestoreCheck();
    testStrandedChannelDiag();
    testCsbSemWaitFixCcs40();
    testWait39bPriSched();
    testCcsTimeoutObs();
    testFwGraceFlushActiveK7();
    std::printf("ALL v9bf3 offline tests PASSED (8 suites)\n");
    return 0;
}
