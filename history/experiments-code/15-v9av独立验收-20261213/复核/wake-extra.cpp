
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "ASUSBcsBatchTrace.hpp"
#include "ASUSWakeEpochTrace.hpp"
#include "ASUSWakeSourceTrace.hpp"

struct KernelPatcher {};
static uint64_t gAlias = 0xffffff8000000000ull;
static uint8_t gMachineBuf[0x800];
static uint8_t gAccelBuf[0x2000];
static uint8_t gSchedBuf[0x1000];
static uint64_t gRetArr[64];
static uint32_t gRetVals[64];

static uint64_t mappedCopy(uint64_t kaddr, uint64_t dst, uint64_t len) {
    uint64_t off = kaddr - gAlias;
    const uint8_t *src = nullptr;
    if (off < 0x800) src = gMachineBuf + off;
    else if (off >= 0x1000 && off < 0x3000) src = gAccelBuf + (off - 0x1000);
    else if (off >= 0x4000 && off < 0x5000) src = gSchedBuf + (off - 0x4000);
    else if (off >= 0x6000 && off < 0x6200) src = reinterpret_cast<const uint8_t *>(gRetArr) + (off - 0x6000);
    else if (off >= 0x7000 && off < 0x7100) src = reinterpret_cast<const uint8_t *>(gRetVals) + (off - 0x7000);
    else return 0;
    std::memcpy(reinterpret_cast<void *>(dst), src, len);
    return len;
}
static void *gAsusBcsNofaultCopy = reinterpret_cast<void *>(&mappedCopy);
static uint64_t gSimNs = 1000000000ull;
static uint64_t mach_absolute_time() { return gSimNs; }
static void absolutetime_to_nanoseconds(uint64_t t, uint64_t *out) { *out = t; }
static uint64_t gThread = 0x1111;
static void *current_thread() { return reinterpret_cast<void *>(gThread); }
using mach_vm_address_t = uint64_t;
#include "ASUSUiTimeoutDiag.hpp"

static char scenario;
static unsigned gNativeTimeoutCalls = 0;
static void *fakeNativeTimeout(void *, int32_t) {
    ++gNativeTimeoutCalls;
    if(scenario=='B') ASUSWakeEpochTrace::onBcsCsbObserve(12,0x234u,1u,gSimNs+2000000000ull);
    if(scenario=='C') ASUSWakeEpochTrace::onWakeStart(1,2,gSimNs+2000000000ull);

    gSimNs += 3000000000ull; // +3s native timeout wait
    return reinterpret_cast<void *>(0xbeef);
}

int main(int argc, char **argv) {
    scenario=argv[1][0];
    static_assert(sizeof(ASUSWakeEpochTrace::EpochRecord) == 176, "v2 ABI");
    std::memset(gMachineBuf, 0, sizeof(gMachineBuf));
    std::memset(gAccelBuf, 0, sizeof(gAccelBuf));
    std::memset(gSchedBuf, 0, sizeof(gSchedBuf));
    std::memset(gRetArr, 0, sizeof(gRetArr));
    std::memset(gRetVals, 0, sizeof(gRetVals));

    // Setup machine with RCS idx=1 pending (18582 vs 18562) AND BCS idx=32 pending (19906 vs 19905)
    *reinterpret_cast<uint64_t *>(gMachineBuf + 0x10) = gAlias + 0x1000;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x30) = 64;
    *reinterpret_cast<uint64_t *>(gMachineBuf + 0x28) = gAlias + 0x6000;
    *reinterpret_cast<uint64_t *>(gAccelBuf + 0x1250) = gAlias + 0x4000;
    for (uint32_t ch = 0; ch < 64; ch++) {
        gRetArr[ch] = gAlias + 0x7000 + ch * 4;
    }
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + 1 * 24) = 18582;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + 1 * 24) = 18562;
    gRetVals[1] = 18562;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + 32 * 24) = 19906;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + 32 * 24) = 19905;
    gRetVals[32] = 19905;

    // Seed wake epoch + CSB events + BCS recent batches
    ASUSWakeEpochTrace::state = {};
    ASUSWakeSourceTrace::published = true;
    ASUSWakeSourceTrace::buffer.frozen = 0;
    ASUSWakeSourceTrace::bcsRecentPublished = true;
    ASUSWakeSourceTrace::bcsRecent.frozen = 0;
    ASUSWakeSourceTrace::bcsRecentBatches = {};
    {
        ASUSBcsBatchTrace::Record r{};
        r.index = 32; r.stamp = 19906; r.status = ASUSBcsBatchTrace::Complete;
        assert(ASUSWakeSourceTrace::bcsRecentBatches.beginWrite());
        ASUSWakeSourceTrace::bcsRecentBatches.append(r);
        ASUSWakeSourceTrace::bcsRecentBatches.endWrite();
    }

    uint32_t ep = ASUSWakeEpochTrace::onWakeStart(1, 2, 1000000000ull);
    assert(ep == 1);
    ASUSWakeEpochTrace::onWakeEnd(ep, 1, 2, 0, 1356000000ull);
    // Test plane hold decision: armed clears prior skip
    ASUSWakeEpochTrace::onPlaneHoldDecision(false, ASUSWakeEpochTrace::SkipProgMismatch);
    assert(ASUSWakeEpochTrace::state.lastPlaneHoldArmed == 0 && ASUSWakeEpochTrace::state.lastPlaneHoldSkipReason == ASUSWakeEpochTrace::SkipProgMismatch);
    ASUSWakeEpochTrace::onPlaneHoldDecision(true, 0u);
    assert(ASUSWakeEpochTrace::state.lastPlaneHoldArmed == 1 && ASUSWakeEpochTrace::state.lastPlaneHoldSkipReason == 0);

    // First CSB event after wake (idx=4, lo=0x18, tipo=1) MUST be latched permanently in firstBcsCsb*
    ASUSWakeEpochTrace::onBcsCsbObserve(4, 0x00000018u, 1u, 1362000000ull);
    // 50 later CSBs ending with the fault-instant semaphore wait CSB (idx=9, lo=0x03ff801c, tipo=0x888)
    for (uint32_t k = 0; k < 50; k++) {
        ASUSWakeEpochTrace::onBcsCsbObserve(4 + (k % 6), 0x100u + k, 1u, 1400000000ull + k * 1000000ull);
    }
    ASUSWakeEpochTrace::onBcsCsbObserve(9, 0x03ff801cu, 0x888u, 1785000000ull);

    ASUSUiTimeoutDiag::originalTimeout = reinterpret_cast<uint64_t>(&fakeNativeTimeout);
    ASUSUiTimeoutDiag::ready = true;
    ASUSUiTimeoutDiag::owner = 0;
    gSimNs = 6550000000ull;


    int idx=1;
    if (scenario=='D' || scenario=='E') {
       *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + 33 * 24)=194;
       *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + 33 * 24)=193;
       gRetVals[33]=193;
    }
    if (scenario=='E') {idx=32; gRetVals[32]=19906; ASUSUiTimeoutDiag::owner=0x7777;}
    if (scenario=='F') ASUSWakeEpochTrace::onWakeStart(1,2,gSimNs-1000000000ull);
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias),idx);
    auto &s=ASUSWakeEpochTrace::state;
    if (scenario=='G') {
       ASUSWakeEpochTrace::onBcsCsbObserve(11,0x123,1,gSimNs+10);
       gSimNs+=100;
       ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias),2);
    }
    printf("case=%c native_calls=%u frozen=%u frozen_idx=%u timeout_count=%u\n",scenario,gNativeTimeoutCalls, ASUSWakeSourceTrace::bcsRecent.frozen, ASUSWakeSourceTrace::bcsRecent.faultIndex,s.wakeTimeoutCount);
    for(unsigned i=0;i<s.currentEpoch;i++){
      const auto &r=s.records[i];
      printf("epoch=%d start=%llu timeout=%llu idx=%d pending=%d first=%u fault=%u fault_ns=%llu\n",i+1,(unsigned long long)r.wakeStartNs,(unsigned long long)r.timeoutNs,(int)r.timeoutIdx,(int)r.pendingBcsIdx,r.firstBcsCsbIdx,r.faultBcsCsbIdx,(unsigned long long)r.faultBcsCsbNs);
    }
    return 0;
}
