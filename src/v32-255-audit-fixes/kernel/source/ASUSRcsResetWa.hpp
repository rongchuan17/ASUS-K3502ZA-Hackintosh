#ifndef ASUS_RCS_RESET_WA_HPP
#define ASUS_RCS_RESET_WA_HPP

#include <stdint.h>

// Signature 801 detection, pre-reset CS halt (Linux i915 Wa_22011802037 for Gen12),
// post-reset resubmission vs genuine hardware first-CB CSB completion tracking,
// and standalone IORegistry diagnostic snapshot (asus-rcs-801-diag-v4).
namespace ASUSRcsResetWa {

static constexpr uint32_t kMagicR801 = 0x31303852u; // 'R801'
static constexpr uint32_t kVersion = 4u;

enum class MatchKind : uint32_t {
    None = 0u,
    BlockedResetOnly = 1u,
    FullSignature801 = 2u,
    FullSignature801AndBlocked = 3u,
};

struct Diag801Record {
    uint32_t magic;
    uint32_t version;
    uint32_t count;
    uint32_t full801Count;
    uint32_t blockedOnlyCount;
    uint32_t wa22011802037Applied;
    uint32_t wa22011802037IdleOk;
    uint32_t genericResetSucceededCount;
    uint32_t genericResetFailedCount;
    uint32_t postResetWorkResubmittedCount;
    uint32_t sig801ResetSucceededCount;
    uint32_t sig801ResetFailedCount;
    uint32_t sig801PostResetWorkResubmittedCount;
    uint32_t lastMatchKind;
    uint32_t lastSystemSignature;
    uint32_t lastRecoveryResult; // 0=pending/none, 1=succeeded, 2=failed, 3=non_gdrst
    uint32_t lastOutcomeWas801;
    uint32_t lastPostResetResubmitted;
    uint32_t ringHead;
    uint32_t ringTail;
    uint32_t ipehr;
    uint32_t instdone1;
    uint32_t csflfsm;
    uint32_t csflflag;
    uint32_t reg2184;
    uint32_t reg22a4;
    uint32_t resetCtlBefore;
    uint32_t resetCtlAfter;
    uint32_t miModeBefore;
    uint32_t miModeAfter;
    uint32_t ringModeBefore;
    uint32_t fwAckRender;
    uint64_t timeNs;
    uint32_t genericPostCbCompletedCount;
    uint32_t sig801PostCbCompletedCount;
    uint32_t postResetAwaitKind; // 0=none, 1=generic_rcs_awaiting, 2=801_awaiting
    uint32_t lastPostCbCompleted;
    uint64_t lastResetDoneNs;
    uint64_t lastPostCbLatencyUs;
};

static_assert(sizeof(Diag801Record) == 168, "Diag801Record ABI");

static inline MatchKind classifySignature801State(
    uint32_t head,
    uint32_t tail,
    uint32_t ipehr,
    uint32_t instdone1,
    uint32_t csflfsm,
    uint32_t resetCtl) {
    (void)instdone1;
    const bool emptyRing = (head & 0x001ffffcu) == (tail & 0x001ffffcu);
    const bool match801Regs = (ipehr == 0x03800000u) && (csflfsm == 0x00000010u);
    const bool full801 = emptyRing && match801Regs;
    const bool blockedReset = (resetCtl == 0x00000001u);
    if (full801 && blockedReset) return MatchKind::FullSignature801AndBlocked;
    if (full801) return MatchKind::FullSignature801;
    if (blockedReset) return MatchKind::BlockedResetOnly;
    return MatchKind::None;
}

static inline bool isSignature801State(
    uint32_t head,
    uint32_t tail,
    uint32_t ipehr,
    uint32_t instdone1,
    uint32_t csflfsm,
    uint32_t resetCtl) {
    const MatchKind kind = classifySignature801State(head, tail, ipehr, instdone1, csflfsm, resetCtl);
    return (kind == MatchKind::FullSignature801) || (kind == MatchKind::FullSignature801AndBlocked);
}

template <typename ReadFn, typename WriteFn, typename DelayFn>
static inline void applyWa22011802037PreResetHalt(
    ReadFn rd,
    WriteFn wr,
    DelayFn delayUs,
    uint32_t *outMiModeAfter,
    bool *outIdleOk) {
    wr(0x209cu, (0x0100u << 16) | 0x0100u); // RING_MI_MODE: STOP_RING
    wr(0x229cu, (0x0400u << 16) | 0x0400u); // RING_MODE_GEN7: GEN12_GFX_PREFETCH_DISABLE

    uint32_t mi = rd(0x209cu);
    bool idle = (mi != 0xffffffffu) && ((mi & 0x0200u) != 0u);
    for (uint32_t us = 0; !idle && us < 1000u; us += 10u) {
        delayUs(10u);
        mi = rd(0x209cu);
        idle = (mi != 0xffffffffu) && ((mi & 0x0200u) != 0u);
    }
    if (outMiModeAfter) *outMiModeAfter = mi;
    if (outIdleOk) *outIdleOk = idle;
}

template <typename ReadFn, typename WriteFn, typename DelayFn>
static inline bool inspectAndPrepareReset(
    ReadFn rd,
    WriteFn wr,
    DelayFn delayUs,
    uint64_t nowNs,
    bool allowPreResetHalt,
    Diag801Record &rec,
    bool *outIs801,
    bool *outAppliedWa,
    bool *outIdleOk = nullptr,
    MatchKind *outKind = nullptr) {
    const uint32_t head = rd(0x2034u);
    const uint32_t tail = rd(0x2030u);
    const uint32_t ipehr = rd(0x2068u);
    const uint32_t instdone1 = rd(0x206cu);
    const uint32_t csflfsm = rd(0x2200u);
    const uint32_t csflflag = rd(0x2204u);
    const uint32_t r2184 = rd(0x2184u);
    const uint32_t r22a4 = rd(0x22a4u);
    const uint32_t rstBefore = rd(0x20d0u);
    const uint32_t miBefore = rd(0x209cu);
    const uint32_t rmBefore = rd(0x229cu);
    const uint32_t fwAck = rd(0x0d84u);

    const MatchKind kind = classifySignature801State(head, tail, ipehr, instdone1, csflfsm, rstBefore);
    const bool full801 = (kind == MatchKind::FullSignature801) || (kind == MatchKind::FullSignature801AndBlocked);
    const bool blockedOnly = (kind == MatchKind::BlockedResetOnly);

    uint32_t miAfter = miBefore;
    uint32_t rstAfter = rstBefore;
    bool idleOk = (miBefore != 0xffffffffu) && ((miBefore & 0x0200u) != 0u);

    const bool needHalt = allowPreResetHalt && (miBefore != 0xffffffffu) && (full801 || blockedOnly || !idleOk);
    if (needHalt) {
        applyWa22011802037PreResetHalt(rd, wr, delayUs, &miAfter, &idleOk);
        rstAfter = rd(0x20d0u);
    }

    rec.magic = kMagicR801;
    rec.version = kVersion;
    rec.count += 1u;
    if (full801) rec.full801Count += 1u;
    if (blockedOnly) rec.blockedOnlyCount += 1u;
    rec.wa22011802037Applied += needHalt ? 1u : 0u;
    rec.wa22011802037IdleOk += (needHalt && idleOk) ? 1u : 0u;
    rec.lastMatchKind = static_cast<uint32_t>(kind);
    rec.lastSystemSignature = full801 ? 801u : 0u;
    rec.lastRecoveryResult = 0u;
    rec.lastOutcomeWas801 = full801 ? 1u : 0u;
    rec.lastPostResetResubmitted = 0u;
    rec.ringHead = head;
    rec.ringTail = tail;
    rec.ipehr = ipehr;
    rec.instdone1 = instdone1;
    rec.csflfsm = csflfsm;
    rec.csflflag = csflflag;
    rec.reg2184 = r2184;
    rec.reg22a4 = r22a4;
    rec.resetCtlBefore = rstBefore;
    rec.resetCtlAfter = rstAfter;
    rec.miModeBefore = miBefore;
    rec.miModeAfter = miAfter;
    rec.ringModeBefore = rmBefore;
    rec.fwAckRender = fwAck;
    rec.timeNs = nowNs;

    if (outIs801) *outIs801 = full801;
    if (outAppliedWa) *outAppliedWa = needHalt;
    if (outIdleOk) *outIdleOk = needHalt && idleOk;
    if (outKind) *outKind = kind;
    return full801;
}

static inline void recordResetOutcome(
    Diag801Record &rec,
    bool matched801,
    bool origRet,
    bool gdrst,
    bool sibNeededRestore,
    bool postResetResubmitted = false) {
    rec.lastOutcomeWas801 = matched801 ? 1u : 0u;
    rec.lastPostResetResubmitted = postResetResubmitted ? 1u : 0u;
    if (origRet && gdrst) {
        rec.genericResetSucceededCount += 1u;
        if (postResetResubmitted) rec.postResetWorkResubmittedCount += 1u;
        if (matched801) {
            rec.sig801ResetSucceededCount += 1u;
            if (postResetResubmitted) rec.sig801PostResetWorkResubmittedCount += 1u;
        }
        rec.lastRecoveryResult = 1u;
    } else if (!gdrst && !sibNeededRestore && origRet) {
        rec.lastRecoveryResult = 3u;
    } else {
        rec.genericResetFailedCount += 1u;
        if (matched801) {
            rec.sig801ResetFailedCount += 1u;
        }
        rec.lastRecoveryResult = 2u;
    }
}

static inline void armPostResetAwait(Diag801Record &rec, bool matched801, uint64_t resetDoneNs) {
    rec.postResetAwaitKind = matched801 ? 2u : 1u;
    rec.lastPostCbCompleted = 0u;
    rec.lastResetDoneNs = resetDoneNs;
    rec.lastPostCbLatencyUs = 0ull;
}

static inline bool recordPostResetRcsCbComplete(Diag801Record &rec, uint64_t completedNs) {
    const uint32_t kind = rec.postResetAwaitKind;
    if (kind == 0u) return false;
    rec.genericPostCbCompletedCount += 1u;
    if (kind == 2u) {
        rec.sig801PostCbCompletedCount += 1u;
    }
    rec.lastPostCbLatencyUs = (completedNs > rec.lastResetDoneNs)
        ? ((completedNs - rec.lastResetDoneNs) / 1000ull)
        : 0ull;
    rec.lastPostCbCompleted = 1u;
    rec.postResetAwaitKind = 0u;
    return true;
}

} // namespace ASUSRcsResetWa

#endif
