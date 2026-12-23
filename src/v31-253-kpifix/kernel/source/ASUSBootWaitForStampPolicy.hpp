#pragma once

#include <stdint.h>

namespace ASUSBootWaitForStampPolicy {

// Intel Gen12 (TGL / ADL-P) RCS0 ring buffer register masks.
// RING_CTL  (0x0203C): bits [20:12] = ring size ((pages-1)<<12, e.g. 0x7000 for 32 KB);
//                      bit 0 = legacy ring-buffer valid bit (0 in Gen12 ExecList mode).
// RING_HEAD (0x02034): bits [20:2] = DWord-aligned head offset; bits [31:21] = wrap count.
// RING_TAIL (0x02030): bits [20:3] = QWord-aligned tail offset.
constexpr uint32_t RingCtlValidBit = 0x00000001U;
constexpr uint32_t RingCtlLengthMask = 0x001FF000U;
constexpr uint32_t RingCtlConfiguredMask = RingCtlLengthMask | RingCtlValidBit;
constexpr uint32_t RingHeadAddrMask = 0x001FFFFCU;
constexpr uint32_t RingTailAddrMask = 0x001FFFF8U;

// Independent Render ForceWake requester bit 6 on FORCEWAKE_RENDER_GEN9 (0x0A278)
// and FORCEWAKE_ACK_RENDER_GEN9 (0x0D84). Leaves bit 0 (Apple / V29) and bit 5
// (xe-rowchk) completely untouched.
constexpr uint32_t ForceWakeRenderReqBit = 1U << 6;
constexpr uint32_t ForceWakeRenderMaskBit = 1U << 22;
constexpr uint32_t ForceWakeRenderAcquireVal = ForceWakeRenderMaskBit | ForceWakeRenderReqBit;
constexpr uint32_t ForceWakeRenderReleaseVal = ForceWakeRenderMaskBit;
constexpr uint32_t ForceWakeAckMaxPolls = 50U;   // 50 * 100us = 5ms max wait
constexpr uint32_t ForceWakeAckPollUs = 100U;

constexpr uint32_t MaxPollMs = 50U;
constexpr uint32_t PollStepMs = 1U;
constexpr uint32_t RequiredIdleSamples = 2U;
constexpr uint32_t MaxFastCompletions = 8U;

struct RingSnapshot {
    uint32_t ctl;
    uint32_t head;
    uint32_t tail;
};

constexpr bool isMmioReadable(uint32_t val) {
    return val != UINT32_MAX;
}

constexpr bool forceWakeAcked(uint32_t ackReg) {
    return isMmioReadable(ackReg) && (ackReg & ForceWakeRenderReqBit) != 0U;
}

constexpr bool ringIdle(const RingSnapshot &s) {
    if (!isMmioReadable(s.ctl) || !isMmioReadable(s.head) || !isMmioReadable(s.tail))
        return false;
    if ((s.ctl & RingCtlConfiguredMask) == 0U)
        return false;
    const uint32_t headOff = s.head & RingHeadAddrMask;
    const uint32_t tailOff = s.tail & RingTailAddrMask;
    if (headOff != tailOff)
        return false;
    // On Gen12 ExecList mode (RING_CTL bit 0 == 0, length != 0, e.g. 0x7000),
    // require non-zero ring execution progress (head == tail != 0) so an unstarted
    // 0/0 ring never false-matches. Legacy ring mode (bit 0 == 1) also passes.
    return (s.ctl & RingCtlValidBit) != 0U || headOff != 0U;
}

constexpr bool shouldAttemptFastPath(
    bool gfxStartDone,
    bool isRealTgl,
    bool mmioValid,
    bool disabledByBootArg,
    uint32_t completedCount,
    int32_t channel = 0,
    uint32_t stamp = 1U
) {
    return !gfxStartDone && !isRealTgl && mmioValid && !disabledByBootArg &&
           completedCount < MaxFastCompletions &&
           channel >= 0 && stamp > 0U;
}

constexpr bool canCompleteFastPath(
    uint32_t fwAck,
    bool ringIsIdle,
    bool gfxStartDone,
    int32_t channel,
    uint32_t stamp
) {
    return !gfxStartDone && ringIsIdle && forceWakeAcked(fwAck) &&
           channel >= 0 && stamp > 0U;
}

// Known IOKit timeout value (kIOReturnTimeout = iokit_common_err(0x2d6) = 0xe00002d6).
constexpr int32_t kKnownIOReturnTimeout = static_cast<int32_t>(0xe00002d6U);

constexpr bool shouldCompensateBootTimeout(
    bool gfxStartDone,
    int32_t nativeRet,
    bool hardwareConfirmedProgressOrIdle,
    int32_t channel,
    uint32_t stamp
) {
    return !gfxStartDone && nativeRet == kKnownIOReturnTimeout &&
           hardwareConfirmedProgressOrIdle && channel >= 0 && stamp > 0U;
}

template <typename Writer, typename AckReader, typename DelayUs>
inline uint32_t acquireRenderForceWake(Writer &&writeReq, AckReader &&readAck, DelayUs &&delayUs) {
    writeReq(ForceWakeRenderAcquireVal);
    uint32_t ack = readAck();
    for (uint32_t i = 0; i < ForceWakeAckMaxPolls && !forceWakeAcked(ack); ++i) {
        delayUs(ForceWakeAckPollUs);
        ack = readAck();
    }
    return ack;
}

template <typename Writer>
inline void releaseRenderForceWake(Writer &&writeReq) {
    writeReq(ForceWakeRenderReleaseVal);
}

template <typename Reader, typename Sleeper>
inline bool pollUntilRingIdle(
    Reader &&readSnapshot,
    Sleeper &&sleepMs,
    RingSnapshot *lastOut,
    uint32_t *elapsedMsOut
) {
    uint32_t elapsed = 0U;
    uint32_t idleStreak = 0U;
    RingSnapshot last {0U, 0U, 0U};

    for (;;) {
        last = readSnapshot();
        if (ringIdle(last)) {
            ++idleStreak;
            if (idleStreak >= RequiredIdleSamples) {
                if (lastOut) *lastOut = last;
                if (elapsedMsOut) *elapsedMsOut = elapsed;
                return true;
            }
        } else {
            idleStreak = 0U;
        }

        if (elapsed >= MaxPollMs) {
            if (lastOut) *lastOut = last;
            if (elapsedMsOut) *elapsedMsOut = elapsed;
            return false;
        }

        sleepMs(PollStepMs);
        elapsed += PollStepMs;
    }
}

}  // namespace ASUSBootWaitForStampPolicy
