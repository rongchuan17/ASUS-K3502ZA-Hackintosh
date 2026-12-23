#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSGtFreqPolicy.hpp"
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSCcsTimeoutObservation.hpp"
#include "ASUSCsbSemWaitFix.hpp"
#include "ASUSRcsPriSched.hpp"
#include "ASUSFwGracePolicy.hpp"

namespace {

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

} int main(){ testWait39bPriSched(); puts("Wait39b PASS"); }
