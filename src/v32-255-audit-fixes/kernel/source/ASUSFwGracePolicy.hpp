#ifndef ASUS_FW_GRACE_POLICY_HPP
#define ASUS_FW_GRACE_POLICY_HPP

#include <stdint.h>

// ForceWake ctx=3 bounded per-domain grace-period hysteresis for xePrepSubmit (v9bf2).
// Eliminates cross-domain hold extension, clamps expired arm deadlines, keeps in-flight
// submitters protected across flushNow() until endSubmit(), and prevents stale timer rearm.
namespace ASUSFwGracePolicy {

static constexpr uint32_t kDomRender  = 1u << 0; // 0x01 (domain 0)
static constexpr uint32_t kDomMedia   = 1u << 1; // 0x02 (domain 1)
static constexpr uint32_t kDomBlitter = 1u << 2; // 0x04 (domain 2)
static constexpr uint64_t kMinTimerRearmNs = 2000000ULL; // 2 ms

struct SubmitToken {
    uint32_t reqDom = 0;
    uint32_t epoch = 0;
    uint32_t acquiredRefDom = 0;
    bool refDomExplicit = false;
};

struct State {
    uint32_t heldDom = 0;
    uint32_t confirmedDom = 0;
    uint32_t flushPendingDom = 0;
    uint32_t activeSubmitters = 0;
    uint32_t domActive[3] = {0, 0, 0};
    uint64_t deadlineNs = 0;
    uint64_t domDeadlineNs[3] = {0, 0, 0};
    uint64_t domHoldStartNs[3] = {0, 0, 0};
    uint64_t domHoldTotalNs[3] = {0, 0, 0};
    bool timerArmed = false;
    uint32_t timerGen = 0;
    uint32_t flushEpoch = 0;
    uint32_t inFlightBeforeFlush = 0;
    uint32_t inFlightDomRefsBeforeFlush = 0;
    uint32_t staleWakeDrops = 0;
    uint32_t unconfirmedWakes = 0;
    uint32_t unconfirmedRechecks = 0;
    uint32_t expiredArmClamps = 0;
    uint32_t hits = 0;
    uint32_t misses = 0;
    uint32_t releases = 0;
    uint32_t flushes = 0;
    uint32_t bcsRenderIsolated = 0;
};

static inline uint32_t selectSubmitDomains(
    uint8_t eng,
    bool isolateCrossEngine,
    bool includeRenderForBcs,
    uint32_t *outIsolatedCounter = nullptr) {
    if (eng == 3u || eng == 4u || eng == 5u) {
        return kDomRender | kDomMedia | kDomBlitter; // 0b111
    }
    if (!isolateCrossEngine) {
        return kDomRender | kDomBlitter; // legacy 0b101
    }
    if (eng == 2u) {
        if (includeRenderForBcs) {
            return kDomRender | kDomBlitter;
        }
        if (outIsolatedCounter) __atomic_fetch_add(outIsolatedCounter, 1u, __ATOMIC_RELAXED);
        return kDomBlitter; // 0b100
    }
    if (eng == 0u) {
        return kDomRender; // 0b001
    }
    if (eng == 1u) {
        // Gen12 CCS0 MMIO (0x1a000..0x23fff) lives in FORCEWAKE_GT (kDomBlitter).
        return kDomRender | kDomBlitter; // 0b101
    }
    return kDomRender | kDomBlitter;
}

static inline uint64_t earliestHeldDeadlineLocked(const State &st) {
    uint64_t best = 0;
    const uint32_t timedDom = st.heldDom & st.confirmedDom & ~st.flushPendingDom;
    for (int d = 0; d < 3; ++d) {
        if (timedDom & (1u << d)) {
            if (best == 0 || st.domDeadlineNs[d] < best) {
                best = st.domDeadlineNs[d];
            }
        }
    }
    return best;
}

static inline uint64_t oldestHeldAgeNs(const State &st, uint64_t nowNs) {
    uint64_t oldest = 0;
    for (int d = 0; d < 3; ++d) {
        if (st.heldDom & (1u << d)) {
            if (nowNs >= st.domHoldStartNs[d]) {
                const uint64_t age = nowNs - st.domHoldStartNs[d];
                if (age > oldest) oldest = age;
            }
        }
    }
    return oldest;
}

static inline uint32_t beginSubmit(
    State &st,
    uint32_t reqDom,
    uint64_t nowNs,
    uint64_t graceNs,
    uint32_t *outNeedWakeDom,
    SubmitToken *outToken = nullptr,
    uint32_t *outRecheckDom = nullptr) {
    st.activeSubmitters++;
    const uint64_t nextDeadline = nowNs + graceNs;
    const uint32_t acquireDom = reqDom & ~st.heldDom;
    const uint32_t recheckDom = reqDom & st.heldDom & ~st.confirmedDom;
    const uint32_t missing = reqDom & ~st.confirmedDom;
    for (int d = 0; d < 3; ++d) {
        const uint32_t bit = (1u << d);
        if (reqDom & bit) {
            st.domActive[d]++;
            // Only extend deadline and clear flushPending for ACK-confirmed domains.
            if (st.confirmedDom & bit) {
                st.flushPendingDom &= ~bit;
                if (graceNs > 0ULL && nextDeadline > st.domDeadlineNs[d]) {
                    st.domDeadlineNs[d] = nextDeadline;
                }
            }
        }
    }
    if ((reqDom & st.confirmedDom) != 0u && graceNs > 0ULL && nextDeadline > st.deadlineNs) {
        st.deadlineNs = nextDeadline;
    }

    if (missing == 0u) {
        st.hits++;
    } else {
        st.misses++;
        if (recheckDom != 0u) st.unconfirmedRechecks++;
    }
    if (outNeedWakeDom) *outNeedWakeDom = acquireDom;
    if (outRecheckDom) *outRecheckDom = recheckDom;
    if (outToken) {
        outToken->reqDom = reqDom;
        outToken->epoch = st.flushEpoch;
        outToken->acquiredRefDom = acquireDom;
        outToken->refDomExplicit = true;
    }
    return missing;
}

static inline void finishWake(
    State &st,
    const SubmitToken &tok,
    uint32_t wokeDom,
    uint64_t nowNs,
    uint64_t graceNs,
    uint32_t *outExtraDropDom,
    uint32_t ackedDom = UINT32_MAX) {
    const uint32_t refDom = tok.refDomExplicit ? tok.acquiredRefDom : wokeDom;
    const uint32_t extraDrop = refDom & st.heldDom;
    const uint32_t newlyHeld = refDom & ~st.heldDom;
    const uint32_t okDom = wokeDom & ackedDom;
    const uint32_t failDom = wokeDom & ~ackedDom;
    st.heldDom |= newlyHeld;
    if (tok.epoch != st.flushEpoch) {
        // Flush ran while we were waking: adopt newly woken domains until endSubmit() so
        // gOrgPrepSubmit still sees ForceWake active, and mark them for immediate drop there.
        st.staleWakeDrops++;
        st.flushPendingDom |= newlyHeld;
        st.confirmedDom &= ~newlyHeld;
        for (int d = 0; d < 3; ++d) {
            const uint32_t bit = (1u << d);
            if (newlyHeld & bit) {
                st.domHoldStartNs[d] = nowNs;
                st.domDeadlineNs[d] = 0ULL;
            }
        }
        if (outExtraDropDom) *outExtraDropDom = extraDrop;
        return;
    }
    const uint64_t nextDeadline = nowNs + graceNs;
    const uint32_t confirmedNow = okDom & st.heldDom;
    const uint32_t failedNow = failDom & st.heldDom;
    st.confirmedDom |= confirmedNow;
    st.confirmedDom &= ~failedNow;
    st.flushPendingDom &= ~confirmedNow;
    if (failDom != 0u) {
        st.unconfirmedWakes++;
        st.flushPendingDom |= failedNow;
    }
    for (int d = 0; d < 3; ++d) {
        const uint32_t bit = (1u << d);
        if (newlyHeld & bit) {
            st.domHoldStartNs[d] = nowNs;
        }
        if (failedNow & bit) {
            st.domDeadlineNs[d] = 0ULL;
        } else if ((confirmedNow & bit) && !(st.flushPendingDom & bit) &&
                   graceNs > 0ULL && nextDeadline > st.domDeadlineNs[d]) {
            st.domDeadlineNs[d] = nextDeadline;
        }
    }
    if (confirmedNow != 0u && graceNs > 0ULL && nextDeadline > st.deadlineNs) st.deadlineNs = nextDeadline;
    if (outExtraDropDom) *outExtraDropDom = extraDrop;
}

static inline void endSubmit(
    State &st,
    const SubmitToken &tok,
    uint64_t nowNs,
    uint64_t graceNs,
    uint32_t *outDropNowDom,
    uint64_t *outArmDeadlineNs) {
    uint32_t dropDom = 0;
    uint64_t armDeadline = 0;
    if (st.activeSubmitters > 0u) st.activeSubmitters--;
    const bool sameEpoch = (tok.epoch == st.flushEpoch);
    const uint64_t nextDeadline = nowNs + graceNs;
    for (int d = 0; d < 3; ++d) {
        const uint32_t bit = (1u << d);
        if (tok.reqDom & bit) {
            if (st.domActive[d] > 0u) st.domActive[d]--;
            if (sameEpoch && (st.confirmedDom & bit) && !(st.flushPendingDom & bit) &&
                graceNs > 0ULL && nextDeadline > st.domDeadlineNs[d]) {
                st.domDeadlineNs[d] = nextDeadline;
            }
        }
    }

    for (int d = 0; d < 3; ++d) {
        const uint32_t bit = (1u << d);
        const bool wantDropNow = (graceNs == 0ULL) || ((st.flushPendingDom & bit) != 0u) ||
                                 ((st.confirmedDom & bit) == 0u);
        if ((st.heldDom & bit) && st.domActive[d] == 0u && wantDropNow) {
            dropDom |= bit;
            st.heldDom &= ~bit;
            st.confirmedDom &= ~bit;
            st.flushPendingDom &= ~bit;
            if (nowNs >= st.domHoldStartNs[d]) {
                st.domHoldTotalNs[d] += (nowNs - st.domHoldStartNs[d]);
            }
        }
    }
    if (dropDom != 0u) st.releases++;

    const uint32_t timedDom = st.heldDom & st.confirmedDom & ~st.flushPendingDom;
    if (st.heldDom == 0u) {
        st.timerArmed = false;
    } else if (graceNs > 0ULL && timedDom != 0u) {
        if (nextDeadline > st.deadlineNs) st.deadlineNs = nextDeadline;
        if (!st.timerArmed) {
            st.timerArmed = true;
            st.timerGen++;
            const uint64_t earliest = earliestHeldDeadlineLocked(st);
            const uint64_t minRearm = nowNs + kMinTimerRearmNs;
            if (earliest <= nowNs) {
                st.expiredArmClamps++;
                armDeadline = minRearm;
            } else {
                armDeadline = (earliest > minRearm) ? earliest : minRearm;
            }
        }
    }
    if (outDropNowDom) *outDropNowDom = dropDom;
    if (outArmDeadlineNs) *outArmDeadlineNs = armDeadline;
}

// The caller has released its policy lock. A drop for one domain can
// coincide with an arm for another. Recheck generation after the drop.
template<class Drop, class Arm, class Current>
static inline void dispatchEffects(uint32_t drop, uint64_t deadline, uint32_t gen,
                                   Drop release, Arm schedule, Current current) {
    if (drop) release(drop);
    if (deadline && gen == current()) schedule(deadline);
}

static inline void onTimerTick(
    State &st,
    uint64_t nowNs,
    uint32_t *outDropDom,
    uint64_t *outRearmDeadlineNs) {
    st.timerArmed = false;
    uint32_t dropDom = 0;
    uint64_t earliestRemaining = 0;
    for (int d = 0; d < 3; ++d) {
        const uint32_t bit = (1u << d);
        if (!(st.heldDom & bit)) continue;
        const bool unconfirmed = (st.confirmedDom & bit) == 0u;
        if (st.domActive[d] == 0u &&
            (nowNs >= st.domDeadlineNs[d] || (st.flushPendingDom & bit) || unconfirmed)) {
            dropDom |= bit;
            st.heldDom &= ~bit;
            st.confirmedDom &= ~bit;
            st.flushPendingDom &= ~bit;
            if (nowNs >= st.domHoldStartNs[d]) {
                st.domHoldTotalNs[d] += (nowNs - st.domHoldStartNs[d]);
            }
        } else if (!unconfirmed && !(st.flushPendingDom & bit)) {
            const uint64_t target = st.domDeadlineNs[d];
            if (earliestRemaining == 0 || target < earliestRemaining) {
                earliestRemaining = target;
            }
        }
    }
    if (dropDom != 0u) st.releases++;
    uint64_t rearmDeadline = 0;
    if ((st.heldDom & st.confirmedDom & ~st.flushPendingDom) != 0u) {
        const uint64_t minRearm = nowNs + kMinTimerRearmNs;
        rearmDeadline = (earliestRemaining > minRearm) ? earliestRemaining : minRearm;
        st.timerArmed = true;
        st.timerGen++;
    }
    if (outDropDom) *outDropDom = dropDom;
    if (outRearmDeadlineNs) *outRearmDeadlineNs = rearmDeadline;
}

static inline uint32_t flushNow(State &st, uint64_t nowNs = 0) {
    uint32_t dropDom = 0u;
    bool anyHeld = false;
    st.inFlightBeforeFlush = st.activeSubmitters;
    st.inFlightDomRefsBeforeFlush = st.domActive[0] + st.domActive[1] + st.domActive[2];
    st.flushEpoch++;
    st.timerGen++;
    st.timerArmed = false;
    for (int d = 0; d < 3; ++d) {
        const uint32_t bit = (1u << d);
        if (st.heldDom & bit) {
            anyHeld = true;
            st.domDeadlineNs[d] = 0ULL;
            st.confirmedDom &= ~bit;
            if (st.domActive[d] == 0u) {
                dropDom |= bit;
                st.heldDom &= ~bit;
                st.flushPendingDom &= ~bit;
                if (nowNs > 0ULL && nowNs >= st.domHoldStartNs[d]) {
                    st.domHoldTotalNs[d] += (nowNs - st.domHoldStartNs[d]);
                }
            } else {
                // Keep active domain woken while submitter is in-flight; endSubmit() drops immediately.
                st.flushPendingDom |= bit;
            }
        }
    }
    if (anyHeld) {
        st.flushes++;
    }
    return dropDom;
}

} // namespace ASUSFwGracePolicy

#endif
