#ifndef ASUS_RESET_PENDING_REPLAY_HPP
#define ASUS_RESET_PENDING_REPLAY_HPP

#include <stdint.h>

// Guarded recovery for the proven native IGHardwareCommandStreamer5::processGPUReset
// early-return bug (0x3a3c8: if slots[currentBank][0] == NULL, returns without
// resubmitting an already-ELSP-submitted pending bank where 0x1c3c == 0).
// Never forges stamps, never mutates refcounts (ctx+0x62/0x60/0x64), never touches locks.
namespace ASUSResetPendingReplay {

enum class ResetClass : uint8_t {
    Unknown = 0,
    KickOnly = 1,
    ConfirmedReset = 2,
};

enum class ReadResult : uint8_t {
    Ok = 0,
    ReadFail = 1,
    CompletedEmpty = 2,
    InvalidBank = 3,
};

// Explicit 3-state reset classification from engine flags (engine+0xa4):
// Only a verified non-null engine pointer with readable flags and (flags & 0xc) == 0
// confirms a true engine reset; unreadable pointers/flags remain Unknown and must not
// trigger speculative replay.
static inline ResetClass classifyReset(bool ptrReadOk, uint64_t engPtr, bool flagsReadOk, uint32_t engFlags) {
    if (!ptrReadOk || engPtr == 0u || !flagsReadOk) {
        return ResetClass::Unknown;
    }
    return (engFlags & 0xcu) == 0u ? ResetClass::ConfirmedReset : ResetClass::KickOnly;
}

struct SharedDomainResetDecision {
    bool preSnapValid;
    bool sibLost;
    bool confirmedGdrst;
};

// For RCS/CCS shared-domain resets, require either ConfirmedReset or a valid
// pre-reset sibling HWS_PGA snapshot (neither 0 nor 0xFFFFFFFF) dropping to 0.
static inline SharedDomainResetDecision evaluateSharedDomainReset(ResetClass cls, uint32_t preSibHws,
                                                                  uint32_t postSibHws) {
    SharedDomainResetDecision d{};
    d.preSnapValid = (preSibHws != 0u && preSibHws != UINT32_MAX);
    d.sibLost = d.preSnapValid && (postSibHws == 0u);
    d.confirmedGdrst = (cls == ResetClass::ConfirmedReset) || d.sibLost;
    return d;
}

struct State {
    uint32_t currentBank;
    uint8_t  flag1c3c;
    uint64_t slots[4];
    uint64_t pendingWorkItem;
    uint64_t pendingCtx;
};

// IGHwCsWorkItem5, 32 bytes (38cf7..38d28). Track the entire value, not
// just its address. +10 is the reclaim endpoint (3be10, 3ca1b), +18 the
// stamp used by processGPUReset (3a42f), +1c contains replay flags (3a475).
struct CcsItem {
    uint64_t context;
    uint32_t tail, detail;
    uint64_t endpoint;
    uint32_t stamp, flags;
};
static_assert(sizeof(CcsItem) == 32, "IGHwCsWorkItem5 layout");

struct PreResetState {
    uint32_t currentBank;
    uint8_t  flag1c3c;
    bool     activeEl0Occupied;
    bool     activeEl1Occupied;
    bool     valid;
    uint64_t pendingWorkItem;
    uint64_t pendingCtx;
    uint64_t streamer;
    uint32_t pendingTail;
    uint64_t ccsProgress;
    CcsItem ccsItem;
};

static inline PreResetState capturePreReset(uint32_t bank, uint8_t flag, const uint64_t slots[4]) {
    PreResetState pre{};
    if (bank > 1 || !slots) return pre;
    pre.currentBank = bank;
    pre.flag1c3c = flag;
    pre.activeEl0Occupied = (slots[bank * 2] != 0);
    pre.activeEl1Occupied = (slots[bank * 2 + 1] != 0);
    pre.pendingWorkItem = slots[(1u - bank) * 2u];
    pre.valid = true;
    return pre;
}

static inline bool willNativeProcessGpuResetFlip(const PreResetState &pre) {
    // Disassembly proof (IGHardwareCommandStreamer5::processGPUReset @ 0x3a396):
    // When pre.activeEl0Occupied && pre.flag1c3c != 0, processGPUReset flips
    // currentBank -> 1 - pre.currentBank (0x3a511) and invokes submitExecList(0x80)
    // clearing flag1c3c -> 0 (0x3a87d). Post-reset state looks identical to an
    // unsubmitted pending bank even though EL0 was just reset-submitted!
    return pre.valid && pre.activeEl0Occupied && (pre.flag1c3c != 0);
}

static inline bool shouldAllowPostResetResubmit(const PreResetState &pre, uint32_t postBank) {
    // Only the native empty-current-bank early return permits manual replay.
    if (!pre.valid || !pre.pendingWorkItem || pre.flag1c3c != 0 ||
        pre.activeEl0Occupied || pre.activeEl1Occupied || postBank != pre.currentBank)
        return false;
    return true;
}

// Only for the optional extra CCS submission, never Apple's own replay.
// The CSB cursor itself resets to 7 in processGPUReset. Progress must not
// advance. Both snapshots must have a sole pending EL0 with readable data.
static inline bool sameCcsPending(const PreResetState &a, const PreResetState &b) {
    if (!shouldAllowPostResetResubmit(a, b.currentBank) ||
        !shouldAllowPostResetResubmit(b, b.currentBank) ||
        !a.streamer || a.streamer != b.streamer || a.pendingWorkItem != b.pendingWorkItem ||
        !a.pendingCtx || a.pendingCtx != b.pendingCtx || a.pendingTail != b.pendingTail ||
        a.ccsProgress != b.ccsProgress) return false;
    const auto &x = a.ccsItem;
    const auto &y = b.ccsItem;
    return x.context == a.pendingCtx && x.context == y.context &&
        x.tail == a.pendingTail && x.tail == y.tail && x.detail == y.detail &&
        x.endpoint == y.endpoint && x.stamp == y.stamp && x.flags == y.flags;
}

static inline bool shouldResubmit(const State &s) {
    if (s.currentBank > 1) return false;
    if (s.flag1c3c != 0) return false;
    uint32_t cur = s.currentBank;
    uint32_t pend = 1u - cur;
    if (s.slots[cur * 2] != 0) return false;       // native processGPUReset already handled active EL0
    if (s.slots[pend * 2] == 0) return false;      // genuinely idle, nothing in pending bank
    if (s.pendingWorkItem != s.slots[pend * 2]) return false;
    if (s.pendingCtx == 0) return false;
    return true;
}

// Double-read consistency gate: verifies that bank, pending flag, active/pending
// EL0 slots, and context pointer remained stable across two separate reads.
static inline bool shouldResubmitStable(const State &first, const State &second) {
    if (!shouldResubmit(first) || !shouldResubmit(second)) return false;
    if (first.currentBank != second.currentBank) return false;
    if (first.flag1c3c != second.flag1c3c) return false;
    const uint32_t pend = 1u - first.currentBank;
    if (first.slots[pend * 2] != second.slots[pend * 2]) return false;
    if (first.pendingWorkItem != second.pendingWorkItem) return false;
    if (first.pendingCtx != second.pendingCtx) return false;
    return true;
}

static inline bool isValidPageAddress(uint32_t addr) {
    return addr != 0u && addr != UINT32_MAX && (addr & 0xfffu) == 0u;
}

// Uniform HWS_PGA verification for both sibling engines (RCS=0 and CCS=1) before
// permitting optional manual pending-bank resubmission.
static inline bool isSiblingHwsQualified(uint32_t sib, bool ccsResultOk,
                                         uint32_t snapHws, uint32_t targetHws, uint32_t valueHws) {
    if (sib == 1u) {
        return ccsResultOk;
    }
    return isValidPageAddress(snapHws) && targetHws == snapHws && valueHws == snapHws;
}

static inline bool shouldResubmitGuarded(const PreResetState &pre, const State &first, const State &second) {
    if (!shouldResubmitStable(first, second)) return false;
    return shouldAllowPostResetResubmit(pre, first.currentBank) &&
        first.pendingWorkItem == pre.pendingWorkItem &&
        pre.pendingCtx != 0 && first.pendingCtx == pre.pendingCtx &&
        !first.slots[first.currentBank * 2u + 1u] && !second.slots[second.currentBank * 2u + 1u] &&
        first.slots[1] == second.slots[1] && first.slots[3] == second.slots[3];
}

} // namespace ASUSResetPendingReplay
#endif
