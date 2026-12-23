#ifndef ASUS_STRANDED_CHANNEL_DIAG_HPP
#define ASUS_STRANDED_CHANNEL_DIAG_HPP

#include <stdint.h>

// Non-faulting diagnostic and safe native-notify rescue for stranded CCS/BCS channels
// when IGAccelEventMachine::eventTimeout(index) returns NULL (slots[curBank][0..1] == NULL).
// Never forges stamps, never mutates refcounts, never touches hardware registers.
namespace ASUSStrandedChannelDiag {

struct Observation {
    uint64_t timeNs;
    uint32_t index;
    uint32_t engine;
    uint32_t submitted;
    uint32_t returned;
    uint32_t curBank;
    uint32_t flag1c3c;
    uint32_t slotsEmpty;
    uint32_t pendSlotNonNull;
    uint32_t inWaitQueue;
    uint32_t inWorkQueue;
    uint32_t waitTarget;
    uint32_t waitStamp;
    uint32_t waitTargetReturned;
    uint32_t waitSatisfied;
    uint32_t chanHead;
    uint32_t chanTail;
    uint32_t wakeTriggered;
    uint32_t valid;
};

struct State {
    uint32_t magic = 0x31445354u; // 'TSD1'
    uint32_t version = 1u;
    uint32_t recordBytes = sizeof(Observation);
    uint32_t next = 0u;
    uint32_t nullTimeoutCount = 0u;
    uint32_t waitQueueStrandedCount = 0u;
    uint32_t workQueueStrandedCount = 0u;
    uint32_t pendingBankCount = 0u;
    uint32_t satisfiedWaitWakeCount = 0u;
    uint32_t unconsumedWorkWakeCount = 0u;
    uint32_t lastNotifyIndex = 0xffffffffu;
    uint32_t lastNotifySubmitted = 0u;
    uint32_t lastNotifyReturned = 0u;
    uint64_t lastNotifyTimeNs = 0u;
    Observation records[16]{};
};

static_assert(sizeof(Observation) == 80 && sizeof(State) == 1344, "stranded-channel diag ABI");

static inline bool stampSatisfied(uint32_t targetReturned, uint32_t neededStamp) {
    return static_cast<int32_t>(targetReturned - neededStamp) >= 0;
}

template <class Stamp, class ReadFn>
static inline Observation inspect(
    const Stamp &s,
    uint32_t index,
    uint64_t schedVt,
    ReadFn &&read, uint64_t *ringIdentity = nullptr, uint64_t *waitIdentity = nullptr) {
    Observation o{};
    o.timeNs = s.time;
    o.index = index;
    o.submitted = s.submitted;
    o.returned = s.returned;
    if (index < 24u || index >= 36u) return o;
    const uint32_t eng = (index < 32u) ? 1u : 2u; // 1=CCS, 2=BCS
    o.engine = eng;
    if ((s.valid & 3u) != 3u || !s.machine || !s.scheduler || !schedVt ||
        s.schedulerVtable != schedVt || ((s.flags >> 23) & 7u) != 5u || index >= s.count) {
        return o;
    }

    uint64_t cs = 0, desc = 0;
    uint8_t descEng = 0xffu;
    if (!read(s.scheduler, 0xca0u + static_cast<uint64_t>(eng) * 8u, cs) || !cs ||
        !read(cs, 0x28u, desc) || !desc || !read(desc, 0u, descEng) || descEng != static_cast<uint8_t>(eng)) {
        return o;
    }

    uint32_t curBank = 0;
    uint8_t flag1c3c = 0;
    uint8_t csPaused = 0;
    uint64_t slots[4] = {};
    uint64_t waitMask = 0, workMask = 0;
    if (!read(cs, 0x50u, curBank) || curBank > 1u ||
        !read(cs, 0x30u, slots) ||
        !read(cs, 0x1c00u, csPaused) ||
        !read(cs, 0x1c3cu, flag1c3c) ||
        !read(cs, 0x3c0u, waitMask) ||
        !read(cs, 0x240u, workMask)) {
        return o;
    }

    o.valid |= 1u;
    if (csPaused != 0u) o.valid |= 0x10u; // streamer paused
    o.curBank = curBank;
    o.flag1c3c = flag1c3c;
    o.slotsEmpty = (!slots[0] && !slots[1] && !slots[2] && !slots[3]) ? 1u : 0u;
    const uint32_t pend = 1u - curBank;
    o.pendSlotNonNull = (slots[pend * 2u] != 0u || slots[pend * 2u + 1u] != 0u) ? 1u : 0u;
    o.inWaitQueue = static_cast<uint32_t>((waitMask >> index) & 1ULL);
    o.inWorkQueue = static_cast<uint32_t>((workMask >> index) & 1ULL);

    if (o.inWaitQueue) {
        uint64_t waitItem = 0;
        uint32_t waitInfo = 0, waitStamp = 0;
        const uint64_t entryOff = 0x1400u + static_cast<uint64_t>(index) * 0x20u;
        if (read(cs, entryOff, waitItem) &&
            read(cs, entryOff + 0x8u, waitInfo) &&
            read(cs, entryOff + 0xcu, waitStamp)) {
            if (waitIdentity) *waitIdentity = waitItem;
            o.valid |= 2u;
            o.waitStamp = waitStamp;
            if ((waitInfo & 0x10000u) != 0u) {
                const uint32_t target = waitInfo & 0xffffu;
                o.waitTarget = target;
                uint64_t array = 0, peer = 0;
                uint32_t targetDone = 0;
                if (target < 64u && target < s.count &&
                    read(s.machine, 0x28u, array) && array &&
                    read(array, static_cast<uint64_t>(target) * 8u, peer) && peer &&
                    read(peer, 0u, targetDone)) {
                    o.valid |= 4u;
                    o.waitTargetReturned = targetDone;
                    o.waitSatisfied = stampSatisfied(targetDone, waitStamp) ? 1u : 0u;
                }
            } else {
                // Non-stamp wait entry (no peer dependency bit): immediately eligible in evalWaitQueue.
                o.valid |= 4u;
                o.waitTarget = waitInfo & 0xffffu;
                o.waitSatisfied = 1u;
            }
        }
    }

    uint64_t chanRing = 0;
    if (read(s.scheduler, 0xaa0u + static_cast<uint64_t>(index) * 8u, chanRing) && chanRing) {
        if (ringIdentity) *ringIdentity = chanRing;
        uint64_t head = 0, tail = 0;
        if (read(chanRing, 0x4040u, head) && read(chanRing, 0x4048u, tail)) {
            o.valid |= 8u;
            o.chanHead = static_cast<uint32_t>(head & 0x1ffu);
            o.chanTail = static_cast<uint32_t>(tail & 0x1ffu);
        }
    }
    return o;
}

inline uint32_t gLastNotifySubmittedPerCh[64]{};
inline uint32_t gLastNotifyReturnedPerCh[64]{};
inline uint64_t gLastNotifyTimeNsPerCh[64]{};
inline uint32_t gRecordSeq = 0u;

static inline uint32_t decideWakeKind(const Observation &o, const State &st, uint64_t minIntervalNs = 5000000000ULL) {
    (void)st;
    if ((o.valid & 1u) == 0u || (o.valid & 0x10u) != 0u || o.slotsEmpty == 0u || o.flag1c3c == 0u) return 0u;
    if (o.index < 64u) {
        const uint64_t lastT = __atomic_load_n(&gLastNotifyTimeNsPerCh[o.index], __ATOMIC_ACQUIRE);
        const uint32_t lastS = __atomic_load_n(&gLastNotifySubmittedPerCh[o.index], __ATOMIC_RELAXED);
        const uint32_t lastR = __atomic_load_n(&gLastNotifyReturnedPerCh[o.index], __ATOMIC_RELAXED);
        const bool sameTuple = lastT != 0u && lastS == o.submitted && lastR == o.returned;
        if (sameTuple && o.timeNs >= lastT && (o.timeNs - lastT) < minIntervalNs) {
            return 0u;
        }
    }
    if (o.inWaitQueue && (!(o.valid & 4u) || !o.waitSatisfied)) return 0u;
    if (o.inWaitQueue) {
        return 1u; // waited-on stamp already completed while all 4 slots idle and 0x1c3c set
    }
    if (o.inWorkQueue && (o.valid & 8u) && o.chanHead != o.chanTail) {
        return 2u; // unconsumed channel work while streamer idle with 0x1c3c set
    }
    return 0u;
}

// Compared only on the timeout path. An outstanding stamp alone is not
// sufficient to identify a channel after a queue has been destroyed/reused.
template<class Stamp>
static inline bool sameOutstanding(const Stamp &a, const Stamp &b) {
    return (a.valid & b.valid & 15u) == 15u && a.machine && a.machine == b.machine &&
           a.scheduler && a.scheduler == b.scheduler && a.schedulerVtable == b.schedulerVtable &&
           a.submitted == b.submitted && a.returned == b.returned &&
           static_cast<int32_t>(b.submitted - b.returned) > 0;
}
static inline bool sameQueue(const Observation &a, const Observation &b) {
    return a.index == b.index && a.engine == b.engine && a.curBank == b.curBank &&
           a.inWaitQueue == b.inWaitQueue && a.inWorkQueue == b.inWorkQueue &&
           a.waitTarget == b.waitTarget && a.waitStamp == b.waitStamp &&
           a.chanHead == b.chanHead && a.chanTail == b.chanTail;
}

template <class NotifyFn>
static inline void recordAndMaybeWake(
    State &st,
    Observation &o,
    uint64_t schedPtr,
    NotifyFn &&notifyEngine) {
    __atomic_fetch_add(&st.nullTimeoutCount, 1u, __ATOMIC_RELAXED);
    if (o.inWaitQueue) __atomic_fetch_add(&st.waitQueueStrandedCount, 1u, __ATOMIC_RELAXED);
    if (o.inWorkQueue) __atomic_fetch_add(&st.workQueueStrandedCount, 1u, __ATOMIC_RELAXED);
    if (o.pendSlotNonNull) __atomic_fetch_add(&st.pendingBankCount, 1u, __ATOMIC_RELAXED);

    const uint32_t wakeKind = decideWakeKind(o, st);
    if (wakeKind != 0u && schedPtr != 0u && notifyEngine(schedPtr, o.engine)) {
        o.wakeTriggered = wakeKind;
        st.lastNotifyIndex = o.index;
        st.lastNotifySubmitted = o.submitted;
        st.lastNotifyReturned = o.returned;
        st.lastNotifyTimeNs = o.timeNs;
        if (o.index < 64u) {
            __atomic_store_n(&gLastNotifySubmittedPerCh[o.index], o.submitted, __ATOMIC_RELAXED);
            __atomic_store_n(&gLastNotifyReturnedPerCh[o.index], o.returned, __ATOMIC_RELAXED);
            __atomic_store_n(&gLastNotifyTimeNsPerCh[o.index], o.timeNs, __ATOMIC_RELEASE);
        }
        if (wakeKind == 1u) __atomic_fetch_add(&st.satisfiedWaitWakeCount, 1u, __ATOMIC_RELAXED);
        else __atomic_fetch_add(&st.unconsumedWorkWakeCount, 1u, __ATOMIC_RELAXED);

    }

    const uint32_t slot = __atomic_fetch_add(&st.next, 1u, __ATOMIC_ACQ_REL) % 16u;
    __atomic_fetch_add(&gRecordSeq, 1u, __ATOMIC_ACQ_REL);
    st.records[slot] = o;
    __atomic_fetch_add(&gRecordSeq, 1u, __ATOMIC_RELEASE);
}

} // namespace ASUSStrandedChannelDiag

#endif
